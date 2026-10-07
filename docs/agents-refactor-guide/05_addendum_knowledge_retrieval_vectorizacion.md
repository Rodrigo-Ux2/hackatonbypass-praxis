# Addendum · Knowledge Retrieval, embeddings y memoria vectorial en Centinela

## Propósito

Este addendum extiende la arquitectura de Centinela con una pieza que hasta ahora estaba implícita:

> **cómo recuperar el conocimiento correcto para construir un `DecisionContext` útil, trazable y acotado.**

La arquitectura base ya separa correctamente:

- observaciones;
- señales analíticas;
- políticas;
- simulaciones;
- memoria;
- conocimiento provisional;
- decisiones humanas;
- outcomes.

También establece que el entorno agéntico no debe consumir directamente toda la información disponible, sino un `DecisionContext` normalizado.

La extensión propuesta introduce explícitamente una nueva capa:

```text
Knowledge Retrieval Layer
```

Su función es localizar, filtrar, ordenar y entregar al `Decision Context Builder` únicamente el conocimiento relevante para el caso actual.

La vectorización y los embeddings tienen un papel importante dentro de esta capa, pero **no sustituyen las fuentes de verdad ni las reglas estructuradas**.

---

# 1. Principio central

La regla de diseño es:

```text
embedding != conocimiento
```

Un embedding es una representación útil para recuperar información semánticamente relacionada.

La fuente de verdad permanece en sistemas autoritativos o estructurados:

```text
Política
    ↓
documento versionado / base de datos / código
    ↓
representación vectorial para retrieval
```

Por tanto:

```text
Vector Index
    ↓ encuentra
knowledge_id / policy_id / precedent_id
    ↓
Canonical Knowledge Store
    ↓
contenido autoritativo
```

No:

```text
Vector Index
    ↓
"esto es la verdad"
```

Los embeddings deben funcionar como **índice de acceso**, no como autoridad.

---

# 2. Por qué esta capa es necesaria

La arquitectura actual plantea que el `DecisionContext` contiene referencias a:

```text
observations
analytical_signals
policies
constraints
scenario_results
precedents
provisional_knowledge
unresolved_questions
```

Pero antes de construir ese contexto existe una pregunta adicional:

```text
¿qué elementos de todo el conocimiento disponible son realmente relevantes
para este caso?
```

Si el sistema simplemente introduce todos los documentos, políticas y precedentes:

- aumenta el costo;
- aumenta la latencia;
- degrada el razonamiento;
- introduce evidencia irrelevante;
- facilita contradicciones artificiales;
- dificulta la trazabilidad;
- hace más probable que el modelo use conocimiento obsoleto.

Por eso el flujo debe convertirse en:

```text
Knowledge Sources
        ↓
Indexación
        ↓
Retrieval
        ↓
Ranking
        ↓
Knowledge Selection
        ↓
DecisionContext
```

---

# 3. Arquitectura sugerida

```mermaid
flowchart TB

    POL["Políticas / documentos"]
    PREC["Precedentes"]
    OUT["Outcomes"]
    INF["Inferencias provisionales"]
    HEUR["Heurísticas validadas"]
    MET["Metadata / relaciones / features"]

    POL --> KS["Knowledge Store"]
    PREC --> KS
    OUT --> KS
    INF --> KS
    HEUR --> KS

    KS --> SI["Structured Index<br/>SQL / metadata / filtros"]
    KS --> VI["Vector Index<br/>embeddings"]
    MET --> SI

    QUERY["Caso actual / retrieval query"] --> FILTER["Hard Filters"]
    FILTER --> SI
    FILTER --> VI

    SI --> CAND["Candidate Set"]
    VI --> CAND

    CAND --> RERANK["Hybrid Reranker"]
    RERANK --> TOPK["Selected Knowledge"]

    TOPK --> KAPI["Knowledge Retrieval API"]
    KAPI --> CTX["Decision Context Builder"]
    CTX --> AGENT["Agent Environment"]
```

---

# 4. La recuperación debe ser híbrida

