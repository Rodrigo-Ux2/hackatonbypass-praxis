import copy
import json
from contextlib import nullcontext
from datetime import date

import pytest
from fastapi.testclient import TestClient

from conocimiento.catalogo import cargar_catalogo, seleccionar
from conocimiento.embeddings import (DIMENSIONES, PERFIL, ArtefactoEmbeddings, EmbeddingsLocales,
                                     huella_catalogo, normalizar, preparar)
from conocimiento.vectorial import (CoincidenciaPolitica, IndiceNoDisponible, ResultadoBusqueda,
                                    buscar, buscar_configurado, indexar)
from plataforma.app import app


def vector(indice=0):
    return [1. if i == indice else 0. for i in range(DIMENSIONES)]


class GeneradorFalso:
    perfil = PERFIL

    def __init__(self):
        self.textos = []
        self.consultas = []

    def documentos(self, textos):
        self.textos.extend(textos)
        return [vector(i % DIMENSIONES) for i, _ in enumerate(textos)]

    def consulta(self, texto):
        self.consultas.append(texto)
        return vector()


class ResultadoSQL:
    def __init__(self, filas=()):
        self.filas = filas

    def fetchone(self):
        return self.filas[0] if self.filas else None

    def fetchall(self):
        return self.filas


class ConexionFalsa:
    def __init__(self, meta=None, filas=()):
        self.meta, self.filas = meta, filas
        self.llamadas = []
        self.lotes = []

    def transaction(self):
        return nullcontext()

    def cursor(self):
        return nullcontext(self)

    def execute(self, sql, parametros=None):
        self.llamadas.append((sql, parametros))
        if 'FROM centinela_conocimiento.indice' in sql:
            return ResultadoSQL([self.meta] if self.meta else [])
        if 'WITH versiones' in sql:
            return ResultadoSQL(self.filas)
        return ResultadoSQL()

    def executemany(self, sql, parametros):
        self.lotes.extend(parametros)


@pytest.fixture
def artefacto():
    return preparar(cargar_catalogo(), GeneradorFalso())[0]


def test_preparacion_roundtrip_y_reutilizacion_sin_llamar_al_modelo(artefacto, tmp_path):
    ruta = tmp_path / 'vectores.json'
    artefacto.guardar(ruta)
    cargado = ArtefactoEmbeddings.cargar(ruta)
    generador = GeneradorFalso()
    repetido, nuevos = preparar(cargar_catalogo(), generador, cargado)
    assert nuevos == 0 and generador.textos == []
    assert repetido.contenido_sha256 == artefacto.contenido_sha256
    assert len(repetido.registros) == 43


def test_recalcula_solo_fragmento_modificado_y_todos_si_cambia_modelo(artefacto):
    fragmentos = list(cargar_catalogo())
    fragmentos[0] = fragmentos[0].model_copy(update={'contenido': 'Cambio explícito en la política'})
    generador = GeneradorFalso()
    actualizado, nuevos = preparar(fragmentos, generador, artefacto)
    assert nuevos == 1 and len(generador.textos) == 1
    assert actualizado.catalogo_sha256 != artefacto.catalogo_sha256
    generador.perfil = 'otro-modelo'
    _, nuevos = preparar(fragmentos, generador, actualizado)
    assert nuevos == 43


@pytest.mark.parametrize('dato', [[0.] * DIMENSIONES, [1.] * 10, [float('nan')] * DIMENSIONES,
                                 [float('inf')] * DIMENSIONES])
def test_rechaza_vectores_invalidos(dato):
    with pytest.raises(ValueError):
        normalizar(dato)


def test_detecta_artefacto_alterado_duplicados_y_catalogo_incorrecto(artefacto):
    datos = artefacto.model_dump(mode='json', exclude_computed_fields=True)
    alterado = copy.deepcopy(datos)
    alterado['registros'][0]['embedding'] = vector(30)
    with pytest.raises(ValueError, match='huella del artefacto'):
        ArtefactoEmbeddings.model_validate(alterado)
    alterado = copy.deepcopy(datos)
    alterado['registros'].append(alterado['registros'][0])
    with pytest.raises(ValueError, match='duplicados'):
        ArtefactoEmbeddings.model_validate(alterado)
    alterado = copy.deepcopy(datos)
    alterado['catalogo_sha256'] = '0' * 64
    with pytest.raises(ValueError, match='huella del catálogo'):
        ArtefactoEmbeddings.model_validate(alterado)


def test_indexacion_es_idempotente_y_envia_todos_los_modulos(artefacto):
    conexion = ConexionFalsa()
    assert indexar(conexion, artefacto) is True
    assert len(conexion.lotes) == 43
    fila_mora = next(f for f in conexion.lotes if f[2] == 'FIN-POL-004')
    assert fila_mora[4] == ['mora', 'churn']
    assert len(json.loads(fila_mora[-1])) == DIMENSIONES
    repetida = ConexionFalsa({'contenido_sha256': artefacto.contenido_sha256})
    assert indexar(repetida, artefacto) is False
    assert not repetida.lotes and not any('DELETE' in sql for sql, _ in repetida.llamadas)


