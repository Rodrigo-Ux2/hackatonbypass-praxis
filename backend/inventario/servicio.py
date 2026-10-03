"""Adaptador de aplicación: carga artefactos entrenados, nunca entrena en un GET."""
import os
from pathlib import Path

from inventario.datos import cargar_csv
from inventario.modelo import ModeloDemanda
from inventario.planificacion import planificar


def ruta_modelo():
    return Path(os.getenv('INVENTARIO_MODELO_DIR', Path(__file__).resolve().parents[1] / 'artifacts' / 'inventario'))


def cargar_modelo():
    ruta = ruta_modelo()
    if not (ruta / 'metadata.json').is_file() or not (ruta / 'modelo.txt').is_file():
        raise FileNotFoundError('Entrene el modelo con python -m herramientas.inventario entrenar')
    return ModeloDemanda.cargar(ruta)


def generar_plan(corte, meses=3, sku=None, bodega_id=None):
    modelo = cargar_modelo()
    raiz = os.getenv('INVENTARIO_KIT_DIR') or os.getenv('KIT_DIR')
    if not raiz:
        raise FileNotFoundError('Configure INVENTARIO_KIT_DIR o KIT_DIR con los CSV del kit')
    datos = cargar_csv(raiz, objetivo=modelo.metadata['objetivo'], corte=corte)
    pronostico = modelo.pronosticar(datos, corte, meses)
    if sku:
        pronostico = pronostico.loc[pronostico.sku == sku]
    if bodega_id:
        pronostico = pronostico.loc[pronostico.bodega_id == bodega_id]
    if pronostico.empty:
        raise LookupError('No existe esa combinación SKU/bodega en el corte')
    return planificar(datos, pronostico, modelo.metadata, corte)
