# Guía modular de desarrollo para la evolución de Centinela

## Propósito

Esta guía propone cómo evolucionar Centinela en módulos casi aislados para que el trabajo del entorno agéntico pueda avanzar en paralelo al trabajo de ML, estadística, reglas y simulación, sin volver a caer en la dependencia:

> “si no tengo un modelo predictivo suficientemente bueno, no puedo construir ni probar la capa agéntica”.

La idea central es que **ML no sea una dependencia obligatoria del entorno agéntico**. El agente debe consumir un contrato estable de señales analíticas y operar correctamente cuando una señal provenga de reglas, estadística, ML, simulación o cuando simplemente no exista.

La arquitectura propuesta sigue cuatro principios:

1. **Las fuentes analíticas producen señales; no toman la decisión final.**
2. **La simulación es un servicio independiente y puede o no usar ML.**
3. **Los agentes razonan sobre un `DecisionContext` normalizado.**
4. **Las decisiones de alto impacto siguen autorizadas por código y/o una persona, no por el modelo.**

---

# 1. Qué puede desarrollarse en paralelo

## Equipo de datos / ML / estadística

Su responsabilidad termina en producir una señal bien descrita y evaluable.

Puede cambiar internamente:

- reglas;
- SQL;
- estadística;
- regresión;
- clustering;
- forecasting;
- gradient boosting;
- ensembles;
- otro enfoque futuro.

El entorno agéntico no debería requerir saber cómo se produjo la señal.

Salida estable:

```text
Raw Data
    ↓
Feature / metric / model implementation
    ↓
AnalyticalSignal
```

## Equipo de simulación

Su responsabilidad es evaluar escenarios contrafactuales o “what-if” bajo supuestos explícitos.

Puede usar:

- fórmulas deterministas;
- reglas;
- forecasts;
- ML;
- distribuciones de probabilidad;
- políticas;
- restricciones operativas;
- combinaciones de varias áreas.

Salida estable:

```text
ScenarioSpec
    ↓
SimulationEngine
    ↓
ScenarioResult
```

## Equipo agéntico

Su responsabilidad comienza una vez existen hechos, señales, políticas, memoria y/o simulaciones normalizadas.

```text
DecisionContext
    ↓
Investigar
    ↓
Reducir incertidumbre
    ↓
Comparar alternativas
    ↓
Proponer siguiente decisión
```

El entorno agéntico no debería asumir que existe ML, ni que siempre existe una acción que ejecutar.

---

# 2. Contratos mínimos que conviene congelar primero

## 2.1 `AnalyticalSignal`

Representa una observación, regla, señal estadística, predicción o forecast.

Ejemplo conceptual:

```json
{
  "signal_id": "customer_default_risk",
  "entity": {
    "type": "customer",
    "id": "C0496"
  },
  "as_of": "2026-09-20",
  "evidence_type": "prediction",
  "method": {
    "type": "ml",
    "name": "arrears-risk",
    "version": "3.1.0"
  },
  "value": {
    "target": "payment_default",
    "value": 0.78,
    "unit": "probability",
    "horizon_days": 30
  },
  "quality": {
    "status": "experimental",
    "calibrated": false,
    "out_of_distribution": false
  },
  "provenance": {
    "data_cutoff": "2026-09-20",
    "feature_window_days": 180,
    "data_version": "sha256:..."
  },
  "usage": {
    "supports": [
      "risk_prioritization",
      "investigation"
    ],
    "does_not_support": [
      "causal_effect",
      "expected_action_success"
    ]
  }
}
```

### Tipos recomendados

```text
observation
rule
statistical_signal
prediction
forecast
simulation_input
```

No usar una `confidence` genérica. La incertidumbre debe tener significado:

```text
clasificación  -> predicted_probability
forecast       -> prediction_interval
anomalía       -> anomaly_score
regla          -> no necesita probabilidad
simulación     -> assumptions + sensitivity
```

