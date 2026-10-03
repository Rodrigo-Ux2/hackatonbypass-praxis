from datetime import date
from decimal import Decimal

from agentes.consultas import _valor


def test_valor_convierte_tipos_de_postgres_a_json():
    assert _valor(Decimal("48647744")) == 48647744 and isinstance(_valor(Decimal("48647744")), int)
    assert _valor(Decimal("14.1")) == 14.1
    assert _valor(date(2026, 9, 30)) == "2026-09-30"
    assert _valor("C0496") == "C0496"
