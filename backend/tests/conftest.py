import json
import os
from pathlib import Path

import pytest

# Tests never take the connections or keys from the root .env.
os.environ['CENTINELA_ENV_FILE'] = ''

from contracts.alert import AlertStatus
from contracts.package import DecisionPackage
from core import app as application
from core.app import store

PACKAGE_A0001 = Path(__file__).parent / "data" / "package_a0001.json"


@pytest.fixture(autouse=True)
def _clean_status(monkeypatch):
    # With DATABASE_URL and a Claude key in the environment, no test uses the real Lookout or Claude.
    monkeypatch.setattr(application, "lookout", None)
    monkeypatch.setattr(application, "monitor", None)
    monkeypatch.setattr(application, "orchestrator", None)
    store.restart(None)


@pytest.fixture
def proposal_a0001():
    """A-0001 in proposal status with the example Decision Package, as if the orchestrator had built it."""
    store.packages["A-0001"] = DecisionPackage.model_validate(json.loads(PACKAGE_A0001.read_text(encoding="utf-8")))
    store.change_status("A-0001", AlertStatus.in_analysis, "test")
    store.change_status("A-0001", AlertStatus.proposal, "test")
    return store.alerts["A-0001"]