@pytest.mark.parametrize('cambio', [None, {'perfil': 'otro'}, {'dimensiones': 768}, {'catalogo_sha256': '0'*64}])
def test_indice_invalido_falla_antes_de_cargar_el_modelo(artefacto, cambio):
    meta = {'perfil': PERFIL, 'dimensiones': DIMENSIONES, 'catalogo_sha256': artefacto.catalogo_sha256}
    conexion = ConexionFalsa({**meta, **cambio} if cambio else None)
    modelo = GeneradorFalso()
    with pytest.raises(IndiceNoDisponible):
        buscar(conexion, modulo='mora', corte=date(2026, 9, 30), consulta='plazos de pago',
               generador=modelo, catalogo_sha256=artefacto.catalogo_sha256)
    assert not modelo.consultas


def test_busqueda_parametriza_entrada_y_filtra_similitud(artefacto):
    f = seleccionar(cargar_catalogo(), 'mora', date(2026, 9, 30))[0]
    raw = f.model_dump(mode='json', exclude_computed_fields=True)
    meta = {'perfil': PERFIL, 'dimensiones': DIMENSIONES, 'catalogo_sha256': artefacto.catalogo_sha256}
    conexion = ConexionFalsa(meta, [{'fragmento': raw, 'similitud': .9}, {'fragmento': raw, 'similitud': .1}])
    consulta = "plazos'; DROP TABLE algo; --"
    modelo = GeneradorFalso()
    respuesta = buscar(conexion, modulo='mora', corte=date(2026, 9, 30), consulta=consulta,
        generador=modelo, catalogo_sha256=artefacto.catalogo_sha256, similitud_minima=.5, limite=4)
    assert len(respuesta.resultados) == 1 and respuesta.resultados[0].similitud == .9
    assert modelo.consultas == [consulta]
    sql, parametros = next((s, p) for s, p in conexion.llamadas if 'WITH versiones' in s)
    assert consulta not in sql and parametros['modulo'] == 'mora' and parametros['limite'] == 4


def test_sin_base_la_api_sigue_operando_y_busqueda_da_503(monkeypatch):
    monkeypatch.delenv('POLITICAS_DATABASE_URL', raising=False)
    monkeypatch.delenv('DATABASE_URL', raising=False)
    monkeypatch.setattr(EmbeddingsLocales, 'consulta', lambda *args: pytest.fail('No debe cargar el modelo'))
    cliente = TestClient(app)
    assert cliente.get('/politicas?modulo=mora&corte=2026-09-30').status_code == 200
    respuesta = cliente.get('/politicas/buscar?modulo=mora&corte=2026-09-30&consulta=plazo')
    assert respuesta.status_code == 503
    assert respuesta.json()['codigo'] == 'busqueda_vectorial_no_disponible'


@pytest.mark.parametrize('extra', ['&limite=0', '&limite=21', '&similitud_minima=2', '&consulta=%20'])
def test_api_rechaza_parametros_invalidos(extra):
    respuesta = TestClient(app).get('/politicas/buscar?modulo=mora&corte=2026-09-30&consulta=plazo' + extra)
    assert respuesta.status_code == 422


def test_api_entrega_resultados_del_servicio(monkeypatch):
    f = cargar_catalogo()[0]
    esperado = ResultadoBusqueda(modulo='descuentos', corte=date(2026, 9, 30), perfil=PERFIL,
        catalogo_sha256=huella_catalogo(cargar_catalogo()), resultados=[CoincidenciaPolitica(fragmento=f, similitud=.87)])
    monkeypatch.setattr('plataforma.politicas.buscar_configurado', lambda **kw: esperado)
    respuesta = TestClient(app).get('/politicas/buscar?modulo=descuentos&corte=2026-09-30&consulta=descuentos')
    assert respuesta.status_code == 200 and respuesta.json()['resultados'][0]['similitud'] == .87


def test_error_postgres_no_expone_dsn(monkeypatch):
    import psycopg
    monkeypatch.setenv('POLITICAS_DATABASE_URL', 'postgresql://usuario:secreto@host/bd')
    def fallar(*args, **kwargs):
        raise psycopg.OperationalError('postgresql://usuario:secreto@host/bd')
    monkeypatch.setattr('conocimiento.vectorial.psycopg.connect', fallar)
    with pytest.raises(IndiceNoDisponible) as exc:
        buscar_configurado(modulo='mora', corte=date(2026, 9, 30), consulta='mora')
    assert 'secreto' not in str(exc.value)
