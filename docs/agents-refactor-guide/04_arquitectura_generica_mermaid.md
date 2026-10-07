# Arquitectura genérica sugerida de Centinela

Este archivo contiene una arquitectura genérica de referencia para coordinar datos, reglas, estadística, ML, simulación, memoria, JEV, agentes, humanos y outcomes sin acoplar la capa agéntica a una implementación específica.

---

# Diagrama principal

```mermaid
flowchart TB

    %% =========================
    %% FUENTES Y CAPA ANALÍTICA
    %% =========================

    DATA["Datos / vistas / snapshots<br/>al corte"] --> SEM["Capa semántica<br/>métricas + provenance"]

    SEM --> OBS["Observaciones<br/>hechos verificables"]

    RULES["Reglas deterministas"] --> SIGNALS["Signal Registry"]
    STATS["Estadística"] --> SIGNALS
    ML["ML / Forecasts<br/>opcional"] --> SIGNALS
    SEM --> SIGNALS

    SIGNALS --> AS["AnalyticalSignal<br/>tipo + horizonte + calidad + provenance"]

    %% =========================
    %% CONTEXTO DE DECISIÓN
    %% =========================

    OBS --> CTX["DecisionContext"]
    AS --> CTX
    POL["Políticas y restricciones"] --> CTX
    OBJ["Objetivos de negocio / CFO"] --> CTX
    KBV["Knowledge validado<br/>precedentes + outcomes"] --> CTX
    KBP["Knowledge provisional<br/>hipótesis / inferencias"] -.->|solo como hipótesis| CTX

    %% =========================
    %% SIMULACIÓN INDEPENDIENTE
    %% =========================

    CTX --> SIM["Simulation Engine<br/>determinista / reglas / forecast / Monte Carlo"]
    AS --> SIM
    POL --> SIM
    OBJ --> SIM

    SIM --> SR["ScenarioResult<br/>supuestos + outputs + incertidumbre"]
    SR --> CTX

    %% =========================
    %% ENTORNO AGÉNTICO
    %% =========================

    CTX --> ORCH["Orquestador / Agent Environment"]

    ORCH --> ANALYST["Reasoning Agent<br/>entender caso + hipótesis"]

    ANALYST --> FABRIC["Decision Fabric<br/>JEV / decisiones tipadas"]

    FABRIC -->|investigar| TOOLS["Herramientas controladas<br/>SQL / búsqueda / servicios"]
    TOOLS --> OBS

    FABRIC -->|simular| SIM

    FABRIC -->|reconciliar| RECON["Reconcile<br/>contradicciones / gaps"]
    RECON --> CTX

    FABRIC -->|suficiente| STRAT["Strategist<br/>construir opciones"]

    %% =========================
    %% OPCIONES DE DECISIÓN
    %% =========================

    STRAT --> OPT["DecisionOption"]

    OPT --> O1["ACT"]
    OPT --> O2["WAIT"]
    OPT --> O3["MONITOR"]
    OPT --> O4["INVESTIGATE"]
    OPT --> O5["REQUEST INFORMATION"]
    OPT --> O6["SIMULATE"]
    OPT --> O7["ESCALATE"]
    OPT --> O8["NO ACTION"]

    OPT --> VERIFY["Verifier + Policy Engine<br/>cifras / reglas / permisos / versiones"]

    VERIFY --> PACKAGE["Decision Package<br/>evidencia + escenarios + incertidumbre"]

    PACKAGE --> HUMAN{"Human Gate<br/>CFO / responsable"}

    HUMAN -->|aprobar| EXEC["Executor<br/>idempotente / sandbox o integración"]
    HUMAN -->|editar| CTX
    HUMAN -->|rechazar| DECLOG["Decision Log"]
    HUMAN -->|pedir más análisis| CTX

    %% =========================
    %% OUTCOMES Y APRENDIZAJE
    %% =========================

    EXEC --> MON["Outcome Monitor<br/>7 / 30 / 60 / 90 días"]
    DECLOG --> MEM["Memory / Outcome Store"]
    MON --> MEM

    MEM --> KBV

    ANALYST -.->|InferenceCandidate| KBP

    KBP --> KGATE{"Knowledge Validation Gate"}
    MEM --> KGATE
    KGATE -->|outcome / validación humana / criterio estadístico| KBV
    KGATE -->|sin soporte| KBP
    KGATE -->|contradicha / obsoleta| KBD["Deprecated Knowledge"]

    %% =========================
    %% CONTROL DE LOOPS
    %% =========================

    BUDGET["Loop Policy<br/>budgets + stop conditions + observabilidad"] -.-> ORCH
    BUDGET -.-> FABRIC
    BUDGET -.-> SIM

    %% =========================
    %% PRINCIPIO DE AUTORIDAD
    %% =========================

    AUTH["Principio:<br/>modelo juzga significado<br/>código conserva autoridad"] -.-> VERIFY
```

