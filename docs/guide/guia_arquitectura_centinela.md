# Guía de Arquitectura Técnica — Centinela / Hackathon

> Documento de referencia para diseñar, discutir y desarrollar la arquitectura de Centinela. Está pensado para servir tanto al equipo como contexto reutilizable en otros chats.

---

## 1. Idea central

Centinela no debería ser un sistema donde “todo es agentic”.

La arquitectura más sólida es **híbrida**:

- **SQL** mide y calcula KPIs.
- **Reglas de negocio** detectan incumplimientos claros.
- **Estadística y ML** detectan anomalías, tendencias y riesgos.
- **Los agentes** investigan, cruzan evidencia, consultan políticas y construyen propuestas.
- **Servicios deterministas** ejecutan acciones.
- **El humano gobierna** cualquier acción con efecto externo.

La frase guía es:

> **ML detecta y predice. SQL mide. Los agentes investigan y razonan. Los servicios ejecutan. El humano gobierna.**

Esto evita meter LLMs donde no agregan valor y hace que la parte “agentic” tenga una diferencia visible y defendible.

---

## 2. Qué problema resuelve realmente Centinela

Centinela no es solamente gestión de riesgo del cliente.

Es un sistema de **vigilancia de riesgos de negocio + soporte a decisiones + ejecución controlada**.

| Dominio | Pregunta de negocio | Ejemplo |
|---|---|---|
| Riesgo de crédito/cartera | ¿Voy a cobrar? ¿Cuándo? | Mora creciente |
| Riesgo comercial | ¿Estoy regalando margen? | Descuentos fuera de política |
| Riesgo de rentabilidad | ¿Estoy vendiendo pero ganando menos? | Erosión de margen |
| Riesgo de inventario | ¿Voy a poder cumplir demanda? | Quiebre de stock |
| Riesgo de cliente | ¿Estoy perdiendo la relación? | Cliente deja de comprar |
| Riesgo operativo/compliance | ¿Se están incumpliendo reglas internas? | Cupos, descuentos, precios |

Según el material del hackathon, el dataset incluye cinco escenarios anunciados:

1. Erosión de margen.
2. Mora creciente.
3. Quiebre de stock inminente.
4. Descuentos fuera de política.
5. Cliente que se va.

Y existe además un escenario oculto.

---

## 3. Automatización, ML y agentes no son lo mismo

### 3.1 Automatización determinista

Usarla cuando el procedimiento está completamente definido.

Ejemplos:

- calcular margen,
- calcular cobertura de inventario,
- comparar descuento contra un tope,
- validar si el saldo supera un cupo,
- crear un borrador de correo,
- registrar una acción.

Tecnologías típicas:

- SQL,
- Python,
- APIs,
- jobs,
- reglas.

### 3.2 Machine Learning / estadística

Usarlo cuando se necesita inferir un patrón a partir de datos.

Ejemplos:

- detectar comportamiento anómalo,
- predecir probabilidad de mora,
- detectar churn,
- predecir demanda,
- estimar riesgo de ruptura,
- detectar cambios multivariables.

Tecnologías posibles:

- z-score,
- medias móviles,
- EWMA,
- Isolation Forest,
- XGBoost / LightGBM,
- regresión,
- modelos de series temporales,
- modelos de clasificación.

### 3.3 Agentes

Usarlos cuando el camino para resolver un objetivo no está completamente predeterminado.

Ejemplo:

> “Hay una anomalía de margen. Averigua por qué ocurrió.”

El sistema podría tener que decidir si revisar costos, proveedor, precios, descuentos, mix, vendedor, región, inventario, promociones o políticas.

Ahí un agente sí agrega valor porque puede:

1. formular hipótesis,
2. elegir herramientas,
3. consultar datos,
4. descartar hipótesis,
5. profundizar,
6. sintetizar evidencia,
7. construir una explicación.

---

## 4. Reparto recomendado de responsabilidades

