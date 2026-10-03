# Escenario: mora creciente

Revisión del 2026-10-03. Este escenario sigue siendo independiente de churn, pricing e inventario.

**Propósito.** Mostrar el deterioro del pago de un cliente con saldo y restricciones verificables, y proponer una acción permitida por FIN-POL-004. El caso financiero es independiente del expediente comercial de [churn](../churn/README.md). Una mora puede coincidir con menor actividad, pero su presencia no demuestra que causó la salida.

La [guía de consultas, reglas y evidencia](consultas-y-politica.md) explica las fórmulas y el ejemplo `A-0001`. La [arquitectura general](../../arquitectura-actual.md) sitúa este escenario en el flujo de agentes.

## Estado de implementación

Existe una alerta **de ejemplo** `A-0001` para C0496 en `backend/plataforma/datos_ejemplo.json`, producida por `backend/herramientas/generar_datos_ejemplo.py`. Con `DATABASE_URL`, `backend/agentes/consultas.py` calcula evidencia real al corte sobre las vistas PostgreSQL. El registro en `backend/agentes/escenarios.py` conecta esas consultas, la política y las alternativas de `backend/agentes/acciones.py` con el grafo general.

Con `DATABASE_URL`, el Vigía SQL (`backend/vigia/mora.py` y `backend/vigia/cartera.py`) crea alertas `A-…` al avanzar el reloj: tendencia de pago (`mora_creciente`, mediana reciente más de 50% sobre el histórico, sin sesgo de supervivencia), vencido por tramo (`cartera_vencida`), saldo sobre el cupo (`sobrecupo`) y concentración de más del 10% del vencido total (`concentracion_cartera`). Los casos que una alerta de tendencia ya cubre se suprimen o se fusionan en ella.

Triage: la tendencia va a la Bandeja; la concentración y el tramo de más de 60 días también, solo con vencido material (`UmbralesCartera.monto_material_cop`, 5 millones). Ese monto es calibración del equipo, no de FIN-POL-004: sin él, con poca cartera vencida total, clientes con menos de un millón pasaban del 10% como críticos. En el año del kit quedan 23 alertas con `bandeja = bandeja` y 254 en el Digest. Ninguna alerta de cartera se lista en la Bandeja: la pestaña Cartera (`/cartera`, `GET /cartera/control`) muestra primero las que piden decisión, luego el saldo por tramo con la acción que manda la política y los clientes con algún disparador, enlazados a sus expedientes. La portada solo indica cuántas esperan decisión y su vencido, contado una vez por cliente. Las alertas ejecutadas se verifican a 7, 30 y 60 días (`backend/vigia/resultados.py`) y exponen `verificaciones` en el detalle. El diseño está en `docs/superpowers/specs/2026-10-02-mora-vigia-ml-design.md`.

La evidencia de los agentes sale de SQL (tendencia, antigüedad, exposición y el modelo de riesgo de mora de `backend/agentes/riesgo_mora.py`). Sin base de datos, `backend/datos/mora.py` da evidencia equivalente desde el snapshot CSV. `backend/vigia/mora_snapshot.py` conserva el detector sobre snapshot (vencimiento >15 días, saldo >cupo, deterioro >50%) solo para la evaluación fuera de línea de `backend/herramientas/evaluar_kit.py`; no corre en la API para no duplicar alertas de mora.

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