No conviene implementar un RAG basado únicamente en similitud coseno.

Un caso empresarial contiene restricciones duras que no deben quedar a criterio del embedding.

Ejemplo:

```text
Caso actual:
- escenario: cartera
- cliente: C0496
- as_of: 2026-09-20
- objetivo: proteger caja
```

Antes de calcular similitud semántica pueden aplicarse filtros como:

```text
scenario = credit
valid_from <= as_of
valid_to >= as_of
status != deprecated
knowledge_scope compatible
```

Después puede utilizarse búsqueda semántica.

El pipeline recomendado es:

```text
Query
  ↓
Hard metadata filters
  ↓
Vector retrieval
  ↓
Structured similarity
  ↓
Reranking
  ↓
Top relevant evidence
```

---

# 5. Tipos de similitud

La relevancia no debe reducirse a similitud textual.

Puede combinar varias dimensiones:

```text
semantic similarity
scenario similarity
entity similarity
behavioral similarity
policy context
decision type
outcome availability
recency
data cutoff compatibility
knowledge authority
```

Ejemplo conceptual:

```text
retrieval_score =
    semantic_similarity
  + behavioral_similarity
  + policy_match
  + outcome_quality
  + recency
  + scope_match
```

Los pesos no deben considerarse óptimos inicialmente.

Deben ser:

```text
configurables
versionados
evaluables
```

---

# 6. Qué conviene vectorizar

## 6.1 Políticas en lenguaje natural

Sí.

Ejemplos:

```text
Política de descuentos
Política de crédito
Política de inventario
Excepciones comerciales
Procedimientos
Definiciones operativas
```

Cada chunk debería conservar:

```text
policy_id
policy_version
section_id
valid_from
valid_to
scope
authority
source_ref
embedding
```

El embedding permite localizar la sección relevante.

La aplicación de una regla determinista sigue ocurriendo en código.

---

## 6.2 Precedentes

Sí.

Especialmente:

```text
decision summary
context summary
rationale
trade-offs
human decision
observed outcome
```

Pero deben mantenerse también los campos estructurados:

```text
scenario_type
entity_type
decision_type
as_of
outcome_status
policy_version
features
```

Esto permite combinar similitud semántica con similitud estructural.

---

## 6.3 Inferencias provisionales

Sí.

Ejemplo:

```text
"Clientes con caída sostenida de frecuencia y aumento de mora
parecen presentar mayor riesgo de abandono."
```

El objeto debe conservar:

```text
status: provisional
evidence_refs
scope
created_at
model_version
support_count
contradiction_count
expiry
embedding
```

El embedding hace que la hipótesis pueda recuperarse en casos futuros.

Pero debe llegar al agente explícitamente marcada como:

```text
PROVISIONAL
```

Nunca como hecho.

---

## 6.4 Heurísticas validadas

Sí.

Una heurística validada puede recuperarse semánticamente igual que una inferencia provisional, pero su autoridad es diferente.

El retrieval debe preservar siempre:

```text
knowledge_type
knowledge_status
authority_level
```

---

## 6.5 Outcomes y decisiones históricas

Parcialmente.

El texto explicativo puede vectorizarse.

Las variables cuantitativas deberían mantenerse estructuradas.

Ejemplo:

```text
cash_delta
margin_delta
days_past_due
stockout_days
recovery_amount
```

No conviene depender del embedding para comparar esas variables.

---

# 7. Qué NO conviene convertir ingenuamente en embeddings

No todo dato necesita una representación vectorial.

Ejemplo:

```text
days_past_due = 47
credit_limit = 250000
cash_exposure = 81000
```

Convertir simplemente:

```text
"Cliente con 47 días de mora, límite 250000..."
```

y usar solo similitud semántica pierde información cuantitativa.

Para esos campos son mejores:

```text
feature vectors
distancias numéricas
normalización
rangos
clustering
SQL
reglas
```

La arquitectura debe poder combinar ambos mundos.

---

# 8. Retrieval semántico + similitud estructurada

Una recuperación más completa puede funcionar así:

```text
                 Current Case
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
 Semantic Query   Feature Vector   Metadata
        │             │             │
        ▼             ▼             ▼
 Vector Search   Numeric/Cluster   SQL Filters
        │             │             │
        └─────────────┼─────────────┘
                      ▼
                 Candidate Set
                      ▼
                    Rank
                      ▼
              Relevant Knowledge
```

Esto permite encontrar casos que sean:

- semánticamente parecidos;
- estructuralmente parecidos;
- compatibles con el mismo escenario;
- comparables en el mismo horizonte;
- relevantes para la política vigente.

---

# 9. Knowledge Retrieval API

Conviene abstraer el retrieval detrás de un contrato.

Ejemplo conceptual:

```json
{
  "query": {
    "scenario": "credit",
    "entity": {
      "type": "customer",
      "id": "C0496"
    },
    "as_of": "2026-09-20",
    "intent": "build_decision_context"
  },
  "filters": {
    "statuses": [
      "authoritative",
      "validated",
      "provisional"
    ],
    "exclude_deprecated": true
  },
  "limits": {
    "max_policies": 5,
    "max_precedents": 5,
    "max_provisional_items": 3
  }
}
```

Salida:

```json
{
  "policies": [],
  "precedents": [],
  "validated_knowledge": [],
  "provisional_knowledge": [],
  "retrieval_metadata": {
    "retriever_version": "2.1",
    "embedding_model": "...",
    "reranker_version": "...",
    "query_time_ms": 42
  }
}
```

---

# 10. El retrieval debe preservar provenance

Cada elemento recuperado debe conservar:

```text
knowledge_id
source_id
source_version
retrieval_score
retrieval_method
retriever_version
embedding_version
as_of
authority_level
```

Así es posible reconstruir:

```text
por qué el agente vio esa información
```

y no solamente:

```text
qué respondió el agente
```

Esto es importante para auditoría y evaluación.

---

# 11. Policies: vectorización sin perder autoridad

Las políticas tienen dos representaciones diferentes.

## Representación documental

Sirve para:

```text
interpretación
búsqueda
explicación
contexto
```

Puede estar vectorizada.

## Representación ejecutable

Sirve para:

```text
límites
permisos
validaciones
restricciones
```

Debe permanecer estructurada y determinista.

Ejemplo:

```text
Policy Document
      │
      ├── Text chunks ──> embeddings ──> semantic retrieval
      │
      └── Rules ────────> Policy Engine ──> deterministic verification
```

El agente puede utilizar la primera para entender.

El sistema utiliza la segunda para autorizar o bloquear.

---

# 12. Vectorización y agentes

Los embeddings no pertenecen conceptualmente a un agente concreto.

Deben ser infraestructura compartida.

```text
Analyst ───────┐
Strategist ────┤
Reconciler ────┼──> Knowledge Retrieval API
ContextBuilder ┤
Simulator? ────┘
```

Esto evita que cada agente implemente su propio RAG.

También permite:

```text
una sola política de retrieval
una sola estrategia de versionado
una sola política de filtros
una sola capa de observabilidad
```

---

# 13. Vectorización y self-refinement

La vectorización es especialmente útil para la memoria auto-refinable.

Flujo:

```text
Agent
  ↓
InferenceCandidate
  ↓
Knowledge Store
status = provisional
  ↓
embedding + index
  ↓
future retrieval
```

En un caso posterior:

```text
Current Case
   ↓
retrieve similar provisional inference
   ↓
agent reads it explicitly as hypothesis
```

Después aparecen outcomes:

```text
Outcome
   ↓
KnowledgeEvaluator
   ↓
support / contradiction
```

La inferencia puede entonces:

```text
remain provisional
promote
deprecate
expire
```

---

# 14. Regla fundamental contra el autoengaño

La disponibilidad de embeddings no cambia la regla epistemológica:

```text
LLM generates inference
        ↓
vectorized
        ↓
retrieved later
        ↓
LLM agrees with previous inference
```

no constituye validación.

Nunca permitir:

```text
repeated semantic retrieval
        ↓
increased authority
```