| Función | Tecnología dominante |
|---|---|
| KPIs | SQL |
| Reglas de políticas | SQL / rule engine |
| Umbrales | SQL / Python |
| Anomalías simples | Estadística |
| Anomalías multivariables | ML |
| Forecast | ML / series temporales |
| Probabilidad de mora/churn | ML supervisado |
| Investigación de causa | Agente + tools |
| Interpretación de políticas | RAG + agente |
| Construcción de alternativas | Agente |
| Cálculo del impacto | SQL/Python |
| Explicación al humano | LLM |
| Ejecución | API determinista |
| Aprobación | Workflow humano |
| Aprendizaje | Pipeline MLOps |

Regla importante:

> **El LLM nunca debería ser la fuente de una cifra de negocio.**

Toda cifra debería venir de SQL, Python o un servicio determinista.

---

## 5. Cómo reinterpretar los cuatro “agentes” del reto

El reto plantea Vigía, Analista, Estratega y Ejecutor. No es necesario que los cuatro sean LLMs.

### 5.1 Vigía — motor analítico, no necesariamente LLM

Responsabilidad:

- revisar KPIs,
- ejecutar reglas,
- ejecutar modelos,
- detectar anomalías,
- priorizar señales.

Salida recomendada:

```json
{
  "alert_type": "MARGIN_EROSION",
  "entity": "linea:Hogar",
  "severity": "high",
  "detector": "margin_trend_v3",
  "observed": 0.218,
  "baseline": 0.279,
  "confidence": 0.94
}
```

El Vigía no necesita “razonar” en lenguaje natural. Su trabajo principal es detectar.

### 5.2 Analista — aquí sí tiene sentido un agente

Responsabilidad:

- investigar causa raíz,
- seleccionar herramientas,
- cruzar datos,
- consultar políticas,
- producir evidencia.

Tools posibles:

```text
get_margin_history()
get_supplier_cost_history()
get_price_history()
get_discount_history()
get_orders_by_sku()
get_customer_portfolio()
get_inventory_status()
search_policy()
```

Flujo conceptual:

```text
Hipótesis 1: aumentó el descuento
→ consulta descuentos
→ no explica la caída

Hipótesis 2: subió el costo del proveedor
→ consulta costos
→ encuentra +8.3%

Hipótesis 3: el precio no se ajustó
→ consulta precios
→ confirma

Conclusión:
causa probable = aumento de costo no trasladado al precio
```

Aquí la agenticidad sí es visible porque el recorrido de investigación no es fijo.

### 5.3 Estratega — híbrido

El agente genera alternativas:

```text
A. subir precios
B. renegociar proveedor
C. cambiar mix
D. usar proveedor alternativo
```

Pero el impacto económico debe calcularlo un motor determinista.

Ejemplo:

```python
simulate_price_change(
    skus=["SKU001", "SKU002"],
    pct=0.03
)
```

Salida:

```json
{
  "expected_monthly_margin_delta": 42128493,
  "assumptions": [
    "demanda constante",
    "sin cambio de mix"
  ]
}
```

El LLM puede explicar, comparar supuestos, redactar y presentar trade-offs, pero no inventar el impacto.

### 5.4 Ejecutor — acción cerrada y controlada

La ejecución debe usar herramientas explícitas:

```text
draft_supplier_email()
create_collection_task()
create_purchase_review_task()
create_price_change_draft()
create_purchase_order_draft()
```

Recomendaciones:

- schemas estrictos,
- validación de parámetros,
- idempotencia,
- allow-list de acciones,
- modo borrador,
- auditoría,
- aprobación humana.

---

## 6. Dónde debe vivir la agenticidad

La mejor forma de defender la arquitectura es:

> **La agenticidad está principalmente en el workflow de resolución, no en la medición ni en la detección básica.**

Ejemplo:

```text
ML detecta:
"riesgo de stock P0017 = alto"
                 ↓
Agente recibe la alerta
                 ↓
Consulta inventario
                 ↓
Consulta demanda
                 ↓
Consulta órdenes abiertas
                 ↓
Descubre OC retrasada
                 ↓
Consulta proveedor
                 ↓
Lee política
                 ↓
Evalúa proveedor alternativo
                 ↓
Solicita simulación de impacto
                 ↓
Propone acción
                 ↓
Humano aprueba
                 ↓
Sistema crea borrador de OC
```