## 2.2 `ScenarioSpec`

Describe lo que se quiere simular.

```json
{
  "scenario_id": "S-102",
  "as_of": "2026-09-20",
  "interventions": [
    {
      "type": "partial_replenishment",
      "sku": "SKU-01",
      "quantity": 800
    }
  ],
  "assumptions": {
    "demand_source": "forecast:v4",
    "supplier_lead_time_days": 12
  },
  "objectives": [
    "protect_cash_flow",
    "avoid_stockout"
  ]
}
```

## 2.3 `ScenarioResult`

```json
{
  "scenario_id": "S-102",
  "status": "completed",
  "outputs": {
    "cash_delta": -20000000,
    "margin_delta": 3500000,
    "stockout_risk": 0.18
  },
  "uncertainty": {
    "method": "sensitivity",
    "assumptions_tested": [
      "demand -10%",
      "base demand",
      "demand +10%"
    ]
  },
  "models_used": [
    "inventory-forecast:v4"
  ],
  "data_cutoff": "2026-09-20"
}
```

## 2.4 `DecisionContext`

Es la unidad que consume el entorno agéntico.

Debe contener referencias, no copiar indiscriminadamente toda la información.

```text
DecisionContext
├── case
├── cutoff
├── business_objectives
├── observations
├── analytical_signals
├── policies
├── constraints
├── scenario_results
├── precedents
├── provisional_knowledge
├── unresolved_questions
├── data_quality
└── budgets
```

## 2.5 `DecisionOption`

No limitar la salida del estratega a “una acción”.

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

Una opción debe explicar:

```text
decision_type
rationale
evidence_refs
expected_effect
uncertainties
policy_constraints
simulation_refs
human_role_required
reversibility
```

---

# 3. Módulos sugeridos

## M01 · Capa semántica / datos al corte

Responsabilidad:

- garantizar `as_of`;
- evitar leakage temporal;
- exponer métricas estables;
- versionar los datos;
- producir observaciones verificables.

No debe contener reasoning agéntico.

**Dependencia hacia arriba:** ninguna IA.

**Contrato hacia abajo:** observaciones registradas.

---

## M02 · Signal Registry

Normaliza todas las fuentes analíticas.

```text
SQL / Rules ───────┐
Statistics ────────┤
ML ────────────────┼──> Signal Registry ──> AnalyticalSignal
Forecasts ─────────┤
External analytics ┘
```

Debe permitir:

```text
available
unavailable
low_reliability
out_of_distribution
stale
error
```

Esto permite que el agente continúe aunque un modelo no exista o falle.

---

## M03 · Simulation Engine

Servicio independiente del entorno agéntico.

Entradas:

- hechos;
- señales;
- restricciones;
- políticas relevantes;
- intervención o conjunto de intervenciones;
- objetivos;
- supuestos.

Puede contener varios adaptadores:

```text
DeterministicSimulator
RuleBasedSimulator
ForecastDrivenSimulator
MonteCarloSimulator
DomainSimulator
```

La simulación nunca debería ocultar su nivel epistemológico.

Ejemplo:

```text
“Bajo estas hipótesis, el resultado estimado es X.”
```

No:

```text
“X ocurrirá.”
```

---

## M04 · Decision Context Builder

Es el “pegamento” entre sistemas.

Responsabilidad:

- ensamblar solo el contexto necesario;
- distinguir hecho, predicción, política, simulación e inferencia;
- recuperar memoria relevante;
- incorporar objetivos del CFO;
- detectar información obsoleta;
- mantener IDs de provenance.

No debería razonar profundamente. Debe preparar un estado limpio.

---

## M05 · Knowledge & Memory Service

Separar como mínimo:

```text
authoritative_knowledge
validated_precedents
observed_outcomes
provisional_inferences
deprecated_knowledge
```

La ausencia de decisiones históricas no debe bloquear el agente.

En cold start puede existir:

