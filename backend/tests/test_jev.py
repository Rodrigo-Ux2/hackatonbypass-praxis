import copy
from urllib.error import HTTPError

import pytest

from agents.errors import AgentFailure
from agents.jev import JevClient

QUESTIONS={'action':{'type':'choice','instructions':'Elija','criteria':{'a':'Contacto','b':'Revisión'}},
           'evidence':{'type':'noul','instructions':'¿Suficiente?'}}
RESPONSE={'model':'jev-1.13.0','answers':{'action':{'type':'choice','choice':'a',
    'probabilities':{'a':.8,'b':.2},'confidence':.6},'evidence':{'type':'noul','noul':.7}},
    'usage':{'input_tokens':500,'output_tokens':10}}


def test_preserves_distinct_probability_and_confidence():
    received=[]
    def transport(payload): received.append(payload); return copy.deepcopy(RESPONSE)
    r=JevClient('test',transport=transport).evaluate({'customer':'C1'},QUESTIONS)
    assert r['answers']['action']['confidence']==.6
    assert r['answers']['action']['probabilities']['a']==.8
    assert received[0]['model']=='jev-1.13.0'


@pytest.mark.parametrize('change',['incomplete','option','nan','total_sum'])
def test_invalid_responses_are_not_consumed(change):
    r=copy.deepcopy(RESPONSE)
    if change=='incomplete': del r['answers']['evidence']
    if change=='option': r['answers']['action']['choice']='transfer_money'
    if change=='nan': r['answers']['evidence']['noul']=float('nan')
    if change=='total_sum': r['answers']['action']['probabilities']['a']=.1
    with pytest.raises(AgentFailure): JevClient('test',transport=lambda _:r).evaluate({},QUESTIONS)


def test_429_honors_retry_after_and_does_not_retry_401():
    waits=[]; responses=[HTTPError('url',429,'limited',{'Retry-After':'2'},None),RESPONSE]
    def transport(_):
        r=responses.pop(0)
        if isinstance(r,Exception): raise r
        return r
    JevClient('test',transport=transport,wait=waits.append).evaluate({},QUESTIONS)
    assert waits==[2]
    responses[:]=[HTTPError('url',401,'invalid',{},None)]
    with pytest.raises(AgentFailure): JevClient('test',transport=transport,wait=waits.append).evaluate({},QUESTIONS)
    assert waits==[2]