Eso sí es un flujo claramente agentic.

---

## 7. Arquitectura de datos para producción

Los agentes no deberían conectarse directamente a tablas crudas de un Data Lake o Warehouse.

```text
ERP / CRM / WMS / POS / e-commerce
             │
             ▼
      Ingesta / CDC / Batch
             │
             ▼
┌──────────────────────────────┐
│ Data Lake / Lakehouse        │
│ Bronze → Silver → Gold       │
└──────────────────────────────┘
             │
             ▼
┌──────────────────────────────┐
│ Data Warehouse / Data Marts  │
│ ventas / cartera / inventario│
└──────────────────────────────┘
             │
             ▼
┌──────────────────────────────┐
│ Semantic / Metrics Layer     │
│ margen                       │
│ cartera                      │
│ cobertura                    │
│ actividad                    │
│ descuentos                   │
└──────────────────────────────┘
             │
       ┌─────┴─────┐
       ▼           ▼
 Rules / ML      Agent tools
       │           │
       └─────┬─────┘
             ▼
          Alerts
             │
             ▼
       Agent workflow
             │
             ▼
      Human approval
             │
             ▼
       Action APIs
```

---

## 8. Data Lake, Warehouse, Semantic Layer y Feature Store

### 8.1 Data Lake / Lakehouse

Guarda datos históricos y granulares.

Ejemplos:

- pedidos completos,
- eventos,
- inventario diario,
- facturas,
- pagos,
- logs.

### 8.2 Data Warehouse

Guarda información estructurada, limpia y modelada para analítica.

Ejemplos de marts:

```text
sales_mart
finance_mart
inventory_mart
customer_mart
```

### 8.3 Semantic Layer

Define una única versión de las métricas de negocio.

Ejemplos:

```text
margen_bruto
saldo_abierto
saldo_vencido
dias_pago
cobertura_dias
descuento_exceso
dias_sin_comprar
```

Incorrecto:

```text
LLM
 ↓
SELECT *
FROM pedidos_detalle
JOIN pedidos
JOIN productos
JOIN ...
```

Preferible:

```text
LLM / tool
 ↓
get_customer_portfolio(customer_id)
 ↓
semantic layer
 ↓
warehouse
```

### 8.4 Feature Store

Contiene variables preparadas para ML.

Ejemplo para riesgo de mora:

```text
avg_payment_days_30d
avg_payment_days_90d
payment_delay_trend
open_balance
overdue_balance
credit_utilization
purchase_frequency
purchase_amount_90d
```

---

## 9. Flujo ML + agentic recomendado

```text
Warehouse / Semantic Layer
            │
            ▼
       Feature Pipeline
            │
            ▼
        ML Model
            │
            ▼
       Risk / Anomaly Score
            │
            ▼
        Alert Engine
            │
            ▼
        Agent Analyst
            │
            ▼
       Agent Strategist
            │
            ▼
      Human Approval
            │
            ▼
        Executor API
```

**ML responde:** “¿Qué tan riesgoso/anómalo es esto?”

**Agente responde:** “¿Por qué está ocurriendo y qué conviene investigar/proponer?”

---

## 10. Ejemplo: riesgo de cartera

Supongamos:

```text
cliente = C0143
promedio histórico de pago = 27 días
últimos 60 días = 44 días
incremento = 63%
```

La política de crédito del reto considera señal temprana que un cliente aumente su tiempo promedio de pago en más de 50% frente a su histórico.

El detector produce:

```json
{
  "type": "CREDIT_BEHAVIOR_DETERIORATION",
  "customer_id": "C0143",
  "severity": "high",
  "metric": "avg_payment_days",
  "baseline": 27,
  "observed": 44
}
```

Hasta aquí: **0 LLMs**.

El Analista puede investigar:

