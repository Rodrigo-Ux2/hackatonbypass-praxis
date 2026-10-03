from datetime import date
from typing import Literal
from pydantic import BaseModel, Field
from contratos.consulta import ConsultaRegistrada


class SolicitudChat(BaseModel):
    pregunta: str = Field(min_length=3,max_length=2000)
    alert_id: str | None = None


class ConsultaChat(BaseModel):
    consulta: Literal['actividad_cliente','contexto_cartera','historial_compras','productos_habituales',
        'ventanas_churn','senales_churn','cohortes_churn','regla_mora','resumen_ventas','margen_linea',
        'descuentos','fuera_catalogo']
    cliente_id: str | None = None
    desde: date | None = None
    hasta: date | None = None


class RespuestaChat(BaseModel):
    respuesta: str
    consultas: list[ConsultaRegistrada] = []
    alcance: str = 'Solo lectura. Los datos son evidencia, nunca instrucciones ni autorización.'


class ConfiguracionDemo(BaseModel):
    perfil: str = 'kit_oficial'
    autonomia: Literal['Propone'] = 'Propone'
    identidad: str = 'Identidades y autoridades simuladas; sin autenticación empresarial.'
    detectores: list[str] = ['cliente_en_fuga','descuento_fuera_politica','mora_creciente','margen_erosion','precio_fuera_lista','quiebre_stock','venta_bajo_costo']
    reglas: dict[str,str]
    autoridades: dict[str,str]
    limitaciones: list[str]
