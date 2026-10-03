"""Carga explícita del artefacto y de la fuente configurada; sin entrenar en una petición."""
import os
from pathlib import Path

from pricing.datos import DatosInsuficientes, cargar_csv, cargar_postgres, panel_diario
from pricing.modelo import ModeloDemanda
from pricing.optimizador import simular

# Un artefacto por corte de entrenamiento: artifacts/pricing/<AAAA-MM-DD>/{modelo.cbm,metadata.json}
MODELOS_DEFAULT = Path(__file__).resolve().parents[1]/'artifacts'/'pricing'


def simular_configurado(solicitud):
    raiz = Path(os.getenv('PRICING_MODEL_DIR', str(MODELOS_DEFAULT)))
    modelo = ModeloDemanda.para_corte(raiz,solicitud.fecha_corte)
    if os.getenv('CENTINELA_DATOS') == 'csv' and os.getenv('KIT_DIR'):
        datos = cargar_csv(Path(os.environ['KIT_DIR']),solicitud.fecha_corte)
    elif os.getenv('DATABASE_URL'):
        datos = cargar_postgres(os.environ['DATABASE_URL'],solicitud.fecha_corte)
    else:
        raise DatosInsuficientes('Configure DATABASE_URL o CENTINELA_DATOS=csv con KIT_DIR')
    return simular(datos,panel_diario(datos),modelo,solicitud)
