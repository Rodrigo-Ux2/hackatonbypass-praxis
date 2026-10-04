"""Carga el `.env` de la raíz antes de leer la configuración, para arrancar la API sin `--env-file`.

Las variables ya definidas en el proceso (Compose, `--env-file`, la terminal) prevalecen. `CENTINELA_ENV_FILE`
elige otro archivo; vacío lo desactiva, como hacen las pruebas para no tomar las conexiones reales.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ_ENV = Path(__file__).resolve().parents[2] / '.env'


def cargar_entorno() -> None:
    ruta = os.environ.get('CENTINELA_ENV_FILE', str(RAIZ_ENV))
    if ruta and Path(ruta).is_file():
        load_dotenv(ruta, override=False)