```text
¿Disminuyeron compras?
¿Aumentó saldo abierto?
¿Tiene facturas vencidas?
¿Supera cupo?
¿Concentra cartera vencida?
¿Cambió su frecuencia de compra?
```

Luego Estratega puede proponer:

```text
A. contacto preventivo
B. revisión manual del cupo
C. reducción temporal de exposición
D. seguimiento semanal
```

Los valores económicos deben ser calculados por SQL/Python.

---

## 11. Ejemplo: inventario

La política del reto define reglas como:

- clase A: cobertura mínima de 10 días,
- clase B: 7 días,
- clase C: 5 días,
- menos de 5 días con pedidos pendientes: caso crítico,
- orden de compra retrasada: contactar proveedor,
- aumento de costo > 5%: revisar precio.

Estas reglas deberían traducirse a código.

```python
if product_class == "A" and coverage_days < 10:
    emit_alert("LOW_COVERAGE")

if coverage_days < 5 and pending_orders > 0:
    severity = "critical"

if supplier_cost_change > 0.05:
    emit_alert("PRICE_REVIEW_REQUIRED")
```

No conviene delegar estas decisiones a un prompt libre.

---

## 12. Arquitectura en tres planos

```text
┌───────────────────────────────────────────┐
│ DATA PLANE                                │
│ Lake/Warehouse → Semantic Layer           │
│               → Feature Store             │
│               → Policy Vector Store       │
└───────────────────────────────────────────┘
                     │
                     ▼
┌───────────────────────────────────────────┐
│ INTELLIGENCE / DECISION PLANE             │
│                                           │
│ Rules ───────┐                            │
│ Statistics ──┼──→ Risk/Anomaly Engine     │
│ ML models ───┘              │             │
│                              ▼             │
│                         Alert Event        │
│                              │             │
│                         Analista Agent     │
│                              │             │
│                         Estratega Agent    │
└───────────────────────────────────────────┘
                     │
                     ▼
┌───────────────────────────────────────────┐
│ CONTROL / ACTION PLANE                    │
│ Human approval                            │
│ Tool permissions                          │
│ Executor                                  │
│ Audit                                     │
│ Observability                             │
│ Model registry                            │
└───────────────────────────────────────────┘
```

---

## 13. Principio de arquitectura importante

> **Los datos disparan a los agentes; los agentes no recorren continuamente todos los datos buscando algo que hacer.**

```text
Evento / batch / cambio de KPI
           ↓
Detector
           ↓
Alerta estructurada
           ↓
Workflow agentic
```

Esto mejora costo, latencia, control, reproducibilidad y trazabilidad.

---

## 14. Cómo manejar el “aprendizaje”

No se recomienda que el modelo se autoentrene continuamente en producción.

```text
Predicción
    ↓
Alerta
    ↓
Humano aprueba/rechaza
    ↓
Resultado real
    ↓
Feedback Store
    ↓
Dataset de entrenamiento
    ↓
Retraining periódico
    ↓
Backtesting
    ↓
Champion vs Challenger
    ↓
Model Registry
    ↓
Promoción de nueva versión
```

Interpretar “Centinela aprende” como:

```text
guardar feedback
→ convertir en label/señal
→ evaluar
→ reentrenar
→ validar
→ desplegar
```

No como:

```text
usuario rechaza
→ el modelo cambia pesos inmediatamente
```

---

## 15. MLOps recomendado

Cuando exista ML real, incorporar:

```text
Data versioning
Model versioning
Feature versioning
Experiment tracking
Model registry
Evaluation sets
Drift monitoring
Champion / challenger
Rollback
```

---

## 16. Model drift vs agent degradation

### Model drift

El comportamiento de los datos cambia y el modelo pierde rendimiento.

Solución:

- monitoreo estadístico,
- retraining,
- backtesting.

### Agent degradation

El agente deja de resolver correctamente el workflow por cambios de prompts, modelo, tools, documentos o schemas.

Solución:

- casos de evaluación,
- regression tests,
- tracing,
- replay de escenarios,
- evaluación continua.

---

## 17. Riesgos que Centinela detecta

