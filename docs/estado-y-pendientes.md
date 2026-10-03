# Estado del proyecto y pendientes

Revisión del 2026-10-03 sobre `main`, después de integrar inventario y pricing (`b555414`). Sustituye los cronogramas iniciales que describían como futuras piezas ya construidas.

## Cobertura del reto

| Área | Estado verificable | Falta |
|---|---|---|
| Churn | Detección, cohortes, evidencia, agentes, propuesta, aprobación y seguimiento | Calibración temporal/comercial de señales exploratorias y evaluación multisemilla |
| Mora | Consultas SQL, reglas financieras, grafo y ejemplo A-0001 | Detector que cree expedientes reales y recorrido de demo reproducible con fuente configurada |
| Margen/pricing | CatBoost global y optimizador de precios ante costo nuevo | Detector de erosión integrado al Vigía; pantalla, propuesta y aprobación de pricing |
| Stock/inventario | LightGBM global, plan mensual, reajustes por OC y pantalla | Detector de quiebres en Bandeja e integración de aprobación/seguimiento; evaluación de proveedores |
| Descuentos/precio fuera de lista | Control semanal PASA/NO PASA (descuento efectivo, aprobación especial, semanas consecutivas), detector en el barrido, evidencia de beneficio, evaluación con Claude, medidas de COM-POL-002, pantalla `/descuentos` | Recorrido con la API real de Claude sobre el kit; detección de fraccionamiento de pedidos |
| Plataforma | Persistencia opcional, trabajos, SSE, bitácora y sandbox | Validación operativa con Postgres real en el entorno de integración y ejecución con proveedores reales |
| Interfaz | Bandeja, detalle, dictamen, seguimiento, bitácora e inventario | Chat y Configuración |
| Políticas | Catálogo JSONL validado, consumo por módulo/fecha, API y exportación para embeddings | Generación de embeddings e indexación/búsqueda vectorial |
| Evaluación | Tests controlados, replay churn y validaciones ML | Arnés multisemilla de detectores y métricas operativas de intervenciones |

El reto pide al menos tres detectores y Chat. Tener cuatro carpetas de escenarios no acredita ese cumplimiento: churn y descuentos están conectados al barrido automático. Las simulaciones ML aportan funcionalidades adicionales, pero no reemplazan esos detectores.

## Orden de trabajo propuesto

1. Integrar detectores faltantes con consultas al corte, deduplicación y casos de evaluación, usando pricing/inventario donde sus resultados sean pertinentes.
2. Completar recorridos reproducibles de demo con fuente real: creación de alertas, propuesta, decisión y artefactos; comprobar persistencia y recuperación de trabajos. Conciliar el ejemplo de mora con la referencia SQL: octubre figura con 29,8 días en la muestra y 29,9 en la prueba de consulta.
3. Incorporar Chat con herramientas acotadas y evidencia, y Configuración con umbrales explícitos. Los umbrales actuales viven en código, no en una pantalla configurable.
4. Evaluar precisión, falsos positivos y anticipación con más fechas/semillas. Separar precisión del detector de error predictivo y éxito comercial.
5. Validar decisiones ML con datos de variación de precios y suministro, monitorear error y definir actualización de modelos antes de ampliar su uso.

Esta lista es una propuesta de prioridades, no trabajo ejecutado ni compromiso de fechas.

## Límites que condicionan las decisiones

- No hay resultados causales de campañas de retención, historial de reclamos ni motivos de abandono. Churn recomienda investigar cuando falta explicación.
- Pricing extrapola con una elasticidad de referencia configurable; su VIABLE/INVIABLE depende de ese supuesto y usa ganancia histórica normalizada.
- Inventario planifica por periodo con supuestos de recepción; no garantiza cobertura cada día ni permisos contractuales para cancelar.
- Los datos cubren un solo año y varios atributos son foto final; no se certifica estacionalidad anual.
- La identidad/rol de la API es declarada por el cliente. No hay autenticación empresarial, conectores ERP/CRM ni ejecución productiva.
- Langfuse, búsqueda vectorial, registro central de modelos, reentrenamiento automático y bus SSE entre réplicas no están implementados.

## Evidencia de la integración

La comprobación de `b555414` obtuvo **142 tests aprobados y 4 omitidos por Postgres**, typecheck y lint correctos, lockfile consistente y configuración Compose válida. Se confirmó que pricing conserva su resultado tras compartir pandas 2.3.3 con inventario.

No equivale a haber validado Docker de extremo a extremo, base real, todos los proveedores LLM o un build de producción. Los informes de modelos deben leerse con su corte y método; los resultados del kit no prueban desempeño en otra distribuidora.

## Documentación consolidada

Los planes iniciales de implementación y orquestación y la guía conceptual extensa se retiraron por duplicar o contradecir el estado actual. Sus decisiones útiles están en [arquitectura](arquitectura-actual.md), [datos](datos-y-politicas.md), [contratos](contratos-y-api.md) y esta lista. Git conserva sus versiones históricas.

La presentación del hackatón, el kit y los diagramas iniciales siguen siendo referencias de origen. Los diagramas iniciales no se usan como inventario de funciones; el Mermaid de arquitectura describe el código actual.
