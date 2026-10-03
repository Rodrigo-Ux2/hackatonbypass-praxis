import copy
from urllib.error import HTTPError

import pytest

from agentes.errores import FalloAgente
from agentes.jev import ClienteJev

PREGUNTAS={'accion':{'type':'choice','instructions':'Elija','criteria':{'a':'Contacto','b':'Revisión'}},
           'evidencia':{'type':'noul','instructions':'¿Suficiente?'}}
RESPUESTA={'model':'jev-1.13.0','answers':{'accion':{'type':'choice','choice':'a',
    'probabilities':{'a':.8,'b':.2},'confidence':.6},'evidencia':{'type':'noul','noul':.7}},
    'usage':{'input_tokens':500,'output_tokens':10}}


def test_preserva_probabilidad_y_confidence_distintas():
    recibidos=[]
    def transporte(payload): recibidos.append(payload); return copy.deepcopy(RESPUESTA)
    r=ClienteJev('prueba',transporte=transporte).evaluar({'cliente':'C1'},PREGUNTAS)
    assert r['answers']['accion']['confidence']==.6
    assert r['answers']['accion']['probabilities']['a']==.8
    assert recibidos[0]['model']=='jev-1.13.0'


@pytest.mark.parametrize('cambio',['incompleto','opcion','nan','suma'])
def test_respuestas_invalidas_no_se_consumen(cambio):
    r=copy.deepcopy(RESPUESTA)
    if cambio=='incompleto': del r['answers']['evidencia']
    if cambio=='opcion': r['answers']['accion']['choice']='transferir_dinero'
    if cambio=='nan': r['answers']['evidencia']['noul']=float('nan')
    if cambio=='suma': r['answers']['accion']['probabilities']['a']=.1
    with pytest.raises(FalloAgente): ClienteJev('prueba',transporte=lambda _:r).evaluar({},PREGUNTAS)


def test_429_respeta_retry_after_y_no_reintenta_401():
    esperas=[]; respuestas=[HTTPError('url',429,'limited',{'Retry-After':'2'},None),RESPUESTA]
    def transporte(_):
        r=respuestas.pop(0)
        if isinstance(r,Exception): raise r
        return r
    ClienteJev('prueba',transporte=transporte,esperar=esperas.append).evaluar({},PREGUNTAS)
    assert esperas==[2]
    respuestas[:]=[HTTPError('url',401,'invalid',{},None)]
    with pytest.raises(FalloAgente): ClienteJev('prueba',transporte=transporte,esperar=esperas.append).evaluar({},PREGUNTAS)
    assert esperas==[2]
