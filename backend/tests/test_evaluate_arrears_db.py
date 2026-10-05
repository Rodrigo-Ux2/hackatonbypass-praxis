"""Arrears evaluator over the official kit in a disposable database; the app's database is not touched."""
import os
from datetime import date
from pathlib import Path

import pytest

from tools.evaluate_arrears import evaluate, seeded

ADMIN = os.getenv('TEST_APP_ADMIN_URL')
# KIT_DIR from .env is relative to the repository root.
KIT = Path(__file__).resolve().parents[2] / os.getenv('KIT_DIR', 'data/Kit_Equipos')


def test_seeded_is_measured_only_with_trend_alerts():
    evaluation = {'replay': {'trends': [{'customer': 'C2', 'created': '2026-07-01'}, {'customer': 'C1', 'created': '2026-07-09'}],
                             'inbox': [{'customer': 'C1'}]}}
    result = seeded(evaluation, 'C1')
    assert result['detected_trend'] and result['first_trend_alert'] == '2026-07-09'
    assert result['in_inbox'] and result['other_trends'] == [{'customer': 'C2', 'created': '2026-07-01'}]
    assert not seeded(evaluation, 'C9')['detected_trend']


@pytest.mark.db
@pytest.mark.skipif(not ADMIN or not (KIT / 'datos/csv').is_dir(), reason='Falta TEST_APP_ADMIN_URL o el kit en KIT_DIR')
def test_official_kit_replay_matches_the_kit_and_finds_c0496():
    result = evaluate(ADMIN, KIT, KIT / 'datos/csv', date(2026, 7, 1), date(2026, 7, 10))
    assert result['replay']['trends'] == [{'customer': 'C0496', 'created': '2026-07-09'}]
    contrast = result['kit_contrast']
    assert contrast['customers_with_differences'] == 0 and contrast['customers_with_balance'] == 414
    assert contrast['total_overdue_cop']['centinela'] == contrast['total_overdue_cop']['kit']
