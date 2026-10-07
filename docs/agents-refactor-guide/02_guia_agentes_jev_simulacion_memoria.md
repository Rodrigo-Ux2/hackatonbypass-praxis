# Guía de implementación: agentes, JEV, simulación y memoria auto-refinable

## Objetivo

Esta guía se centra exclusivamente en la evolución del **entorno agéntico** de Centinela: cómo distribuir responsabilidades entre LLMs, JEV, código determinista, simulación y memoria; cómo diseñar loops justificables; y cómo construir una knowledge base que pueda empezar sin precedentes reales y refinarse con el uso sin confundirse con “verdad generada por el propio modelo”.

La tesis central es:

> **Un sistema agéntico maduro no es el que tiene más agentes; es el que controla mejor qué sabe, qué no sabe, qué necesita investigar, cuándo conviene simular, cuándo debe detenerse y quién tiene autoridad para actuar.**

---

# 1. Roles cognitivos: separar antes de multiplicar agentes

En lugar de empezar por nombres de agentes, empezar por funciones cognitivas.

## Interpretación abierta

Apropiado para un LLM generativo:

- entender el caso;
- sintetizar evidencia heterogénea;
- generar hipótesis;
- explicar relaciones;
- proponer alternativas;
- redactar el expediente para una persona.

## Juicios acotados

Apropiado para JEV:

- routing;
- triage;
- priorización;
- necesidad de más evidencia;
- selección del siguiente paso;
- riesgo semántico;
- completitud;
- selección entre alternativas ya definidas.

## Autoridad

Apropiado para código:

- políticas deterministas;
- permisos;
- límites financieros;
- validación;
- idempotencia;
- ejecución;
- seguridad;
- versionado.

## Cálculo

Apropiado para SQL / Python / ML:

- métricas;
- forecasts;
- scores;
- optimización;
- estadística;
- simulaciones.

---

# 2. El ambiente agéntico debe consumir un `DecisionContext`

Evitar pasar al modelo “todo lo que existe”.

Crear un estado estable con secciones explícitas:

```yaml
decision_context:
  metadata:
    case_id:
    scenario_type:
    as_of:
    context_version:

  objectives:
    primary:
    secondary: []

  observations: []
  analytical_signals: []
  policies: []
  constraints: []
  scenario_results: []

  memory:
    validated_precedents: []
    provisional_inferences: []

  unresolved_questions: []
  contradictions: []

  budgets:
    remaining_tool_calls:
    remaining_simulations:
    remaining_jev_calls:
    remaining_llm_calls:
```

La claridad del state es más importante que el tamaño del prompt.

---

# 3. Grafo conceptual sugerido

No usar una secuencia fija para todos los casos.

Usar un grafo con ruta corta y loops opcionales:

```text
build_context
     ↓
understand_case
     ↓
assess_information_state
     ├── evidence gap ──> investigate ───────┐
     ├── what-if needed -> simulate ─────────┤
     ├── contradiction -> reconcile ─────────┤
     ├── high ambiguity -> escalate ─────────┤
     └── sufficient -> strategize            │
                           ↓                  │
                     compare_options         │
                           ↓                  │
                     decision_package <──────┘
                           ↓
                       human gate
```

No todos los casos deben recorrer todos los nodos.

---

# 4. JEV: dónde usarlo

La idea útil de System One es convertir juicios repetidos y acotados en preguntas tipadas, no sustituir toda la inteligencia del grafo.

## Ejemplos de `Choice`

```text
next_step:
- investigate
- simulate
- strategize
- escalate
- stop
```

```text
evidence_gap_type:
- missing_observation
- stale_data
- model_uncertainty
- policy_ambiguity
- contradiction
- none
```

```text
scenario_priority:
- scenario_a
- scenario_b
- scenario_c
- none
```

## Ejemplos de `Score`

```text
materiality:
1 = marginal
2 = relevant
3 = important
4 = critical
```

```text
evidence_quality:
1 = very weak
2 = weak
3 = usable
4 = strong
```

## Ejemplos de `Noul`

```text
“¿Hay una contradicción material que impide construir una recomendación?”
```

```text
“¿Una nueva simulación podría cambiar razonablemente la decisión?”
```

```text
“¿Existe suficiente evidencia para pasar de investigación a estrategia?”
```

---

# 5. JEV: dónde NO usarlo

No convertir JEV en:

```text
policy engine
permission engine
causal estimator
forecast model
simulator
financial calculator
source of facts
final human authority
```

Una pregunta de política determinista debe resolverse en código.

Ejemplo incorrecto:

```text
P(“¿un descuento de 14% viola el límite de 12%?”)
```

Eso no necesita juicio probabilístico.

Ejemplo correcto:

```text
P(“¿esta situación corresponde semánticamente a la excepción de cliente estratégico descrita en la política?”)
```

Después el código aplica la regla correspondiente.

---

# 6. Thresholds: política, no propiedad del modelo

