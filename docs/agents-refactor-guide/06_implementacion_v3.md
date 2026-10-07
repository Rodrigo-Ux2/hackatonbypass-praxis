# Implementación del entorno agéntico v3

Este documento describe la implementación del plan corregido. Para esta entrega, sus decisiones sustituyen las propuestas anteriores de tres buscadores, RRF, promoción de cualquier hipótesis y evaluación final de acciones por JEV.

## Alcance

El backend ofrece opciones tipadas para los nueve escenarios registrados. Se conservaron los cálculos de los catálogos, detectores, modelos, chat e informes independientes. El frontend no se modificó; deberá adoptar el contrato de decisiones v3 cuando se aborde su integración.

La implementación se divide en:

| Componente | Archivo |
|---|---|
| Contratos de contexto, señales, opciones, simulación y conocimiento | `backend/contracts/agentic.py` |
| Matriz determinista de permisos y obligaciones | `backend/agents/decision_catalog.py` |
| Grafo, revisión de contexto y puerta humana | `backend/agents/environment.py` |
| Hash canónico de consultas y políticas | `backend/agents/context.py` |
| Presupuestos, ruta JEV y puerto de simulación | `backend/agents/runtime.py` |
| Herramientas registradas por escenario | `backend/agents/research.py` |
| Memoria canónica, retrieval y promoción | `backend/knowledge/decision_memory.py` |
| API de decisión y revisión de conocimiento | `backend/core/agentic.py` |
| Estado, migración, auditoría y reanálisis | `backend/core/store.py`, `backend/core/jobs.py` |

`agents.graph` conserva el punto de entrada de Python, pero construye exclusivamente el grafo nuevo (`agentic-3`).

## Opciones y obligaciones

| Escenario | Aprobadores | Protección determinista |
|---|---|---|
| Churn | commercial, management | Catálogo diagnóstico; las ofertas se calculan y validan por separado. Esperar no concede crédito ni descuentos. |
| Mora creciente | receivables, management | Incluye la medida del tramo actual. Sin mora se permite investigar el deterioro. |
| Cartera vencida | receivables, management | Una acción de un tramo inferior no reemplaza la del tramo vigente. |
| Sobrecupo | receivables, management | Revisión financiera y restricción de pedidos que excedan el cupo; revisar no aumenta el límite. |
| Concentración | receivables, management | Conserva las medidas de mora y la dependencia de exposición/concentración. |
| Descuentos | management | Cada acción conserva las medidas aplicables de COM-POL-002. |
| Margen | management | Revisión de precios/plazos y escalamiento bajo costo; tareas obligatorias aun sin propuesta cuantificable. |
| Precio fuera de lista | management | Verificación, corrección y escalamiento correspondiente; las medidas al vendedor pertenecen a descuentos. |
| Stockout | management | Avisos, contacto por órdenes vencidas y priorización; sin alternativa cuantificada conserva tareas ejecutables. |

Los resultados del catálogo distinguen `available`, `no_intervention_needed`, `missing_evidence` y `policy_blocked`. Solo la evidencia positiva habilita `NO_ACTION`. Las consultas obligatorias ausentes, truncadas u obsoletas no habilitan `WAIT`, `MONITOR` ni `NO_ACTION`.

Cuando existen obligaciones ejecutables, las alternativas `ACT` las incorporan. Un paquete detenido (contradicción o pregunta reportada por el modelo, evidencia insuficiente, falta de progreso o presupuesto agotado) conserva las opciones `ACT` obligatorias del catálogo determinista y añade el motivo de parada a sus incertidumbres: una parada agrega limitaciones, pero no puede retirar el plan que exige la política. Solo sin obligaciones ejecutables el paquete detenido ofrece únicamente `ESCALATE`, que registra una necesidad de revisión.

Las composiciones comerciales y los anexos de oferta siguen disponibles. Incorporar una oferta genera otra revisión de contexto y otra versión del paquete; obliga a aprobar esa versión y a recalcular la oferta antes de ejecutarla.

## Contexto y control del grafo

Cada análisis tiene `analysis_id` y revisiones inmutables numeradas. Los nodos auditan la revisión leída. Cada resultado de herramienta crea otra revisión y descarta las verificaciones afectadas. El paquete señala su revisión final; los análisis sustituidos no pueden publicar paquetes sobre el expediente actual.

El grafo construye contexto, analiza, verifica cifras/referencias, evalúa pendientes, investiga o reconcilia cuando corresponde, prepara opciones verificadas y se interrumpe ante la decisión humana. Los motivos de parada quedan en `stop_reason` y en la auditoría.

JEV elige únicamente entre rutas habilitadas. Se acepta su propuesta con confianza >= 0,70. Sin proveedor, con error o con confianza menor, se usa la ruta determinista. No existe un paso final de JEV que autorice acciones. Además, al construir el contexto JEV revisa cada fragmento de política en busca de instrucciones dirigidas a una IA; solo marca `flagged_suspicious` para el revisor. Sin JEV o si falla, queda la detección por expresión regular y la degradación se audita en `policy_screening`. Una solicitud de simulación sin proveedor operativo se registra como limitación en la ruta y no detiene el análisis.

