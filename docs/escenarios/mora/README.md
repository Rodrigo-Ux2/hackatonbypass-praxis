# Escenario: mora creciente

Revisión del 2026-10-03. Este escenario sigue siendo independiente de churn, pricing e inventario.

**Propósito.** Mostrar el deterioro del pago de un cliente con saldo y restricciones verificables, y proponer una acción permitida por FIN-POL-004. El caso financiero es independiente del expediente comercial de [churn](../churn/README.md). Una mora puede coincidir con menor actividad, pero su presencia no demuestra que causó la salida.

La [guía de consultas, reglas y evidencia](consultas-y-politica.md) explica las fórmulas y el ejemplo `A-0001`. La [arquitectura general](../../arquitectura-actual.md) sitúa este escenario en el flujo de agentes.

## Estado de implementación

Existe una alerta **de ejemplo** `A-0001` para C0496 en `backend/plataforma/datos_ejemplo.json`, producida por `backend/herramientas/generar_datos_ejemplo.py`. Con `DATABASE_URL`, `backend/agentes/consultas.py` calcula evidencia real al corte sobre las vistas PostgreSQL. El registro en `backend/agentes/escenarios.py` conecta esas consultas, la política y las alternativas de `backend/agentes/acciones.py` con el grafo general.

`backend/vigia/mora.py` crea episodios automáticamente al evaluar o avanzar: vencimiento >15 días, saldo abierto >cupo o aumento del tiempo de pago >50%. `backend/datos/mora.py` proporciona evidencia equivalente para CSV y PostgreSQL. El período reciente es el último mes cerrado de factura con pagos observados; la base incluye los pagos de meses anteriores. Se registran períodos, conteos y fórmula; sin base positiva el deterioro es insuficiente. La API comienza sin ejemplos cuando hay fuente y crea IDs `M-…` mediante el detector.

## Recorrido

1. Tres consultas con nombre calculan tendencia mensual de días de pago de facturas pagadas, saldos por antigüedad y exposición del cliente al corte. Cada una conserva `query_id`, parámetros, columnas, filas y huella del SQL.
2. El Analista explica los hechos y etiqueta la causa según la evidencia. Un retraso creciente puede estar demostrado como patrón de pago; la razón comercial o financiera del retraso requiere investigación.
3. Python elige alternativas que encajan con el tramo actual: recordatorio, llamada/acuerdo, pedidos de contado, bloqueo con escalamiento o revisión de cupo. El Estratega redacta sobre ese catálogo y el verificador revisa sus cifras.
4. El paquete se detiene para decisión humana. El Ejecutor genera borrador de correo, tarea o condición comercial en sandbox; no modifica un ERP real.

## Qué, consecuencias y decisión

| Hecho | Consecuencia posible | Acción según evidencia y política | Riesgo de la acción |
|---|---|---|---|
| Más días de pago | Más caja inmovilizada y mayor exposición mientras persista | Revisar tendencia y facturas abiertas; contactar según tramo | Un contacto sin contexto puede tensar la relación; registrar respuesta |
| 1 a 15 días vencido | Saldo aún recuperable con gestión temprana | Recordatorio escrito, con copia al vendedor | Mensaje prematuro o saldo desactualizado; verificar al corte |
| 16 a 30 días | Exposición más antigua | Llamada y acuerdo de pago registrado | Acuerdo sin seguimiento puede no cobrarse |
| 31 a 60 días | Riesgo mayor al seguir vendiendo a crédito | Pedidos nuevos solo de contado | Puede reducir ventas; coordinar Comercial y Cartera |
| Más de 60 días | Riesgo de seguir despachando | Bloquear despachos y escalar a Dirección Financiera | Interrumpe suministro; requiere gestión responsable |
| Saldo abierto por encima del cupo | Puede aumentar la exposición sin autorización | Revisión independiente por Dirección Financiera | No se concede cupo nuevo por aprobar una alerta |

Los montos de las alternativas son saldos del tramo o exceso sobre cupo. No son cobros asegurados ni beneficios atribuibles. Los tramos aplican a **facturas abiertas**; se restan pagos parciales conocidos hasta el corte.

## Verificación y límites

El caso C0496 ilustra el kit al 2026-09-30: saldo vencido de **$48.647.744 COP**, **14,1%** del vencido total; saldo abierto **$89.461.493** frente a cupo **$79.000.000**. La tendencia de facturas ya pagadas sube de **29,9 días** (octubre de 2025) a **65,9 días** (julio de 2026). El máximo atraso de una factura abierta es **34 días**. Son referencias de la prueba SQL `backend/tests/test_consultas_db.py`, que requiere Postgres y se omite si no está disponible. El JSON de ejemplo está conciliado con 29,9 para octubre; no se presenta como una consulta nueva.

La tendencia mensual usa solo facturas **pagadas**: las recientes todavía abiertas pueden hacer que el promedio parezca mejorar. Por eso se cruza con antigüedad y saldo abierto. El kit no incluye el motivo por el que el cliente paga tarde, acuerdos anteriores completos ni efecto real de una intervención.