La autoridad solo puede aumentar mediante:

```text
real outcome
human validation
explicit statistical criterion
```

---

# 15. Knowledge lifecycle

```mermaid
flowchart LR

    GEN["InferenceCandidate"] --> PROV["Provisional"]
    PROV --> IDX["Vector + Structured Index"]
    IDX --> RET["Retrieval"]

    OUT["Real Outcomes"] --> EVAL["Knowledge Evaluator"]
    HUMAN["Human Validation"] --> EVAL
    STAT["Statistical Criterion"] --> EVAL
    PROV --> EVAL

    EVAL -->|supported| VAL["Validated"]
    EVAL -->|insufficient| PROV
    EVAL -->|contradicted| DEP["Deprecated"]

    VAL --> IDX
    DEP --> IDX
```

El índice puede contener conocimiento en varios estados.

El retrieval decide cuáles estados son elegibles según la tarea.

---

# 16. Recuperación según tipo de conocimiento

No todos los consumidores necesitan los mismos objetos.

Ejemplo:

```text
Analyst
  → policies
  → observations
  → provisional hypotheses
  → relevant precedents

Strategist
  → validated precedents
  → outcomes
  → policy constraints
  → simulations

Verifier
  → authoritative policies
  → structured rules

KnowledgeEvaluator
  → provisional inference
  → outcomes
  → contradictory evidence
```

Por tanto, el retrieval debería aceptar:

```text
consumer_role
retrieval_intent
```

y no solo un texto libre.

---

# 17. Context budget

La recuperación también debe respetar presupuesto.

Ejemplo:

```yaml
retrieval_budget:
  max_policy_chunks: 8
  max_precedents: 5
  max_validated_knowledge: 5
  max_provisional_knowledge: 3
  max_total_tokens: 12000
```

Esto previene:

```text
retrieve everything
    ↓
huge prompt
    ↓
weak attention
    ↓
poor decision
```

El objetivo no es maximizar recall.

Es maximizar:

```text
decision-relevant evidence
```

---

# 18. Retrieval de precedentes

No recuperar únicamente:

```text
top 5 cosine similarity
```

Una estrategia más sólida:

```text
1. mismo scenario_type
2. misma policy context
3. outcome disponible preferido
4. similitud comportamental
5. similitud semántica
6. recencia
7. diversidad
```

También conviene evitar cinco precedentes casi idénticos.

Puede aplicarse diversificación para recuperar:

```text
caso exitoso
caso fallido
caso ambiguo
caso con NO_ACTION
caso contradictorio
```

cuando existan.

---

# 19. Retrieval para contradicciones

La misma infraestructura puede utilizarse para buscar evidencia contraria.

No preguntar únicamente:

```text
"¿qué conocimiento apoya esta hipótesis?"
```

También:

```text
"¿qué conocimiento la contradice?"
```

Esto permite construir un patrón:

```text
InferenceCandidate
      ↓
support retrieval
      +
contradiction retrieval
      ↓
KnowledgeEvaluator
```

y reduce feedback autoconfirmatorio.

---

# 20. Embedding lifecycle

Los embeddings también deben versionarse.

Ejemplo:

```text
embedding_model
embedding_model_version
chunking_version
normalization_version
index_version
created_at
```

Si cambia el modelo de embeddings:

```text
KnowledgeItem
    ↓
re-embedding
    ↓
new index version
```

El objeto original no cambia de autoridad por ser re-embebido.

---

# 21. Chunking de políticas

No cortar documentos únicamente por número fijo de tokens.

Preferir unidades semánticas:

```text
sección
subsección
regla
excepción
definición
procedimiento
```

Ejemplo:

```text
POL-CREDIT-001
 ├── scope
 ├── general rule
 ├── overdue thresholds
 ├── exceptions
 └── escalation
```

Cada chunk debe mantener referencia al padre.

Así, si se recupera una excepción, el sistema puede recuperar también:

```text
regla base
scope
version
```

---

# 22. Relaciones entre knowledge items

En algunos casos, un vector store no es suficiente.

