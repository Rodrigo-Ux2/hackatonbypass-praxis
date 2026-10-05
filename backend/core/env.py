"""Loads the root `.env` before reading the configuration, so the API starts without `--env-file`.

Variables already defined in the process (Compose, `--env-file`, the terminal) prevail. `CENTINELA_ENV_FILE`
chooses another file; empty disables it, as the tests do to avoid taking the real connections.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_ENV = Path(__file__).resolve().parents[2] / '.env'


def load_env() -> None:
    route = os.environ.get('CENTINELA_ENV_FILE', str(ROOT_ENV))
    if route and Path(route).is_file():
        load_dotenv(route, override=False)
