# Documentación de Centinela

Revisión del **2026-10-03** contra `main` (`908ef09`): código, configuración, contratos, pruebas e informes versionados. Los resultados históricos conservan su procedencia; esta revisión documental no los presenta como nuevas ejecuciones.

Entradas principales: [Cumplimiento del kit](cumplimiento-kit.md), [autoridad y planes de demo](autoridad-y-planes-demo.md) y [demo de cinco minutos](demo-cinco-minutos.md).

## Guías generales

| Necesidad | Documento |
|---|---|
| Instalar y arrancar | [README principal](../README.md) y [operación y validación](operacion-y-validacion.md) |
| Entender componentes, flujos y persistencia | [Arquitectura actual](arquitectura-actual.md) |
| Conocer fuentes, cortes temporales y políticas | [Datos y políticas](datos-y-politicas.md) |
| Consumir y exportar políticas por módulo | [Catálogo JSONL](../knowledge/README.md) |
| Integrar API, contratos y eventos | [Contratos y API](contratos-y-api.md) |
| Ver cobertura del reto, límites y trabajo pendiente | [Estado y pendientes](estado-y-pendientes.md) |
| Agregar un flujo de agentes o un servicio analítico | [Guía para agregar un escenario](guia-agregar-escenario.md) |
| Trabajar en la interfaz | [Frontend](../frontend/README.md) y [producto](../PRODUCT.md) |

## Escenarios

| Escenario | Alcance disponible | Documentación |
|---|---|---|
| Churn | Detección automática, investigación, tareas comerciales y seguimiento | [Guía](escenarios/churn/README.md), [datos y reglas](escenarios/churn/datos-y-reglas.md), [alcance y límites](escenarios/churn/alcance-y-limitaciones.md), [replay](escenarios/churn/evaluacion-kit.json) |
| Mora y cartera | Vigía SQL al avanzar, pantalla Cartera, evidencia y riesgo ML, aprobación, tareas sandbox y verificación 7/30/60 | [Guía](escenarios/mora/README.md), [consultas y política](escenarios/mora/consultas-y-politica.md), [replay SQL](escenarios/mora/evaluacion-kit.json) |
| Descuentos | Control semanal PASA/NO PASA por vendedor, alerta al gerente, evaluación de beneficio con Claude y medidas de COM-POL-002 | [Guía](escenarios/descuentos/README.md) |
| Ventas bajo costo | Aviso inmediato al evaluar la venta, pérdida facturada y aporte del vendedor; informe para el gerente con Claude, revisión y bitácora | [Guía](escenarios/bajo-costo/README.md) |
| Margen | Alza de costo sin revisión de precio (OPE-POL-007), precio bajo la lista, caída de margen por línea con puente contable; agentes, medidas, API y pantalla | [Guía](escenarios/margen/README.md), [replay](escenarios/margen/evaluacion-kit.json) |
| Pricing | Modelo CatBoost y optimizador ante nuevo costo; API/CLI, simulador en la pantalla Margen y anexo del flujo de margen | [Guía y evaluaciones](escenarios/pricing/README.md) |
| Quiebre de stock | Control diario de cobertura y órdenes vencidas, quiebre proyectado con LightGBM, opciones de proveedor con riesgo-beneficio evaluadas por JEV, aprobación y sandbox | [Guía](escenarios/quiebre/README.md), [replay](escenarios/quiebre/evaluacion-kit.json) |
| Inventario | Modelo LightGBM, compras y reajustes de OC; pantalla/API/CLI | [Guía](escenarios/inventario/README.md) |

## Fuentes y mantenimiento

La [transcripción del reto](<../Hackathon By Paseo.pptx.md>) se conserva como fuente original, con una nota que la distingue del producto actual. El kit local y sus documentos pertenecen al material de entrada y no se editan para describir la aplicación.

Los antiguos planes del MVP y de orquestación, junto con la guía de arquitectura propuesta, fueron sustituidos por estas guías. Su historia permanece en Git. Las decisiones todavía pertinentes se consolidaron en arquitectura, datos, contratos y pendientes; no se mantienen instrucciones para volver a implementar módulos ya existentes.

El [diseño inicial de mora](superpowers/specs/2026-10-02-mora-vigia-ml-design.md) y el [registro de integración](merges/2026-10-03-churn-e2e-en-mora-vigia-ml.md) son antecedentes históricos con notas sobre los cambios posteriores. Para operar usa las guías actuales, no los comandos relativos a un `HEAD` antiguo.

Al cambiar una función, actualiza su escenario y las guías generales afectadas. Los esquemas completos viven en Pydantic/OpenAPI; evita duplicarlos como especificaciones manuales. Los resultados de evaluaciones deben indicar corte, método y origen del informe.