Conviene conservar relaciones explícitas:

```text
policy_supersedes_policy
precedent_used_policy
decision_produced_outcome
inference_supported_by_outcome
inference_contradicted_by_outcome
scenario_used_signal
```

Conceptualmente:

```text
Vector search
    +
Relational / graph links
    +
Structured filters
```

puede ofrecer mejor retrieval que embeddings aislados.

No es obligatorio implementar un graph database.

Estas relaciones también pueden mantenerse inicialmente en PostgreSQL.

---

# 23. Integración con `DecisionContext`

El `DecisionContext Builder` no debería ejecutar directamente búsquedas arbitrarias.

Debería recibir resultados normalizados:

```text
RetrievedKnowledge
```

Ejemplo:

```json
{
  "knowledge_id": "K-0192",
  "kind": "inference",
  "status": "provisional",
  "authority": "hypothesis_only",
  "claim": "...",
  "evidence_refs": ["SIG-55"],
  "retrieval": {
    "score": 0.82,
    "method": "hybrid",
    "rank": 2
  }
}
```

Después:

```text
Knowledge Retrieval
        ↓
RetrievedKnowledge[]
        ↓
DecisionContext Builder
        ↓
DecisionContext
```

---

# 24. Nuevo módulo sugerido

Dentro de la arquitectura modular puede añadirse:

## M05B · Knowledge Retrieval Service

Responsabilidades:

```text
indexar conocimiento
generar embeddings
mantener metadata
aplicar filtros
buscar candidatos
combinar scores
rerankear
preservar provenance
respetar context budget
```

No debe:

```text
validar conocimiento
promover hipótesis
autorizar decisiones
ejecutar reglas
inventar evidencia
```

Su función es:

> **encontrar conocimiento relevante, no decidir si es verdadero.**

---

# 25. Contrato sugerido: `RetrievedKnowledge`

```json
{
  "knowledge_id": "K-0192",
  "kind": "validated_heuristic",
  "status": "validated",

  "scope": {
    "scenario": "credit"
  },

  "content": {
    "summary": "..."
  },

  "authority": {
    "level": "validated",
    "supports": [
      "investigation",
      "strategy"
    ]
  },

  "retrieval": {
    "query_id": "RQ-881",
    "semantic_score": 0.81,
    "structural_score": 0.74,
    "final_score": 0.79,
    "rank": 1,
    "retriever_version": "2.0"
  },

  "provenance": {
    "source_refs": [
      "OUT-92",
      "OUT-103"
    ],
    "knowledge_version": 4
  }
}
```

---

# 26. Evaluación del retrieval

El retrieval también necesita métricas propias.

## Calidad

```text
precision@k
recall@k
MRR
nDCG
policy retrieval accuracy
relevant precedent hit rate
contradictory evidence retrieval rate
```

## Operación

```text
retrieval latency
vector search latency
reranker latency
tokens retrieved
candidate set size
```

## Impacto en decisiones

```text
unsupported claim rate
human edit rate
decision reversal rate
policy miss rate
```

La calidad del retrieval debe medirse por cuánto mejora la decisión, no solo por similarity score.

---

# 27. Fixtures recomendados

Agregar pruebas como:

```text
A. política correcta aparece en top-k
B. política expirada no aparece
C. policy version futura no aparece por leakage temporal
D. precedente semánticamente parecido pero de otro escenario es filtrado
E. caso con outcome tiene prioridad sobre caso sin outcome
F. inferencia provisional llega marcada como provisional
G. knowledge deprecated no entra al contexto
H. evidencia contradictoria puede ser recuperada
I. cambio de embedding model no cambia autoridad
J. retrieval respeta max context budget
K. mismo caso con distinto as_of recupera versiones distintas
L. feature similarity puede rescatar un precedente con baja similitud textual
```

---

# 28. Orden de implementación recomendado

## Etapa 1

Mantener Knowledge Store estructurado.

```text
PostgreSQL
```

con:

```text
knowledge_id
kind
status
scope
timestamps
source_refs
version
```