```text
políticas
reglas documentadas
heurísticas explícitas
patrones derivados de datos
hipótesis inferidas
```

Pero las hipótesis inferidas deben conservar estado `provisional`.

Nunca promover automáticamente una inferencia generada por un modelo a “verdad”.

---

## M06 · Agent Environment

No pensar en “muchos agentes” como objetivo.

Pensar en capacidades:

```text
understand_case
generate_hypotheses
identify_evidence_gaps
request_tools
request_simulation
compare_scenarios
build_decision_options
explain
```

Puede implementarse con uno o varios modelos/agentes, pero las responsabilidades deben estar separadas lógicamente.

---

## M07 · Decision Fabric / Jev Adapter

JEV entra como **microdecision layer**, no como cerebro global.

Ejemplos de preguntas apropiadas:

```text
¿qué hipótesis merece investigación adicional?
¿falta evidencia material?
¿qué escenario merece simularse?
¿el caso necesita escalamiento?
¿el análisis está suficientemente completo para pasar de fase?
¿qué ruta aprobada aplica?
```

No usar JEV para reemplazar:

- autorización;
- cálculo determinista;
- aplicación de políticas explícitas;
- causalidad;
- explicación profunda;
- simulación.

Todos los thresholds deben quedar fuera del cliente de JEV y versionados como política.

---

## M08 · Deterministic Verification & Policy

Responsabilidad:

- validar cifras;
- validar IDs;
- validar versionado;
- validar permisos;
- validar políticas computables;
- validar parámetros;
- verificar que la evidencia exista.

Nunca permitir:

```text
JEV probability -> permission
```

Usar:

```text
model judgment ∩ deterministic policy = permitted path
```

---

## M09 · Human Decision & Execution

El humano no debe recibir únicamente:

```text
“recomendamos hacer X”
```

Debe recibir un expediente:

```text
estado actual
evidencia
incertidumbre
alternativas
no-action option
simulaciones
trade-offs
restricciones
precedentes
por qué se recomienda una opción
```

Después:

```text
approve
edit
reject
request_more_analysis
```

---

## M10 · Outcome Monitor

Registrar:

```text
qué contexto existía
qué se recomendó
qué decidió la persona
qué se ejecutó realmente
qué ocurrió después
```

Esto crea el dataset que actualmente no existe.

Unidad futura de aprendizaje:

```text
(state,
 signals,
 simulations,
 recommendation,
 human_decision,
 executed_intervention,
 outcome)
```

---

# 4. Loops agénticos que sí justifican complejidad

No crear loops solo para “hacer más agentic”.

Un loop debe existir si reduce una incertidumbre concreta.

## Loop de evidencia

```text
hipótesis
  ↓
¿falta evidencia material?
  ↓ sí
consultar herramienta
  ↓
actualizar contexto
  └──── volver a evaluar
```

Stop conditions:

- máximo de rondas;
- presupuesto;
- no existe nueva evidencia;
- información adicional no cambia la decisión;
- evidencia suficiente;
- evidencia imposible de obtener.

## Loop de simulación

```text
estrategia candidata
  ↓
¿resultado depende de una incertidumbre material?
  ↓ sí
crear ScenarioSpec
  ↓
SimulationEngine
  ↓
ScenarioResult
  ↓
comparar
  └──── simular otra alternativa solo si aporta valor
```

## Loop de contradicción

```text
regla / observación / ML no coinciden
          ↓
clasificar contradicción
          ↓
¿es resoluble con datos?
       ↙       ↘
     sí         no
     ↓          ↓
investigar    escalar / declarar incertidumbre
```

---

# 5. Presupuesto y stop policy

Toda investigación debe tener límites explícitos.

Ejemplo:

```yaml
agent_budget:
  max_llm_calls: 6
  max_jev_calls: 12
  max_tool_rounds: 4
  max_simulations: 5
  max_runtime_seconds: 45
```

No son números definitivos; son una interfaz operativa.

El orquestador debe poder finalizar por:

```text
decision_ready
insufficient_evidence
budget_exhausted
policy_blocked
simulation_not_available
human_review_required
```

---

# 6. Filosofía para evitar “no tengo datos, no tengo ML”

El sistema debe ofrecer una escala de madurez por señal.

```text
Nivel 0: no signal
Nivel 1: deterministic rule
Nivel 2: statistical signal
Nivel 3: experimental ML
Nivel 4: validated ML
Nivel 5: production-calibrated ML
```

El entorno agéntico no cambia de arquitectura entre niveles.

Solo cambia:

- autoridad de la señal;
- incertidumbre;
- tipo de afirmación permitida;
- cuánto influye en routing;
- si puede participar en automatización.

Esto permite desarrollar hoy con reglas y sustituirlas mañana por modelos mejores.

---

# 7. Dependencias que sí deben respetar todos los equipos

## Tiempo

Todo debe respetar:

```text
data_cutoff <= decision_as_of
training_cutoff <= decision_as_of
features <= decision_as_of
```

## Provenance

Toda cifra o señal debe saber de dónde salió.

## Semántica

Una probabilidad debe declarar:

```text
target
horizon
population
version
calibration status
```

## Causalidad

Una predicción no puede presentarse como efecto de una intervención.

## Fallback

Toda dependencia opcional debe tener estado explícito de ausencia.

## Versionado

Versionar:

```text
signal contract
simulation contract
decision context
JEV questions
threshold policy
agent prompts
knowledge items
```

---

# 8. Qué construir primero

## Fase A · Contratos

Implementar:

```text
AnalyticalSignal
ScenarioSpec
ScenarioResult
DecisionContext
DecisionOption
KnowledgeItem
OutcomeEvent
```

Crear fixtures para:

```text
sin ML
ML experimental
ML OOD
ML contradictorio
simulación no disponible
sin precedentes
con precedentes
```

## Fase B · Context Builder + simulador dummy

No esperar el ML real.

Construir un simulador determinista sencillo y mocks de señales.

## Fase C · Agent loop mínimo

```text
context
→ analyst
→ evidence gap
→ tool/simulation if needed
→ strategist
→ verifier
→ package
```

## Fase D · JEV como router acotado

Empezar por una sola pregunta observable.

Ejemplo:

```text
next_step ∈ {
  investigate,
  simulate,
  strategize,
  escalate,
  stop
}
```

Evaluarla offline antes de usarla para branching real.

## Fase E · Memoria y knowledge base

Primero almacenar outcomes correctamente.

Después hacer retrieval.

Después permitir refinement.

Nunca al revés.

## Fase F · Modelos reales

Los equipos de ML reemplazan adaptadores sin cambiar el grafo.

---

# 9. Definition of Done del entorno agéntico

La capa agéntica está correctamente desacoplada cuando:

- puede ejecutar un caso sin ningún modelo ML;
- puede ejecutar el mismo caso con una señal ML sin cambiar el grafo;
- puede detectar que una señal está desactualizada;
- puede continuar si una señal falla;
- distingue hecho, predicción y simulación;
- puede decidir `NO_ACTION`;
- puede solicitar una simulación como herramienta;
- un loop tiene presupuesto y stop condition;
- una inferencia provisional nunca se presenta como hecho;
- JEV no autoriza acciones;
- una política determinista no depende de JEV;
- cada decisión puede reconstruirse desde su provenance;
- los outcomes quedan almacenados para evaluación futura.

---

# 10. Regla final de diseño

La arquitectura no debe responder:

> “¿Dónde metemos ML, JEV y más agentes?”

Debe responder:

> “¿Qué incertidumbre existe, qué componente tiene autoridad para reducirla y qué evidencia necesitamos antes de cambiar el estado del mundo?”

Si esa pregunta permanece visible en cada módulo, Centinela puede crecer sin convertirse en un grafo excesivo de subagentes y loops difíciles de validar.
