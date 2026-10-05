from datetime import date
from decimal import Decimal

from agents.queries import _value


def test_value_converts_postgres_types_to_json():
    assert _value(Decimal("48647744")) == 48647744 and isinstance(_value(Decimal("48647744")), int)
    assert _value(Decimal("14.1")) == 14.1
    assert _value(date(2026, 9, 30)) == "2026-09-30"
    assert _value("C0496") == "C0496"
