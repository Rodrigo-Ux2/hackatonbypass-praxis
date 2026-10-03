import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agentes.politicas import FIN_POL_004, vigentes
from conocimiento.catalogo import (DIRECTORIO_DEFAULT, PoliticaInvalida, cargar_catalogo,
                                   coberturas, margen_minimo, politicas_para, seleccionar, topes_descuento)
from plataforma.app import app

CORTE = date(2026, 9, 30)


def escribir(tmp_path, filas):
    destino = tmp_path / 'catalogo.jsonl'
    destino.write_text(''.join(json.dumps(f, ensure_ascii=False) + '\n' for f in filas), encoding='utf-8')
    return destino


def originales():
    return [json.loads(linea) for p in sorted(DIRECTORIO_DEFAULT.glob('politica_*.jsonl'))
            for linea in p.read_text(encoding='utf-8-sig').splitlines() if linea.strip()]


def test_catalogo_sin_duplicados_y_fuentes_resolubles():
    catalogo = cargar_catalogo()
    assert len(catalogo) == 43
    assert len({(f.id, f.version) for f in catalogo}) == 43
    raiz = Path(__file__).resolve().parents[2]
    assert all((raiz / f.fuente_ruta).is_file() for f in catalogo)
    assert {f.codigo for f in catalogo} == {'FIN-POL-004', 'COM-POL-002', 'OPE-POL-007'}


def test_combinado_redundante_no_se_carga(tmp_path):
    escribir(tmp_path, originales())
    (tmp_path / 'politicas_combinadas.jsonl').write_text('copia obsoleta', encoding='utf-8')
    assert len(cargar_catalogo(tmp_path)) == 43


@pytest.mark.parametrize('modulo,cantidad', [('mora', 16), ('descuentos', 11), ('inventario', 8), ('pricing', 20), ('churn', 43)])
def test_asignacion_de_fragmentos_por_modulo(modulo, cantidad):
    filas = politicas_para(modulo, CORTE)
    assert len(filas) == cantidad
    assert all(modulo in f.modulos for f in filas)
    assert not politicas_para(modulo, date(2025, 12, 31))


def test_version_nueva_reemplaza_documento_completo_sin_resucitar_reglas(tmp_path):
    filas = originales()
    nueva = next(f.copy() for f in filas if f['id'] == 'FIN-POL-004-CUPO-001')
    nueva.update(version=4, vigente_desde='2026-08-01', contenido='Cupo actualizado.')
    escribir(tmp_path, [*filas, nueva])
    catalogo = cargar_catalogo(tmp_path)
    assert len(seleccionar(catalogo, 'mora', date(2026, 7, 31))) == 16
    actual = seleccionar(catalogo, 'mora', date(2026, 8, 1))
    assert [(f.id, f.version) for f in actual] == [('FIN-POL-004-CUPO-001', 4)]


@pytest.mark.parametrize('mutacion', ['duplicado', 'vigencia', 'metadata', 'documento_faltante'])
def test_rechaza_datos_ambiguos_o_incompletos(tmp_path, mutacion):
    filas = originales()
    if mutacion == 'duplicado':
        filas.append({**filas[0], 'contenido': 'Contenido contradictorio'})
    elif mutacion == 'vigencia':
        filas[0]['vigente_desde'] = '2026-02-01'
    elif mutacion == 'metadata':
        next(f for f in filas if f['id'] == 'OPE-POL-007-COB-A')['metadata']['cobertura_minima_dias'] = -1
    else:
        filas = [f for f in filas if f['codigo'] != 'FIN-POL-004']
    escribir(tmp_path, filas)
    with pytest.raises(PoliticaInvalida):
        cargar_catalogo(tmp_path)


def test_configuracion_explicita_no_cae_silenciosamente_al_catalogo_default(tmp_path, monkeypatch):
    monkeypatch.setenv('POLITICAS_DIR', str(tmp_path))
    with pytest.raises(FileNotFoundError):
        politicas_para('mora', CORTE)
    respuesta = TestClient(app).get('/politicas', params={'modulo': 'mora', 'corte': str(CORTE)})
    assert respuesta.status_code == 503


def test_reglas_numericas_y_vigencia():
    assert coberturas(CORTE) == {'A': 10, 'B': 7, 'C': 5}
    assert margen_minimo('Hogar', CORTE) == 25
    assert topes_descuento('Mayoristas', CORTE)['tope_sin_aprobacion_pct'] == 15
    with pytest.raises(PoliticaInvalida):
        coberturas(date(2025, 12, 31))
    with pytest.raises(PoliticaInvalida):
        margen_minimo('Linea inexistente', CORTE)


def test_huella_cambia_si_cambian_los_metadatos(tmp_path):
    filas = originales()
    escribir(tmp_path, filas)
    antes = {f.id: f.huella for f in cargar_catalogo(tmp_path)}
    next(f for f in filas if f['id'] == 'OPE-POL-007-COB-A')['metadata']['cobertura_minima_dias'] = 12
    escribir(tmp_path, filas)
    despues = {f.id: f.huella for f in cargar_catalogo(tmp_path)}
    assert antes['OPE-POL-007-COB-A'] != despues['OPE-POL-007-COB-A']
    assert antes['OPE-POL-007-COB-B'] == despues['OPE-POL-007-COB-B']


def test_agentes_usan_texto_ids_y_huellas_del_jsonl():
    esperadas = politicas_para('mora', CORTE)
    usadas = vigentes(FIN_POL_004, CORTE)
    assert [(e.chunk_id, e.texto, e.huella) for e in usadas] == [(f.id, f.contenido, f.huella) for f in esperadas]
    assert not vigentes(FIN_POL_004, date(2025, 12, 31))


def test_api_filtra_y_expone_trazabilidad():
    cliente = TestClient(app)
    respuesta = cliente.get('/politicas?modulo=inventario&corte=2026-01-01')
    assert respuesta.status_code == 200
    filas = respuesta.json()
    assert len(filas) == 8
    assert all(f['codigo'] == 'OPE-POL-007' and len(f['huella']) == 64 for f in filas)
    assert all(f['contenido'] in f['texto_embedding'] and f['fuente_ruta'] for f in filas)
    assert cliente.get('/politicas?modulo=inventario&corte=2025-12-31').json() == []
    assert cliente.get('/politicas?modulo=no_existe&corte=2026-01-01').status_code == 422
    assert cliente.get('/politicas?modulo=inventario').status_code == 422


def test_exportacion_lista_para_embeddings_sin_inventar_vectores(tmp_path):
    salida = tmp_path / 'mora.jsonl'
    resultado = subprocess.run([sys.executable, '-m', 'herramientas.politicas', 'exportar',
        '--modulo', 'mora', '--corte', str(CORTE), '--salida', str(salida)], capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr
    filas = [json.loads(linea) for linea in salida.read_text(encoding='utf-8').splitlines()]
    assert len(filas) == 16 and all('texto_embedding' in f and 'embedding' not in f for f in filas)


def test_exportacion_no_sobrescribe_fuentes(tmp_path):
    archivo = escribir(tmp_path, originales())
    antes = archivo.read_bytes()
    resultado = subprocess.run([sys.executable, '-m', 'herramientas.politicas', 'exportar',
        '--directorio', str(tmp_path), '--modulo', 'mora', '--corte', str(CORTE), '--salida', str(archivo)],
        capture_output=True, text=True)
    assert resultado.returncode != 0 and archivo.read_bytes() == antes
