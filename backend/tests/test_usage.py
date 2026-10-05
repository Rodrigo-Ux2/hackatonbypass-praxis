from types import SimpleNamespace
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from agents.errors import AgentFailure
from agents.jev import JevClient
from agents.models import ClaudeAnthropic, FAST_MODEL
from core.store import Store
from core.usage import summarize
from core import app as api


class Text(BaseModel):
    text: str


def test_claude_counts_rejected_response_and_real_model():
    store = Store(examples=False)
    response = SimpleNamespace(model=FAST_MODEL, usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        stop_reason='refusal', stop_details=None, parsed_output=None)
    customer = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=lambda **_: response)))
    claude = ClaudeAnthropic(customer=customer, record_use=store.record_ai_use)
    with pytest.raises(AgentFailure):
        claude.structured(model=FAST_MODEL, system='s', messages=[], schema=Text)
    summary = summarize(store.event_log, persistent=False)
    assert summary.calls == 1 and summary.tokens == 1100
    assert summary.cost_usd == pytest.approx(.0015)
    assert summary.suppliers[0].models[0].model == FAST_MODEL
    assert store.integrates_log()


def test_jev_retry_does_not_duplicate_and_schema_error_does_count():
    store = Store(examples=False)
    responses = [HTTPError('url', 429, 'limited', {}, None),
        {'model': 'jev-1.13.0', 'usage': {'input_tokens': 5, 'output_tokens': 0}, 'answers': {}}]
    def transport(_):
        r = responses.pop(0)
        if isinstance(r, Exception): raise r
        return r
    jev = JevClient('test', transport=transport, wait=lambda _: None, record_use=store.record_ai_use)
    with pytest.raises(AgentFailure):
        jev.evaluate({}, {'test': {'type': 'noul'}})
    summary = summarize(store.event_log, persistent=False)
    assert summary.calls == 1
    assert summary.suppliers[1].input_tokens == 5
    assert summary.cost_usd == pytest.approx(.00000021)


def test_aggregate_does_not_duplicate_traces_and_separates_unknown_rate():
    store = Store(examples=False)
    for supplier, model, cost in [('claude', 'known', .01), ('jev', 'jev-1.13.0', .000042), ('claude', 'new', None)]:
        store.record_ai_use(dict(supplier=supplier, model=model, input_tokens=1000, output_tokens=10, cost_usd=cost))
    store.record('created_package', None, {'tokens': 3030, 'cost_usd': .010042})
    summary = summarize(store.event_log, persistent=True)
    assert summary.calls == 3 and summary.tokens == 3030
    assert summary.cost_usd == pytest.approx(.010042)
    assert summary.calls_without_rate == 1
    assert summary.suppliers[0].calls == 2
    assert summary.persistent and summary.since <= summary.until


@pytest.mark.parametrize('cache,model', [(25, FAST_MODEL), (0, 'modelo-desconocido')])
def test_cache_or_model_without_rate_invent_no_cost(cache, model):
    records = []
    response = SimpleNamespace(model=model, usage=SimpleNamespace(input_tokens=100, output_tokens=10,
        cache_read_input_tokens=cache), stop_reason='end_turn', parsed_output=Text(text='ok'))
    customer = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=lambda **_: response)))
    ClaudeAnthropic(customer=customer, record_use=records.append).structured(
        model=FAST_MODEL, system='s', messages=[], schema=Text)
    assert records[0]['cost_usd'] is None
    assert records[0]['input_tokens'] == 100 + cache


def test_endpoint_empty_and_with_usage(monkeypatch):
    store = Store(examples=False)
    monkeypatch.setattr(api, 'store', store)
    customer = TestClient(api.app)
    empty = customer.get('/ai-usage')
    assert empty.status_code == 200
    assert empty.json()['calls'] == 0 and empty.json()['since'] is None
    assert len(empty.json()['suppliers']) == 2
    store.record_ai_use(dict(supplier='jev', model='jev-1.13.0', input_tokens=100, output_tokens=5, cost_usd=.0000042))
    response = customer.get('/ai-usage').json()
    assert response['calls'] == 1 and response['tokens'] == 105
    assert response['suppliers'][1]['cost_usd'] == .0000042