## Etapa 2

Añadir embeddings únicamente para:

```text
policies
precedents
knowledge claims
```

## Etapa 3

Agregar filtros por metadata.

## Etapa 4

Agregar retrieval híbrido.

## Etapa 5

Agregar reranking.

## Etapa 6

Agregar retrieval de contradicciones.

## Etapa 7

Evaluar offline con fixtures.

## Etapa 8

Usar outcomes reales para optimizar ranking y retrieval.

---

# 29. Arquitectura completa actualizada

```mermaid
flowchart TB

    DATA["Datos / snapshots"] --> SEM["Capa semántica"]
    SEM --> OBS["Observations"]

    RULES["Rules"] --> SIGNAL["Signal Registry"]
    STATS["Statistics"] --> SIGNAL
    ML["ML / Forecasts"] --> SIGNAL
    SEM --> SIGNAL

    SIGNAL --> AS["AnalyticalSignal"]

    POL["Policies"]
    PREC["Precedents"]
    KNOW["Knowledge"]
    OUT["Outcomes"]

    POL --> KSTORE["Knowledge Store"]
    PREC --> KSTORE
    KNOW --> KSTORE
    OUT --> KSTORE

    KSTORE --> STRUCT["Structured Index"]
    KSTORE --> VECTOR["Vector Index"]

    STRUCT --> RET["Hybrid Retrieval"]
    VECTOR --> RET

    OBS --> CTXB["Decision Context Builder"]
    AS --> CTXB
    RET --> CTXB

    CTXB --> CTX["DecisionContext"]

    CTX --> AG["Agent Environment"]
    CTX --> SIM["Simulation Engine"]

    AG --> DEC["DecisionOption"]
    SIM --> SR["ScenarioResult"]
    SR --> CTXB

    DEC --> VERIFY["Verifier / Policy Engine"]
    VERIFY --> HUMAN["Human Gate"]
    HUMAN --> EXEC["Execution"]

    EXEC --> OUTMON["Outcome Monitor"]
    OUTMON --> OUT

    AG -.-> INF["InferenceCandidate"]
    INF --> KSTORE

    OUT --> KEVAL["Knowledge Evaluator"]
    INF --> KEVAL

    KEVAL -->|support| KNOW
    KEVAL -->|contradiction| DEP["Deprecated Knowledge"]
```

---

# 30. Modelo mental final

La arquitectura no debe entender los embeddings como:

```text
"la memoria del agente"
```

sino como:

```text
una de las estrategias de acceso a la memoria y al conocimiento
```

El modelo completo es:

```text
Canonical Knowledge
        ↓
multiple indexes
        ↓
hybrid retrieval
        ↓
relevant context
        ↓
agent reasoning
```

Mientras que la autoridad sigue separada:

```text
Embeddings:
    localizar

LLM:
    interpretar

JEV:
    juzgar preguntas acotadas

SQL / Python / ML:
    calcular

Policy Engine:
    validar y restringir

Human:
    decidir acciones de alto impacto

Outcomes:
    aportar evidencia posterior

Knowledge Evaluator:
    cambiar el estado del conocimiento
```

---

# 31. Regla final de diseño

La capa de retrieval debe responder:

> **¿Qué conocimiento existente es más relevante para reducir la incertidumbre de esta decisión, respetando vigencia, autoridad, alcance, provenance y presupuesto de contexto?**

No debe responder:

> **¿Qué es verdad?**

Esa separación permite utilizar embeddings intensivamente sin convertir la similitud semántica en autoridad epistemológica.

En Centinela, la vectorización puede convertirse en infraestructura común para:

```text
policies
precedents
validated knowledge
provisional knowledge
contradiction search
agent context
self-refinement
```

siempre que permanezca integrada con:

```text
metadata filters
structured data
versioning
provenance
knowledge status
outcomes
deterministic policy
```

Ese diseño preserva el principio central de la arquitectura:

> **el sistema puede mejorar su capacidad de encontrar y reutilizar conocimiento sin confundir recuperación, razonamiento y autoridad.**