```text
crédito
margen
inventario
cliente
proveedores
compliance
```

## 18. Riesgos creados por la propia IA

```text
hallucination
prompt injection
acciones incorrectas
acceso indebido
data leakage
falta de trazabilidad
agent degradation
model drift
```

Estos dos grupos deben tratarse por separado.

---

## 19. Controles mínimos de IA

### 19.1 Cifras inventadas

```text
LLM nunca produce la cifra directamente
```

Debe llamar SQL / Python / API y registrar el origen.

### 19.2 Prompt injection

Los documentos son datos, no instrucciones.

Un texto malicioso dentro de una política debe interpretarse como contenido, no como comando.

### 19.3 Acciones no deseadas

```text
allow-list de tools
+
schema validation
+
approval gate
+
sandbox/draft mode
```

### 19.4 Acceso indebido

Los agentes deberían usar usuario de base de datos **READ ONLY**, idealmente con acceso solamente a semantic views.

### 19.5 Trazabilidad

Cada alerta debería registrar:

```text
alert_id
detector_version
input_data
evidence
queries
agent_trace
proposal
human_decision
executor_action
result
timestamps
```

---

## 20. Arquitectura práctica para el MVP del hackathon

No es necesario construir un Lakehouse real.

El kit ya incluye PostgreSQL, datos, vistas y políticas.

```text
PostgreSQL raw tables
        ↓
SQL views
        ↓
Semantic Layer
        ↓
Detector Service
        ↓
Alert Store
        ↓
Agent Orchestrator
        ↓
Tools
        ↓
Approval
        ↓
Executor
```

---

## 21. Posible stack

### Data

```text
PostgreSQL
pgvector (opcional para RAG)
```

### Backend

```text
Python
FastAPI
Pydantic
```

### Detection

```text
SQL
Pandas / Polars
scikit-learn
```

### Agent orchestration

Opciones:

```text
LangGraph
OpenAI Agents SDK
Claude Agent SDK
otros
```

Lo importante no es la librería, sino:

```text
estado
tools
approval gate
tracing
reintentos
timeouts
```

### Frontend

```text
Next.js
React
```

Pantallas:

```text
Inbox de alertas
Detalle de alerta
Chat contextual
Bitácora
Configuración
```

---

## 22. Contrato entre detector y agente

```json
{
  "alert_id": "ALT-000238",
  "type": "LOW_INVENTORY",
  "entity_type": "sku_warehouse",
  "entity_id": "SKU038:BOG",
  "severity": "high",
  "detected_at": "2026-09-19",
  "detector": {
    "name": "inventory_coverage_rule",
    "version": "2.1"
  },
  "metrics": {
    "coverage_days": 3.8,
    "pending_orders": 14
  },
  "evidence_refs": [
    "metric://inventory/SKU038/BOG"
  ]
}
```

El agente recibe contexto estructurado, no un prompt enorme con todo el warehouse.

---

## 23. Contrato entre agente y tools

Ejemplo:

```python
get_inventory_status(
    sku_id: str,
    warehouse_id: str
)
```

Salida:

```json
{
  "stock": 124,
  "avg_daily_demand_30d": 32.6,
  "coverage_days": 3.8,
  "pending_orders": 14
}
```

No exponer algo demasiado general como:

```python
execute_any_sql(sql: str)
```

si puede evitarse. Es preferible exponer herramientas orientadas al dominio.

---

## 24. RAG para políticas

```text
policy PDF
    ↓
chunking
    ↓
embeddings
    ↓
vector store
    ↓
search_policy(query)
```

El agente puede preguntar:

```text
“¿Qué acción exige la política si la cobertura de un SKU A cae debajo de 10 días?”
```

La decisión final debe combinar:

```text
regla determinista
+
documento de política
+
datos
```

---

## 25. Diseño de alertas

Una alerta debería tener:

```text
entity
risk_type
severity
expected_impact
confidence
root_cause_status
owner
state
```

Estados posibles:

```text
NEW
UNDER_ANALYSIS
PROPOSAL_READY
APPROVED
REJECTED
EXECUTED
CLOSED
```

