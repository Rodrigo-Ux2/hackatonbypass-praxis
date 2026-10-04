"""Adaptador de aplicación: carga artefactos entrenados, nunca entrena en un GET."""
import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from inventario.datos import cargar_csv, desde_tablas
from inventario.modelo import ModeloDemanda
from inventario.planificacion import planificar

TABLAS = ('inventario_diario', 'pedidos', 'pedidos_detalle', 'productos', 'ordenes_compra', 'proveedores')


def ruta_modelo():
    return Path(os.getenv('INVENTARIO_MODELO_DIR', Path(__file__).resolve().parents[1] / 'artifacts' / 'inventario'))


def ruta_kit() -> Path | None:
    raiz = os.getenv('INVENTARIO_KIT_DIR') or os.getenv('KIT_DIR')
    return Path(raiz) if raiz else None


def _artefactos(ruta: Path) -> list[tuple[date, Path]]:
    """La carpeta puede ser un artefacto o contener uno por corte: <ruta>/<AAAA-MM-DD>/."""
    carpetas = [ruta] if (ruta / 'metadata.json').is_file() else sorted(p for p in ruta.glob('*') if (p / 'metadata.json').is_file())
    resultado = []
    for carpeta in carpetas:
        if (carpeta / 'modelo.txt').is_file():
            entrenado = json.loads((carpeta / 'metadata.json').read_text(encoding='utf-8'))['entrenado_hasta']
            resultado.append((date.fromisoformat(entrenado), carpeta))
    return sorted(resultado)


@lru_cache(maxsize=4)
def _cargar(carpeta: str, huella: float) -> ModeloDemanda:
    return ModeloDemanda.cargar(carpeta)


def cargar_modelo(corte: date | None = None) -> ModeloDemanda:
    """Último artefacto entrenado hasta el corte; sin corte, el más reciente. Un modelo posterior al corte
    contiene etiquetas del futuro y no se usa para un replay."""
    artefactos = _artefactos(ruta_modelo())
    if not artefactos:
        raise FileNotFoundError('Entrene el modelo con python -m herramientas.inventario entrenar')
    elegibles = [a for a in artefactos if corte is None or a[0] <= corte]
    if not elegibles:
        raise ValueError(f'Los modelos disponibles contienen etiquetas posteriores al corte {corte} (el primero se '
                         f'entrenó hasta el {artefactos[0][0]}); entrene otro modelo para replay')
    carpeta = elegibles[-1][1]
    return _cargar(str(carpeta), (carpeta / 'modelo.txt').stat().st_mtime)


@lru_cache(maxsize=1)
def _tablas(raiz: str, huella: tuple) -> tuple[pd.DataFrame, ...]:
    base = Path(raiz)
    for candidata in (base / 'datos' / 'csv', base / 'csv'):
        if candidata.is_dir():
            base = candidata
            break
    return tuple(pd.read_csv(base / f'{n}.csv', encoding='utf-8-sig', keep_default_na=False) for n in TABLAS)


def datos_al_corte(corte, objetivo='pedidos'):
    """Tablas del kit leídas una vez por proceso y filtradas al corte en cada llamada."""
    raiz = ruta_kit()
    if raiz is None:
        raise FileNotFoundError('Configure INVENTARIO_KIT_DIR o KIT_DIR con los CSV del kit')
    archivos = sorted(raiz.rglob('inventario_diario.csv'))
    huella = tuple(f.stat().st_mtime for f in archivos)
    return desde_tablas(*_tablas(str(raiz), huella), objetivo=objetivo, corte=corte)


def generar_plan(corte, meses=3, sku=None, bodega_id=None):
    """Pronosticar toma segundos: con el mismo modelo, los mismos CSV y la misma consulta se reutiliza el plan."""
    modelo = cargar_modelo(corte)
    raiz = ruta_kit()
    if raiz is None:
        raise FileNotFoundError('Configure INVENTARIO_KIT_DIR o KIT_DIR con los CSV del kit')
    huella = tuple((str(f), f.stat().st_mtime) for f in sorted(raiz.rglob('*.csv')))
    return _plan(modelo, str(raiz), huella, corte, meses, sku or None, bodega_id or None)


@lru_cache(maxsize=16)
def _plan(modelo, raiz, huella, corte, meses, sku, bodega_id):
    datos = cargar_csv(Path(raiz), objetivo=modelo.metadata['objetivo'], corte=corte)
    pronostico = modelo.pronosticar(datos, corte, meses)
    if sku:
        pronostico = pronostico.loc[pronostico.sku == sku]
    if bodega_id:
        pronostico = pronostico.loc[pronostico.bodega_id == bodega_id]
    if pronostico.empty:
        raise LookupError('No existe esa combinación SKU/bodega en el corte')
    return planificar(datos, pronostico, modelo.metadata, corte)