Los presupuestos iniciales son 6 llamadas LLM, 12 JEV, 4 rondas de herramientas, 5 simulaciones y 180 segundos. Se reservan antes de consumir proveedores y quedan en el estado persistente. Los clientes del grafo desactivan los reintentos internos no contabilizados y reciben un timeout acotado por el tiempo restante; el grafo reintenta hasta dos veces los fallos transitorios (conexión, timeout, 408/409/429/5xx), y cada intento consume el mismo presupuesto. Si el tiempo o las llamadas se agotan esperando al proveedor, el análisis termina con `budget_exhausted` y un paquete determinista; los fallos no transitorios siguen dejando la alerta en `error`. El tiempo cuenta solo la ejecución activa: al reintentar un análisis, el tiempo pasado en error o en la cola no se cobra. Una estrategia ya verificada no se descarta porque el reloj termine durante el empaquetado. Chat e informes mantienen sus propios clientes.

El puerto operativo de simulación devuelve `unavailable`. `FixtureSimulator` exige crear el orquestador con `evaluation=True` y registra procedencia fixture. No se publica como opción ejecutable `SIMULATE`.

## Aprobación y cambio material

Cada opción incluye las consultas obligatorias del adaptador, las referencias que respaldan sus parámetros/análisis y las reglas/políticas aplicables. El hash incorpora resultados, parámetros, definición de consulta, corte y versión de la matriz. Normaliza filas/columnas y números; excluye identificadores de consulta aleatorios, duración y fecha técnica de ejecución.

Antes de aprobar y de ejecutar se vuelven a consultar esas dependencias. En fuentes con caché se fuerza la lectura actual. Un cambio en una consulta obligatoria bloquea aunque el modelo no la haya citado. No se usa el hash global del snapshot como condición de aprobación: los cambios ajenos al ámbito pueden aprobarse; los que afectan concentración u otra métrica relevante bloquean.

Las ediciones de nota/plazo o fecha de revisión generan otra versión del paquete. No se acepta cambiar parámetros durante `approve`. Las políticas se vuelven a leer al validar; cambios de política requieren reanálisis con un proceso que tenga cargado el catálogo actualizado.

## API

Se conservan `POST /alerts/{id}/analyze`, `GET /alerts/{id}` y `POST /alerts/{id}/decision`. El paquete usa `version_schema: "3.0"`.

Aprobación:

```json
{
  "decision": "approve",
  "option_id": "diagnosis_contact",
  "package_version": 1,
  "user": "comercial.demo",
  "role": "commercial"
}
```

El identificador se toma de `package.options`; puede representar una composición con medidas obligatorias. La API de decisión rechaza el antiguo campo `action_id`. El endpoint independiente de ofertas conserva su `OfferRequest`.

Solicitud de más análisis:

```json
{
  "decision": "request_more_analysis",
  "package_version": 1,
  "reason": "Contrastar el cambio comercial con el historial del cliente.",
  "user": "comercial.demo",
  "role": "commercial"
}
```

`GET /alerts/{alert_id}/analyses/{analysis_id}` permite consultar revisiones, presupuesto y motivo de parada del análisis, incluidos análisis anteriores del mismo entorno.

| Opción aprobada | Estado | Ejecución y seguimiento |
|---|---|---|
| ACT | approved → executed | Ejecutor sandbox idempotente por caso, acción y versión |
| WAIT, MONITOR | awaiting_review | Revisión futura obligatoria |
| INVESTIGATE, REQUEST_INFORMATION, ESCALATE | awaiting_input | Nueva solicitud de análisis por API |
| NO_ACTION | decision_recorded | Reanálisis explícito ante nueva evidencia |

Los tres estados nuevos no significan resolución. No crean artefactos de intervención ni resultados ficticios y conservan el expediente para la deduplicación. Si el Vigía vuelve a detectar la misma causa de un caso en `decision_recorded`, no la descarta: registra `recurrence_after_no_action` y la encola como revisión pendiente, sujeta al mismo límite de tres por avance del reloj. Un `NO_ACTION` registrado deja de cubrir su causa: no suprime ni absorbe detecciones relacionadas.

Por avance efectivo del reloj se seleccionan como máximo tres revisiones vencidas, una por caso, por severidad, vencimiento e identificador. Usan el corte final y un lote persistido por corte. Las restantes permanecen pendientes; el worker procesa trabajos ya encolados y no genera cascadas de revisiones.

## Memoria y promoción

La memoria tiene un repositorio en memoria y otro que participa en la unidad de trabajo JSONB existente de PostgreSQL. No introduce otra copia de estado ni un segundo algoritmo de ranking. Se conserva cada revisión canónica y su procedencia.