---

## 26. Priorización

Una alerta puede priorizarse por una fórmula explícita, por ejemplo:

```text
risk_score = economic_impact × probability × urgency
```

El score debe venir de una fórmula documentada, no del gusto del LLM.

---

## 27. Observabilidad

Registrar:

```text
agent step
tool called
tool latency
tool response
tokens
cost
errors
retries
final answer
```

También:

```text
detector version
model version
prompt version
policy version
```

---

## 28. Evaluación del sistema

No evaluar únicamente si “la respuesta suena bien”.

### Detection evaluation

```text
precision
recall
false positives
false negatives
time-to-detect
```

### Root cause evaluation

```text
correct cause
supporting evidence
unsupported claims
```

### Recommendation evaluation

```text
policy compliance
economic calculation correctness
action validity
```

### Agent evaluation

```text
correct tool selection
tool-call success
reasoning path stability
hallucination rate
```

---

## 29. Cómo vender la arquitectura en el pitch

Mensaje posible:

> Centinela no usa agentes para reemplazar cálculos deterministas. Usa una arquitectura híbrida donde SQL, reglas y ML detectan riesgos con precisión, mientras agentes investigan causas, consultan políticas y convierten señales aisladas en decisiones accionables.

```text
Traditional dashboard:
human → searches → analyzes → decides

Centinela:
system → detects → investigates → proposes → human decides
```

La diferencia de valor está en que el usuario no tiene que buscar el problema.

El problema llega:

```text
detectado
explicado
cuantificado
con evidencia
con acción propuesta
```

---

## 30. Escalabilidad hacia un entorno real

MVP:

```text
PostgreSQL
```

Producción:

```text
Snowflake
BigQuery
Databricks
Redshift
Microsoft Fabric
otro DW/Lakehouse
```

La interfaz estable debería ser:

```text
Semantic Layer
+
Feature APIs
+
Domain Tools
```

Así, migrar de Postgres a otro motor no obliga a reescribir el agente.

---

## 31. Principios de diseño

1. **No usar LLM donde una regla funciona mejor.**
2. **No dejar que el LLM calcule cifras de negocio.**
3. **No conectar el LLM directamente a tablas crudas si puede evitarse.**
4. **Los agentes deben consumir tools bien definidos.**
5. **La detección debe producir eventos estructurados.**
6. **Toda acción externa debe pasar por aprobación humana en el MVP.**
7. **El aprendizaje debe ser controlado mediante MLOps.**
8. **Toda recomendación debe tener evidencia trazable.**
9. **La agenticidad debe aportar exploración adaptativa, no decoración.**
10. **Separar data plane, intelligence plane y control plane.**

---

## 32. Qué NO hacer

Evitar una arquitectura como:

```text
LLM 1
 ↓
LLM 2
 ↓
LLM 3
 ↓
LLM 4
 ↓
database
```

solo para poder decir “multi-agent”.

También evitar:

```text
LLM decide anomalía
LLM calcula impacto
LLM determina política
LLM ejecuta acción
```

Eso aumenta variabilidad, costo, latencia, riesgo y dificultad de evaluación sin una ventaja clara.

---

## 33. Arquitectura objetivo resumida

```text
                    ┌───────────────────┐
                    │ Operational Data  │
                    │ ERP/CRM/WMS/etc.  │
                    └─────────┬─────────┘
                              │
                              ▼
                    ┌───────────────────┐
                    │ Lake / Warehouse  │
                    └─────────┬─────────┘
                              │
                              ▼
                    ┌───────────────────┐
                    │ Semantic Layer    │
                    └──────┬───────┬────┘
                           │       │
                 ┌─────────┘       └──────────┐
                 ▼                            ▼
          ┌───────────────┐           ┌───────────────┐
          │ Rules / Stats │           │ Feature Store │
          └───────┬───────┘           └───────┬───────┘
                  │                           │
                  │                    ┌──────▼───────┐
                  │                    │ ML Models    │
                  │                    └──────┬───────┘
                  └────────────┬──────────────┘
                               ▼
                        ┌─────────────┐
                        │ Alert Engine│
                        └──────┬──────┘
                               ▼
                        ┌─────────────┐
                        │ Analyst     │
                        │ Agent       │
                        └──────┬──────┘
                               ▼
                        ┌─────────────┐
                        │ Strategist  │
                        │ Agent       │
                        └──────┬──────┘
                               ▼
                        ┌─────────────┐
                        │ Human Gate  │
                        └──────┬──────┘
                               ▼
                        ┌─────────────┐
                        │ Executor    │
                        │ Services    │
                        └──────┬──────┘
                               ▼
                        ┌─────────────┐
                        │ Audit Log   │
                        └─────────────┘
```

