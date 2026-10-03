"""Umbrales del módulo. Viven aquí (no dispersos en el código) para ajustarlos con el arnés de evaluación."""

import os

DETECTOR_VERSION = "precios-1.0"

# OPE-POL-007 §4: "si el costo sube más de 5%, revisar el precio en máximo 10 días hábiles"
UMBRAL_ALZA_COSTO = 0.05
DIAS_HABILES_REVISION = 10

# metricas.yaml → margen_pct: caída > 3 puntos vs. 8 semanas previas, o bajo el mínimo de la línea
SEMANAS_RECIENTES = 4
SEMANAS_BASE = 8
CAIDA_MARGEN_PUNTOS = 3.0

# COM-POL-002 §5: dos semanas consecutivas fuera de política → pierde la facultad de cotizar sin revisión
SEMANAS_CONSECUTIVAS_SANCION = 2
# COM-POL-002 §2: el tope con aprobación especial es el tope + 3 puntos
PUNTOS_APROBACION_ESPECIAL = 3

# Ventanas de los detectores de precio distinto a lista y venta bajo costo
DIAS_VENTANA_PRECIO = 60

# Modelo de precio
COLCHON_MARGEN_PUNTOS = 1.0       # margen objetivo = mínimo de la línea + colchón
ALZA_MAXIMA_PRECIO = 0.20         # no proponer más de 20% de una vez (más → escalonado)
DIAS_DEMANDA = 60                 # ventana de demanda base
ELASTICIDAD_PRIOR = -1.0          # consumo masivo B2B; se combina con la estimada (encogimiento bayesiano)
ELASTICIDAD_PRIOR_SD = 0.5
ELASTICIDAD_RANGO = (-3.0, -0.2)

# Modelos (plan, ADR-04). Sin ANTHROPIC_API_KEY se usan plantillas determinísticas.
MODELO_RAZONAMIENTO = os.environ.get("CENTINELA_MODELO_RAZONAMIENTO", "claude-sonnet-5-5")
PRECIO_USD_POR_MTOK = {"claude-sonnet-5-5": (2.0, 10.0)}  # entrada, salida (platform.claude.com, 2026-10)
PROMPT_VERSION = "precios-1"