La lógica compartida filtra ámbito, tiempo, entorno, vigencia, estado y autoridad. Prioriza caso/entidad, política compatible, resultados disponibles y recencia. Puede incorporar similitud existente como criterio adicional. Las contradicciones se recuperan mediante relaciones explícitas.

El presupuesto permite hasta 5 precedentes entre la proyección histórica y la memoria canónica, 5 conocimientos validados y 3 provisionales. El retrieval documental existente conserva su límite de 8 coincidencias opcionales y nunca elimina reglas obligatorias. El presupuesto de contenido recuperado es conservador: cuenta bytes UTF-8 de los textos de política y de las memorias como cota superior de tokens, hasta 12.000. Si las políticas obligatorias exceden ese límite, el análisis comunica `context_budget_exhausted`.

Solo existen dos reglas automáticas: `repurchase_7d` y `recovery_90pct_7d`. Evalúan tasas absolutas sobre casos ejecutados posteriormente a la hipótesis, con resultado observado a siete días. La población se fija por escenario, acción y versión de política. La acción se identifica por el conjunto ordenado de acciones del catálogo que la componen (por ejemplo `cash_only_orders+review_credit_limit`), no por el id del paquete: `plan_1` de un caso y `plan_1` de otro pueden ser intervenciones distintas. No representan efectos causales ni a todos los clientes.

Requisitos: 30 casos posteriores, 10 entidades, sin duplicados ni ventanas solapadas por entidad, y límite inferior de Wilson bilateral al 95% >= 0,70. Entre 0,65 y 0,70 se exige revisión; por debajo de 0,65 vuelve a provisional. Evidencia inválida o regla incompatible suspende. La validación caduca a 90 días y consultar sin resultados nuevos no renueva ese plazo.

`AGENT_DATA_ORIGIN` distingue operational, synthetic_kit, fixture y simulation. Cada ejecución del entorno tiene un identificador propio. Los datos no operativos solo producen `would_promote` en su espacio; nunca se mezclan con una población operativa. El texto libre permanece provisional hasta revisión humana.

Solo churn y cartera consumen resultados existentes. El paquete declara `outcome_tracking: "unavailable"` en los demás escenarios.

Consulta/revisión:

- `GET /knowledge`
- `GET /knowledge/{knowledge_id}`
- `POST /knowledge/{knowledge_id}/review`

```json
{
  "version": 1,
  "user": "gerencia.demo",
  "role": "management",
  "decision": "validate",
  "reason": "Se revisaron los resultados observables que respaldan esta afirmación.",
  "evidence_refs": ["Q-referencia-del-expediente"]
}
```

La revisión exige management, versión esperada, actor, motivo y evidencia conocida al corte. Se auditan revisiones aceptadas e intentos rechazados, también solicitudes malformadas. Los roles siguen siendo autodeclarados: esto es control de atribuciones de la demo, no autenticación empresarial.

## Persistencia y migración

Se usa la tabla existente `centinela_app.estado`; no requiere un servidor vectorial ni una nueva migración DDL. Las revisiones de contexto guardan referencias: las observaciones por `query_id` (ya registradas en `queries`), el conocimiento recuperado por `knowledge_id` y versión, y las políticas una vez por conjunto en `policy_sets`. Al abrir estado anterior, la migración v3 conserva historial y auditoría, proyecta alternativas históricas como ACT, invalida propuestas pendientes y desvincula los checkpoints antiguos. Los casos en análisis sin paquete también quedan disponibles para reanálisis. La migración queda persistida y no se repite en cada apertura.

Antes de actualizar un despliegue v2 deben terminarse las ejecuciones aprobadas y los trabajos en curso. La migración rechaza ese estado activo para no perder una ejecución. Los checkpoints anteriores se conservan en almacenamiento, pero el grafo nuevo no los reanuda.

## Verificación reproducible

Desde `backend/`:

```sh
uv sync --locked
uv run --no-sync pytest -q
uv run --no-sync pytest tests/test_decision_environment.py tests/test_decision_knowledge.py -q
TEST_APP_ADMIN_URL=postgresql://usuario@localhost:5432/postgres uv run --no-sync pytest tests/test_persistence_flow_db.py -q
```

El último comando crea y elimina bases aisladas con nombres aleatorios. Usa un servidor de pruebas con permiso de creación de bases. Los proveedores de las pruebas son simulados; no necesitan claves ni llamadas pagadas.

La cobertura incluye matriz de nueve escenarios × ocho tipos de opción × cinco roles, obligaciones, evidencia ausente frente a disparador desaparecido, bloqueo de política, señales obsoletas, contradicciones, ausencia/fallo/baja confianza de JEV, falta de progreso, cambios materiales, reloj, estados sin intervención, promociones, revisión humana, migración y recuperación de checkpoints en PostgreSQL.

Las pruebas del kit completo, algunas integraciones SQL/pgvector, el modelo local de embeddings y el arnés opcional conservan sus requisitos externos y se omiten cuando no están disponibles.