---

# Lectura rápida del diagrama

La capa agéntica no recibe directamente un modelo de ML. Recibe un `DecisionContext`.

El ML, las reglas y la estadística son proveedores intercambiables de `AnalyticalSignal`.

La simulación es un servicio independiente. Puede consumir señales ML, pero no depende obligatoriamente de ellas.

El agente puede solicitar una simulación cuando detecta que un what-if puede cambiar la decisión.

JEV vive dentro de `Decision Fabric`, donde responde preguntas acotadas de routing, completitud, prioridad, contradicción o next-step.

Las acciones finales pasan por `Verifier + Policy Engine`.

La memoria separa outcomes reales de inferencias provisionales.

---

# Loop agéntico enfocado

```mermaid
flowchart LR

    START["DecisionContext"] --> UNDERSTAND["Understand Case"]

    UNDERSTAND --> ASSESS{"¿Qué falta para decidir?"}

    ASSESS -->|evidencia| INVESTIGATE["Investigate"]
    INVESTIGATE --> UPDATE["Update Context"]
    UPDATE --> ASSESS

    ASSESS -->|what-if material| SIMULATE["Simulate"]
    SIMULATE --> UPDATE

    ASSESS -->|contradicción| RECONCILE["Reconcile"]
    RECONCILE --> UPDATE

    ASSESS -->|ambigüedad alta| ESCALATE["Escalate / Human"]

    ASSESS -->|suficiente| STRATEGIZE["Strategize"]

    STRATEGIZE --> COMPARE["Compare Decision Options"]
    COMPARE --> PACKAGE["Decision Package"]

    PACKAGE --> HUMAN["Human Decision"]

    LIMITS["Budget + max rounds + stop policy"] -.-> ASSESS
```

---

# Contratos entre módulos

```text
Data Layer
    ↓
Observation

Rules / Statistics / ML
    ↓
AnalyticalSignal

Agent / CFO
    ↓
ScenarioSpec

Simulation Engine
    ↓
ScenarioResult

Context Builder
    ↓
DecisionContext

Strategist
    ↓
DecisionOption

Human / Executor
    ↓
DecisionEvent + ExecutionEvent

Outcome Monitor
    ↓
OutcomeEvent

Knowledge Service
    ↓
KnowledgeItem
```

---

# Regla de desacoplamiento

Una implementación cumple la arquitectura si el siguiente cambio no obliga a reescribir el grafo:

```text
RuleBasedChurn
        ↓
StatisticalChurn
        ↓
XGBoostChurn
        ↓
FutureChurnModel
```

Todos deben producir el mismo tipo lógico:

```text
AnalyticalSignal
```

De forma equivalente:

```text
DeterministicSimulation
        ↓
ForecastDrivenSimulation
        ↓
MonteCarloSimulation
```

todos producen:

```text
ScenarioResult
```

Y el ambiente agéntico permanece estable.

---

# Roles resumidos

```text
SQL / Python:
    hechos y cálculos

Rules:
    restricciones deterministas

Statistics / ML:
    señales predictivas o descriptivas

Simulation:
    futuros condicionados a supuestos

LLM:
    reasoning abierto, hipótesis, síntesis, estrategia

JEV:
    microdecisiones tipadas y routing

Verifier / Policy Engine:
    autoridad programática

Human:
    decisión de alto impacto

Outcome Monitor:
    verdad posterior observable

Knowledge Service:
    memoria, precedentes y aprendizaje progresivo
```

---

# Restricción más importante

Nunca transformar:

```text
inference
→ memory
→ retrieved inference
→ repeated inference
→ “truth”
```

La promoción de conocimiento requiere una fuente externa al propio modelo:

```text
outcome real
validación humana
o
criterio estadístico explícito
```

Esto permite que el sistema se auto-refine sin autoconfirmarse.