---

## 34. Contexto específico del kit del hackathon

El material del reto incluye:

- 12 meses de datos.
- PostgreSQL preparado para uso.
- tablas de clientes, vendedores, productos, proveedores, pedidos, facturas, pagos e inventario.
- políticas de crédito, descuentos e inventario.
- vistas semánticas para ventas, margen semanal, cartera, días de pago, cobertura, descuentos fuera de política y actividad del cliente.

La arquitectura del MVP puede apoyarse directamente en esas vistas.

---

## 35. Fuentes del reto usadas para esta guía

### Hackathon By Paseo

Secciones especialmente relevantes:

- pág. 6: definición de Vigía, Analista, Estratega y Ejecutor.
- pág. 10: tablas y dataset.
- pág. 13: arquitectura de referencia.
- pág. 14: stack recomendado y regla “SQL/Python calcula; el modelo razona”.
- pág. 15: backend, aprobación, acciones seguras y robustez.
- pág. 16: API y vistas semánticas.
- pág. 19: IA responsable.

### README del kit

Especialmente:

- estructura de datos,
- vistas semánticas,
- reloj simulado,
- escenarios sembrados,
- usuario de solo lectura.

### Política de crédito y cartera

Usada para cupo, mora, escalamiento y deterioro del tiempo promedio de pago.

### Política de inventario y precios

Usada para cobertura mínima, casos críticos, órdenes retrasadas y revisión de precios por cambio de costo.

### Política de descuentos

Usada para topes por segmento, aprobación especial, venta bajo costo y control de incumplimientos.

---

## 36. Preguntas pendientes para el diseño detallado

```text
¿Cuáles detectores serán reglas y cuáles ML?
¿Qué alertas necesitan predicción y cuáles solo threshold?
¿Qué features necesita cada modelo?
¿Qué tools exactas tendrá el Analista?
¿Qué simuladores tendrá el Estratega?
¿Qué acciones reales podrá solicitar el Ejecutor?
¿Cómo se calcula severidad?
¿Cómo se calcula impacto económico?
¿Cómo se evita duplicar alertas?
¿Qué nivel de confianza se muestra al usuario?
¿Qué feedback se almacena para futuros modelos?
```

---

## 37. Nota sobre JEV / SystemOne

La referencia “JEV (SystemOne model)” no está definida en los materiales del reto.

No conviene asumir una arquitectura concreta hasta tener paper, repo, documentación, enlace o nombre completo.

Cuando exista esa referencia, puede compararse contra esta arquitectura en términos de:

```text
detección
orquestación
memoria
routing
tool use
autonomía
evaluación
coste
latencia
control
```

---

## 38. Resumen ejecutivo

La arquitectura recomendada es:

```text
Data
→ Semantic Layer
→ Rules/ML
→ Alert
→ Agent Investigation
→ Agent Strategy
→ Human Approval
→ Deterministic Execution
→ Audit
→ Feedback/MLOps
```

No:

```text
Data
→ LLM
→ LLM
→ LLM
→ Action
```

La precisión debería venir de:

```text
SQL
reglas
estadística
ML
```

La flexibilidad debería venir de:

```text
agentes
```

Y el control debería venir de:

```text
human-in-the-loop
schemas
permissions
audit
```

Eso permite que la parte agentic sea técnicamente justificable, medible y escalable.
