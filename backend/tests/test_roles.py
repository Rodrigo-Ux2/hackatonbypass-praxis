from datetime import datetime, timezone

import pydantic
import pytest

from agents import roles
from agents.scenarios import SCENARIOS
from contracts.alert import AlertType
from contracts.package import PreviousRejection
from core.app import store

SCENARIO = SCENARIOS[AlertType.growing_arrears]


def _queries():
    return [store.queries[q] for q in ("Q-0001", "Q-0002", "Q-0003")]


def test_analyst_prompt_delimits_evidence_policy_and_rejections():
    rejection = PreviousRejection(alert_id="A-0001", reason="Ya existe un acuerdo de pago",
                            decided_at=datetime(2026, 9, 1, tzinfo=timezone.utc))
    prompt = roles.analyst_prompt(store.alerts["A-0001"], SCENARIO, _queries(), [rejection])
    assert '<consulta query_id="Q-0001"' in prompt and "</consulta>" in prompt
    assert '<politica chunk_id="FIN-POL-004-SEG-31-60">' in prompt
    assert "<rechazo>Ya existe un acuerdo de pago</rechazo>" in prompt


def test_drafting_schema_only_admits_allowed_actions():
    schema = roles.drafting_schema(["cash_only_orders", "payment_agreement_call"])
    assert schema.__name__ == "StrategistDrafting"
    with pytest.raises(pydantic.ValidationError):
        schema.model_validate({"recommended_action": "block_all", "summary": "x", "risks": []})


def test_retry_appends_at_the_end_without_editing_the_previous():
    original = [{"role": "user", "content": "evidence"}]
    new = roles.with_retry(original, {"summary": "x"}, ["«121%» no aparece"])
    assert original == [{"role": "user", "content": "evidence"}]
    assert [m["role"] for m in new] == ["user", "assistant", "user"]
    assert "121%" in new[-1]["content"]


def test_without_combinable_actions_the_schema_offers_no_plans():
    without_steps = roles.drafting_schema(["cash_only_orders", "review_credit_limit"], [])
    assert "plans" not in without_steps.model_fields
    with_steps = roles.drafting_schema(["contact", "offer"], ["contact"])
    assert "plans" in with_steps.model_fields
    with pytest.raises(pydantic.ValidationError):  # it only combines actions that have steps
        with_steps.model_validate({"recommended_action": "offer", "summary": "x", "risks": [],
                                  "plans": [{"actions": ["offer"]}]})
