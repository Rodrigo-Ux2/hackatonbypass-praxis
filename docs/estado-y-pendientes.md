# Estado del proyecto y pendientes

Revisión del 2026-10-03 en `feat/churn-e2e`. La [matriz de cumplimiento](cumplimiento-kit.md) es la referencia de requisito, fuente, implementación y prueba. [Autoridades y planes](autoridad-y-planes-demo.md) define el alcance simulado.

## Cobertura disponible

Churn, mora, descuentos, margen y quiebre de stock tienen detección automática, evidencia al corte, propuestas, decisión humana y ejecución sandbox. Margen vigila las alzas de costo con su plazo hábil de OPE-POL-007, los precios bajo la lista y la caída del margen por línea, y atribuye cada caída a una causa ya detectada con un puente contable para no duplicar expedientes. Churn usa la fórmula oficial por pedidos y conserva deterioro/cohortes como exploración. Hay planes combinados, ofertas con validación determinista, versiones, tareas con dependencias, seguimiento 7/30/60 y cierre explícito. Chat entrega evidencia por SSE y no dispone de herramientas de escritura. Configuración muestra reglas, responsables y autonomía fija en Propone.

La interfaz permite revisar cambios guardados y artefactos. Las políticas admiten catálogo o recuperación vectorial con embeddings locales y pgvector. Pricing e inventario conservan sus servicios ML separados: no reemplazan los detectores del MVP ni reciben aprobación automática por este flujo.

## Pendientes identificados

| Área | Pendiente concreto |
|---|---|
| Proveedores reales | Validar los tres escenarios y el selector de chat con Claude/JEV y registrar fecha, modelo, resultado y costo; no había claves configuradas |
| Entorno de inventario | Ejecutar su suite en un entorno que permita cargar LightGBM; Windows Application Control bloqueó la DLL local |
| Infraestructura | Validar Compose completo y pgvector real; esta revisión usó PostgreSQL 18 local aislado |
| Evaluación comercial | Calibrar señales exploratorias y revisar falsos positivos/negativos con expertos; cumplimiento de fórmula no mide precisión |
| Producción | Validar autoridad organizacional, delegaciones, excepciones, separación de funciones, autenticación, integraciones y criterios económicos |
| Ampliaciones | Aprobación del plan mensual de inventario y fraccionamiento de pedidos |
| Quiebre de stock | Validar las probabilidades de JEV con proveedores reales; cotizaciones de proveedores alternos en lugar del costo estimado; lead time, capacidad y flete urgente reales |
| Margen | Validar con Comercial la lectura acumulada de PRECIO-001 y el criterio de explicación por residuo; elasticidad medida con experimentos de precio; vista de proveedor en `v_costos_historicos` |
| Operación a escala | Bus SSE entre procesos, recuperación de eventos perdidos y persistencia por agregados en lugar de instantánea global |

## Evidencia y límites

La [evaluación multisemilla](evaluacion-kit.json) contrasta churn con un oráculo independiente en tres cortes del kit y dos semillas aisladas. Las pruebas con PostgreSQL verifican consultas y reinicios del flujo. Frontend pasó tipos, lint y build. Los comandos, resultados y exclusiones están en [cumplimiento](cumplimiento-kit.md).

No existen resultados causales de retención, motivos de abandono ni historial completo de acuerdos/reclamos. Un ciclo anual no certifica estacionalidad. Cupo, cancelaciones y atributos de catálogo son fotos finales. La memoria de rechazos no reentrena modelos. Estas limitaciones deben seguir visibles en la demo y en cualquier ampliación.