No hardcodear dentro del cliente JEV:

```python
if p > 0.8:
    ...
```

Tener una política versionada:

```yaml
question_policy:
  id: evidence_sufficient
  version: 3

  high:
    min_probability: 0.86
    action: allow_transition

  middle:
    min_probability: 0.55
    action: request_more_evidence

  low:
    action: stop_or_escalate
```

En etapas tempranas esos valores no son “óptimos”. Son configuración experimental.

Registrar:

```text
question version
state schema version
JEV model version
raw probabilities
threshold version
branch selected
human decision
eventual outcome
```

Con eso se puede calibrar después.

---

# 7. Loops agénticos

## 7.1 Loop de investigación

LLM:

```text
genera hipótesis
```

JEV o regla:

```text
selecciona la incertidumbre más material
```

Código:

```text
valida herramienta permitida
```

Herramienta:

```text
devuelve evidencia
```

LLM:

```text
actualiza explicación
```

Stop:

```text
evidence sufficient
no new evidence
budget exhausted
unresolvable uncertainty
```

## 7.2 Loop de simulación

LLM/Estratega genera alternativas abiertas.

Código normaliza las alternativas a `ScenarioSpec`.

JEV puede seleccionar cuál escenario merece prioridad.

Simulation Engine calcula.

El agente compara.

El loop se repite **solo si una simulación nueva puede cambiar materialmente la decisión**.

## 7.3 Loop de contradicción

Cuando:

```text
observation
!=
statistical signal
!=
ML prediction
```

no promediar automáticamente.

Primero clasificar la contradicción:

```text
data freshness
different horizon
different target
out-of-distribution
low sample
true business ambiguity
```

Resolver con datos cuando sea posible.

Si no, preservar la discrepancia en el paquete de decisión.

---

# 8. Simulación como herramienta del agente

La simulación es un servicio separado.

```text
Agent Environment
      ↓ request
Simulation Engine
      ↓ result
Agent Environment
```

Debe aceptar escenarios mixtos.

Ejemplo CFO:

```text
Escenario A:
  reponer SKU X

Escenario B:
  reponer parcialmente X
  + acelerar cartera

Escenario C:
  no reponer por 5 días
  + proteger caja

Escenario D:
  reponer X e Y bajo un límite de caja
```

El simulador puede combinar:

```text
cash
margin
inventory
service level
credit exposure
policy constraints
```

Pero cada relación debe declarar su naturaleza:

```text
deterministic
rule_based
forecast_driven
stochastic
causal_estimate
```

No presentar un forecast-driven scenario como si fuera causal.

---

# 9. “La mejor decisión” no siempre es actuar

El estratega debe generar `DecisionOption`, no únicamente `Action`.

Catálogo conceptual:

```text
ACT
WAIT
MONITOR
INVESTIGATE
REQUEST_INFORMATION
SIMULATE
ESCALATE
NO_ACTION
```

Esto evita forzar una intervención solo porque existe una alerta.

Una recomendación puede ser:

> “No intervenir todavía; esperar 72 horas y volver a evaluar si el indicador X supera Y.”

Eso es una decisión válida y puede ser superior desde el punto de vista del CFO.

---

# 10. Objetivos del CFO

Una simulación no puede producir “el óptimo” sin función objetivo.

Representar explícitamente:

```yaml
decision_objectives:
  primary: protect_cash_flow

  secondary:
    - preserve_margin
    - maintain_service_level

  constraints:
    min_cash_buffer_cop: 250000000
    max_inventory_exposure_cop: 800000000
```

Los objetivos deben formar parte del contexto y no quedar enterrados en prompts.

Así se puede explicar por qué:

```text
“comprar más inventario”
```

es localmente óptimo para stock pero globalmente peor para caja.

---

# 11. Knowledge Base cuando no existen precedentes

No intentar fabricar “experiencia histórica” falsa.

Crear una KB estratificada.

## Nivel A · Autoritativo

```text
políticas
contratos
reglas
definiciones de métricas
restricciones financieras
```

## Nivel B · Observado

```text
hechos de datos
resultados medidos
decisiones humanas reales
```

## Nivel C · Derivado

```text
métricas calculadas
clusters
scores
forecast
simulaciones
```

## Nivel D · Inferencia provisional

```text
“clientes con patrón A parecen responder mejor a B”
“el aumento de mora parece coincidir con caída de frecuencia”
```

Puede producirse mediante agente.

Debe llevar:

```text
status: provisional
evidence_refs
scope
created_at
model_version
support_count
contradiction_count
expiry
```

No puede citarse como hecho.

## Nivel E · Heurística validada

Una inferencia solo pasa aquí después de:

- soporte de outcomes reales;
- validación humana explícita; o
- un criterio estadístico definido por el equipo.

---

# 12. Self-refinement sin autoengaño

El ciclo correcto es:

```text
InferenceCandidate
       ↓
store as provisional
       ↓
new real cases
       ↓
human decisions + measured outcomes
       ↓
compare support / contradiction
       ↓
promote / keep provisional / deprecate
```

No:

```text
LLM generated claim
    ↓
LLM retrieves claim
    ↓
LLM agrees with itself
    ↓
“validated knowledge”
```

Ese patrón genera feedback autoconfirmatorio.

Regla:

> **Una inferencia generada por IA no puede validarse únicamente con otra inferencia de IA.**

---

# 13. Esquema sugerido de `KnowledgeItem`

```json
{
  "knowledge_id": "K-0192",
  "kind": "inference",
  "status": "provisional",
  "claim": "Clientes con caída sostenida de frecuencia y aumento de mora muestran mayor riesgo de abandono.",
  "scope": {
    "scenario": "churn"
  },
  "evidence_refs": [
    "QC-123",
    "SIG-55"
  ],
  "generated_by": {
    "component": "analyst",
    "model_version": "..."
  },
  "support": {
    "cases": 3
  },
  "contradictions": {
    "cases": 1
  },
  "valid_from": "2026-10-01",
  "expires_at": "2027-01-01"
}
```

Cuando exista outcome:

```text
observation -> KnowledgeEvaluator -> update support/contradiction
```

---

# 14. Retrieval de memoria

No recuperar simplemente “los 5 casos más parecidos”.

Usar una mezcla:

```text
scenario similarity
entity similarity
behavioral similarity
cluster / latent profile
policy context
decision type
outcome availability
recency
```

Separar:

```text
precedent_without_outcome
precedent_with_outcome
provisional_inference
validated_heuristic
```

El agente debe saber qué tipo está leyendo.

---

# 15. Clustering en memoria

El clustering puede ser útil sin convertirlo en verdad causal.

Ejemplo para churn:

```text
behavioral view
price sensitivity view
payment behavior view
product mix view
seasonality view
```

Un cliente puede tener memberships suaves:

```text
price_sensitive: 0.60
seasonal: 0.25
declining_engagement: 0.15
```

Esto puede servir para:

- recuperar precedentes;
- encontrar cohorts;
- crear features;
- comparar calibración;
- analizar outcomes.

No llamarlo “classifier de churn” hasta que exista un target supervisado.

---

# 16. Evaluación del entorno agéntico

No evaluar solo si el texto “suena bien”.

## Métricas de proceso

```text
tool calls / caso
LLM calls / caso
JEV calls / caso
simulations / caso
latency
cost
loop depth
fallback rate
```

## Métricas de calidad

```text
evidence citation validity
policy compliance
unsupported claim rate
human edit rate
human reject rate
decision reversal rate
```

## Métricas de valor

Cuando exista producción:

```text
outcome improvement
time-to-decision
cash recovered
margin protected
stockout avoided
unnecessary intervention rate
```

---

# 17. Pruebas obligatorias del grafo

Fixtures mínimos:

```text
A. solo reglas, sin ML
B. señal ML válida
C. señal ML experimental
D. ML OOD
E. ML contradice hecho determinista
F. dos modelos discrepan
G. política bloquea recomendación
H. simulador falla
I. ninguna alternativa domina
J. NO_ACTION es óptima
K. no existen precedentes
L. existen precedentes contradictorios
M. knowledge provisional contradice outcome nuevo
```

Cada test debe comprobar:

- ruta tomada;
- stop condition;
- trazabilidad;
- no escalamiento de autoridad;
- output final.

---

# 18. Arquitectura de modelo recomendada

No fijar un proveedor dentro del grafo.

```text
ReasoningModelAdapter
DecisionModelAdapter
SimulationAdapter
SignalProviderAdapter
KnowledgeStoreAdapter
```

Esto permite sustituir:

```text
Claude
JEV
otro decision model
otro LLM
otro simulator
```

sin reescribir el dominio.

---

# 19. Orden recomendado de implementación

## Etapa 1

Contratos y fixtures.

## Etapa 2

DecisionContext + adapters falsos.

## Etapa 3

Analyst/Strategist con loops acotados.

## Etapa 4

Simulation tool.

## Etapa 5

JEV para una única microdecisión de routing.

## Etapa 6

Knowledge Base provisional/validated.

## Etapa 7

Outcome monitor completo para todos los escenarios.

## Etapa 8

Calibración, shadow mode y optimización.

---

# 20. Filosofía final

No construir:

> “una red de agentes que haga todo”.

Construir:

> “un entorno de decisión que sepa qué componente tiene autoridad sobre cada tipo de incertidumbre”.

La arquitectura ideal debe seguir siendo útil si mañana:

- desaparece un modelo ML;
- cambia JEV;
- cambia el LLM;
- aparece un mejor simulador;
- no existe historial;
- existe abundante historial;
- un modelo contradice datos;
- un CFO decide no actuar.

Eso es lo que convierte la capa agéntica en infraestructura y no en una demo.
