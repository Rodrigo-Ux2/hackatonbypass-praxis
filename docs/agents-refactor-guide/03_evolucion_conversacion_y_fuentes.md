# Evolución de la discusión: de un grafo lineal a un entorno de decisión

## Objetivo de este documento

Este documento reconstruye, en orden, cómo fue cambiando la idea de la arquitectura agéntica de Centinela durante la conversación.

No es una transcripción literal. Parafrasea las preguntas, observaciones y conclusiones, y marca qué elementos surgieron como consecuencia de cada discusión.

También incluye las fuentes revisadas:

- documentación y archivos del reto;
- estado actual descrito del proyecto;
- artículo oficial de TypeSafe sobre System One Models y JEV;
- artículos de Hugging Face compartidos durante la conversación.

---

# 1. Punto de partida: “quiero refinar la capa de agentes”

## Pregunta inicial, parafraseada

La preocupación inicial era que la arquitectura general y el enfoque productivo estaban razonablemente bien, pero la capa agéntica podía ser mucho más sofisticada. Otros equipos habían destacado por clustering o por agentes, y la pregunta era:

> ¿Hasta qué punto los agentes dependen de cómo definamos los modelos de ML, y cómo conviene usar JEV de forma más profunda?

## Estado de Centinela observado

El sistema actual seguía aproximadamente:

```text
evidence
→ analyst
→ verify_analysis
→ strategist
→ verify_strategy
→ decider/JEV
→ package
→ human approval
→ execute
```

En el proyecto actual:

- las reglas de negocio se mantienen en código;
- el Estratega selecciona entre acciones ya calculadas;
- las cifras son verificadas;
- JEV funciona principalmente como un decisor final;
- pricing, inventario y riesgo de mora son servicios analíticos, no agentes;
- el humano aprueba antes de ejecutar.

La arquitectura del hackathon también planteaba explícitamente cuatro roles: Vigía, Analista, Estratega y Ejecutor, con aprobación humana antes de actuar.  
**Fuente:** *Hackathon By Paseo*, p. 6.

La arquitectura de referencia separaba orquestación, herramientas, datos y modelos de lenguaje.  
**Fuente:** *Hackathon By Paseo*, p. 13.

La regla de oro del reto era que los números los calculan SQL o Python y el modelo razona, explica y redacta.  
**Fuente:** *Hackathon By Paseo*, p. 14.

## Primera observación

La debilidad principal no era “tener pocos agentes”.

Era que el flujo era todavía bastante lineal y los grandes bloques cognitivos quedaban concentrados en Analyst y Strategist.

JEV se estaba usando sobre todo como:

```text
LLM reasoning
    ↓
JEV final check / choice
```

cuando el paradigma System One sugiere otro uso:

```text
muchas microdecisiones acotadas
    ↓
control fino del workflow
```

TypeSafe afirma que los workflows de producción más fiables tienden a descomponerse en muchas preguntas independientes y a usar probabilidades para controlar comportamiento antes del branching final.

**Fuente oficial:** TypeSafe AI, *Introducing System One Models & Jev*, sección “Workflow evals”.  
https://typesafe.ai/blog/introducing-system-one-models-and-jev

---

# 2. Cambio de enfoque: JEV no como “otro agente”

## Pregunta implícita

Si JEV es muy rápido y devuelve decisiones tipadas, ¿debería ocupar más partes del grafo?

## Evolución de la idea

Sí, pero no como reemplazo de Claude ni como agente general.

Se propuso pensar JEV como una **decision fabric**:

```text
LLM:
  razonamiento abierto

JEV:
  juicios acotados repetidos

Código:
  autoridad y ejecución
```

Ejemplos adecuados para JEV:

```text
¿qué ruta aprobada aplica?
¿falta evidencia?
¿se necesita simular?
¿es necesario escalar?
¿qué escenario merece prioridad?
¿el análisis está suficientemente completo?
```

El artículo compartido sobre JEV describe el patrón:

```text
state + typed questions
→ structured answers
→ application action
```

y recalca que el código conserva la acción y la autoridad.

**Fuente:** Hugging Face Community Article, *Jev System One Model: A Practical Guide to Typed AI Decisions*, secciones “What System One means in software”, “How the Jev System One model works” y “Using Jev with LLMs and agents”.  
https://huggingface.co/blog/paidaxccc/jev-system-one-model-a-practical-guide-to-typed-ai

El mismo artículo distingue `Choice`, `Score` y `Noul`, y recomienda preguntas atómicas, state enfocado y contrato versionado.

---

# 3. Problema detectado: probabilities ≠ truth

## Pregunta

Si JEV devuelve probabilidades, ¿podemos utilizarlas directamente como confianza del sistema?

## Evolución

Se identificó que Centinela tenía thresholds como:

```text
0.8
0.7
0.5
```

pero el propio proyecto reconocía que esas probabilidades no estaban calibradas.

La conclusión fue:

> un output tipado puede eliminar errores de formato, pero no elimina errores semánticos.

Un `Choice` siempre válido puede elegir la opción equivocada.

El artículo de JEV insiste en que una probabilidad no garantiza accuracy y que los thresholds deben evaluarse contra datos representativos.

**Fuente:** Hugging Face, *Jev System One Model: A Practical Guide to Typed AI Decisions*, sección “Probability, confidence, and thresholds”.

El artículo compartido sobre Decisions API refuerza el mismo principio:

```text
model judgment ∩ deterministic policy = executable path
```

y señala que confidence debe tratarse como señal de routing, no como autorización.

**Fuente:** Hugging Face Community Article, *What Is OpenAI Decisions API? A Practical Guide*, secciones “How the decision loop works”, “Where it belongs in an agent architecture” y “Calibration”.  
https://huggingface.co/blog/sora-2/what-is-openai-decisions-api-a-practical-guide

---

# 4. El bloqueo aparente: “sin datos buenos no tenemos ML”

## Pregunta del usuario, parafraseada

Los datos son sintéticos, cubren solo un año y no traen labels explícitos. Si no podemos entrenar ML realmente bueno, y la capa de agentes necesita esos modelos, ¿no estamos bloqueados?

## Contexto del reto

El kit contiene una empresa ficticia, 12 meses de datos y todos los nombres y cifras son sintéticos.

**Fuente:** `README.md`, introducción.

La presentación del reto especifica:

- 12 meses;
- octubre 2025 a septiembre 2026;
- 269.595 filas en 15 tablas;
- dataset sintético;
- problemas sembrados.

**Fuente:** *Hackathon By Paseo*, pp. 4 y 10.

El README también explica que el generador puede crear datasets alternativos con la misma estructura y los escenarios en entidades diferentes, principalmente para probar que la solución no está memorizando el dataset oficial.

## Observación refinada

“No hay labels” resultó ser una afirmación parcialmente correcta.

Para varias tareas, los labels se pueden derivar retrospectivamente:

```text
forecast demanda -> demanda futura observada
mora -> pago posterior
stockout -> existencia futura
churn -> recompra/no recompra en horizonte H
```

Pero el problema serio apareció en otro lugar:

```text
contexto
→ intervención elegida
→ resultado atribuible a esa intervención
```

El dataset no contiene un historial real y amplio de decisiones empresariales y outcomes de las intervenciones.

Por eso puede ser posible entrenar modelos predictivos limitados, pero no aprender fácilmente:

> “qué intervención funciona mejor para qué tipo de caso”.

---

# 5. Segunda transformación: ML deja de ser dependencia obligatoria

## Pregunta

Entonces, ¿la capa agéntica puede mejorarse mientras otros compañeros trabajan en ML, reglas y estadística?

## Respuesta arquitectónica

Sí, siempre que exista un contrato intermedio.

Se abandonó mentalmente:

```text
ML específico
    ↓
agente
```

y se propuso:

```text
ML / reglas / estadística
         ↓
AnalyticalSignal
         ↓
DecisionContext
         ↓
Agent Environment
```

El agente no necesita saber si una señal viene de:

```text
regla
regresión logística
LightGBM
Isolation Forest
modelo futuro
```

Debe saber:

```text
qué significa
para qué horizonte
de qué corte
qué incertidumbre tiene
qué usos soporta
qué usos NO soporta
```

---

# 6. Nace el `Evidence / Analytical Signal Contract`

## Pregunta

¿Qué constraints deberían recibir los compañeros que desarrollan ML y estadística?

## Conclusión

No imponerles algoritmo.

Imponerles interfaz y semántica.

Se propuso diferenciar:

```text
observation
rule
statistical_signal
prediction
forecast
simulation
policy
```

Porque no tienen la misma autoridad epistemológica.

Un saldo vencido observado no debe tratarse igual que:

```text
P(default_30d)=0.72
```

y ninguno de los dos debe tratarse igual que:

```text
“si subimos precio 3%, estimamos X”
```

El proyecto actual ya da un paso en esa dirección mediante `RecordedQuery`, pero convierte las salidas de ML en evidencia con un tratamiento muy similar. El nuevo contrato debe conservar más semántica.

---

# 7. Restricción temporal: `as_of` se vuelve requisito central

## Pregunta

¿Cómo hacer que ML y agentes puedan desarrollarse independientemente sin generar una demo irreal?

## Resultado

Todo componente debe vivir en el mismo corte temporal.

El README exige que el sistema pueda “vivir” cualquier día y que las consultas filtren `fecha <= día_simulado`.

**Fuente:** `README.md`, sección “Reloj simulado”.

La presentación describe el reloj simulado como una capacidad del backend para avanzar día a día.

**Fuente:** *Hackathon By Paseo*, p. 15.

Por tanto:

```text
training_cutoff <= decision_as_of
feature_timestamp <= decision_as_of
data_cutoff <= decision_as_of
```

se vuelve una constraint de arquitectura, no solo de ML.

---

# 8. Separación entre predicción y decisión

## Pregunta implícita

¿El equipo de ML debería entregar también la acción recomendada?

## Conclusión

No, salvo que exista evidencia real de intervenciones y outcomes.

El ML debe producir algo como:

```text
P(default_30d)
forecast(demand)
stockout risk
anomaly score
```

La capa de decisión incorpora:

```text
predicción
+ políticas
+ objetivos
+ contexto
+ simulaciones
+ precedentes
```

y construye una recomendación.

Esto mantiene clara la atribución:

```text
predictive intelligence != prescriptive authority
```

---

# 9. Pregunta del CFO: “la mejor sugerencia no siempre es una acción”

## Pregunta del usuario, parafraseada

Desde la perspectiva de análisis y sistemas de un CFO, en muchos casos lo óptimo podría ser no actuar, esperar, pedir más información o comparar escenarios. ¿Cómo representarlo?

## Transformación

El output del Strategist dejó de pensarse como `Action`.

Pasó a ser:

```text
DecisionOption
```

con posibilidades conceptuales:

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

Esto modifica la finalidad del sistema:

Antes:

> detectar problema → recomendar acción.

Después:

> construir estado de decisión → reducir incertidumbre → recomendar la siguiente decisión racional.

---

# 10. Aparece la necesidad de contexto empresarial global

## Pregunta

Si cada escenario se analiza aisladamente, ¿cómo evitar recomendaciones localmente óptimas pero globalmente malas?

Ejemplo discutido:

```text
quiebre de stock
→ comprar más inventario
→ consume caja
→ cartera está deteriorada
→ la decisión global puede cambiar
```

## Evolución

Se introdujo `DecisionContext`.

Su papel es unir:

```text
observaciones
señales
políticas
restricciones
objetivos del CFO
precedentes
simulaciones
incertidumbres
```

La arquitectura deja de ser puramente escenario-céntrica.

---

# 11. Simulación pasa a ser una capa de primera clase

## Pregunta

¿La simulación es parte de ML? ¿Debería ser `ML -> Simulación -> Agentes`?

## Conclusión

No necesariamente.

Una simulación puede ser:

```text
determinista
rule-based
forecast-driven
Monte Carlo
causal
```

y solo algunas variantes utilizan ML.

Por eso se propuso:

```text
Signals ─────────┐
Policies ────────┤
Objectives ──────┼──> Simulation Engine
Constraints ─────┤
ML forecasts ────┘
```

y el Simulation Engine devuelve `ScenarioResult`.

El agente puede solicitar simulaciones cuando detecta que un what-if puede cambiar materialmente la decisión.

---

# 12. Nace el loop de simulación

## Pregunta implícita

¿Cómo evitar hacer simulaciones innecesarias o infinitas?

## Solución

Usar un loop acotado:

```text
candidate strategy
      ↓
¿una simulación puede cambiar la decisión?
      ↓ sí
simulate
      ↓
update DecisionContext
      ↓
compare again
```

La simulación deja de ser un paso fijo y se convierte en una herramienta.

JEV puede ayudar a decidir:

```text
qué escenario merece simularse
si otra simulación aporta valor
si la incertidumbre restante exige escalamiento
```

---

# 13. Simulaciones mixtas

## Pregunta

¿Tiene sentido combinar escenarios de distintas áreas y no analizarlos independientemente?

## Resultado

Sí, especialmente desde la perspectiva del CFO.

Ejemplo:

```text
inventory action
+ cash effect
+ receivables state
+ margin effect
+ service level
```

Un simulador mixto permite comparar:

```text
comprar todo
comprar parcialmente
cobrar primero
ajustar precio
esperar
combinar intervenciones
```

Pero se añadió una constraint:

> una simulación no puede fingir causalidad que los datos no respaldan.

Debe distinguir outputs deterministas de outputs dependientes de forecasts o supuestos.

---

# 14. El CFO introduce función objetivo

## Observación

“Óptimo” no existe sin especificar qué se optimiza.

Por tanto se propuso incorporar:

```text
primary objective
secondary objectives
constraints
```

Ejemplo:

```text
primary:
  protect_cash_flow

secondary:
  preserve_margin
  maintain_service_level
```

Eso permite explicar por qué una decisión localmente buena puede descartarse globalmente.

---

# 15. Memoria: de “últimos precedentes” a knowledge system

## Pregunta

¿Cómo mejorar agentes si al comenzar en producción no existen decisiones pasadas?

## Situación actual

Centinela ya almacena decisiones y outcomes a 7/30/60 días para algunos escenarios, y reutiliza precedentes en análisis posteriores.

En la implementación descrita, esa memoria no reentrena modelos; simplemente incorpora casos previos al contexto.

## Transformación

Se propuso una KB con estratos:

```text
authoritative
observed
derived
provisional inference
validated heuristic
deprecated
```

Con cold start:

```text
políticas
reglas
documentación
señales
hipótesis provisionales
```

Sin inventar precedentes históricos.

---

# 16. “Auto-refinement” con una condición estricta

## Idea

Permitir que el agente detecte patrones y cree conocimiento reusable.

## Riesgo detectado

Un sistema puede terminar validándose a sí mismo:

```text
LLM inventa patrón
→ lo guarda
→ lo recupera
→ vuelve a estar de acuerdo
→ lo considera verdad
```

## Política propuesta

Las inferencias de IA se almacenan como:

```text
provisional
```

y solo pueden ascender mediante:

```text
outcome real
human validation
criterio estadístico explícito
```

Regla:

> una inferencia generada por IA no puede validarse únicamente con otra inferencia generada por IA.

El objetivo de la memoria deja de ser solo “dar contexto a Claude”.

Pasa a ser también:

> generar el dataset longitudinal que hoy falta.

---

# 17. Outcome loop: el sistema comienza a fabricar sus futuros labels

La secuencia deseada en producción se vuelve:

```text
state
→ signals
→ simulations
→ recommendation
→ human decision
→ executed intervention
→ outcome
```

Después se conserva:

```text
(state,
 recommendation,
 human_decision,
 intervention,
 outcome)
```

Eso permite en el futuro:

- calibrar JEV;
- evaluar reglas;
- entrenar modelos;
- comparar estrategias;
- analizar causalidad con mucho más fundamento;
- refinar memoria.

La presentación original del reto ya indicaba que niveles mayores de autonomía deberían ganarse en producción con historial de aciertos.

**Fuente:** *Hackathon By Paseo*, p. 19.

---

# 18. Clustering: observación lateral

## Idea del usuario, parafraseada

Para churn, en lugar de un clustering rígido, podría haber varias capas de agrupación y luego una representación de intersecciones o memberships para capturar excepciones.

## Lectura de la idea

La intuición se aproxima más a:

```text
hierarchical clustering
multi-view clustering
soft clustering
mixture-of-experts style representations
```

que a un K-Means rígido.

Ejemplo:

```text
behavior
× price sensitivity
× payment behavior
× product mix
× seasonality
```

Un cliente puede pertenecer parcialmente a varios perfiles.

La salvedad fue terminológica:

> mientras no exista un target de churn, eso sigue siendo representación/segmentación, no un clasificador supervisado de churn.

Puede convertirse después en features para uno.

---

# 19. Modelo mental final alcanzado

El modelo mental inicial se parecía a:

```text
Data
 ↓
ML
 ↓
Agents
 ↓
Action
```

El modelo mental refinado es:

```text
             Observations
                  │
Rules ────────────┤
Statistics ───────┤
ML ───────────────┼──> Analytical Signals
                  │
Policies ─────────┤
                  ↓
            Decision Context
             ↙          ↘
      Simulation       Agent Environment
             ↘          ↙
           Scenario Results
                  ↓
            Decision Options
                  ↓
             Human Decision
                  ↓
               Outcome
                  ↓
      Memory / Knowledge Refinement
                  └──────────────→ contexto futuro
```

Y dentro del entorno:

```text
LLM = reasoning abierto
JEV = microdecisiones tipadas
Code = autoridad
Simulation = what-if
ML = predicción/forecast
Memory = evidencia histórica
Human = decisión de alto impacto
```

---

# 20. Fuentes del reto utilizadas

## `Hackathon By Paseo.pptx.pdf`

- p. 4: dataset sintético y problemas sembrados.
- p. 6: los cuatro agentes y aprobación humana.
- p. 10: 12 meses, 269.595 filas, tablas del dataset.
- p. 13: arquitectura de referencia.
- p. 14: stack recomendado y regla “SQL/Python calcula; modelo razona”.
- p. 15: backend, reloj simulado, aprobación, costo/latencia y robustez.
- p. 16: capa semántica y vistas SQL.
- p. 19: IA responsable y autonomía ganada con historial de aciertos.

## `README.md`

- empresa y cifras ficticias;
- 12 meses de datos;
- reloj simulado;
- escenarios sembrados;
- generador de datasets alternativos.

## `metricas.yaml`

La capa semántica define métricas como:

- margen;
- saldo vencido;
- días de pago;
- cobertura;
- descuento en exceso;
- intervalo habitual de compra.

También deja explícito que los agentes consumen las métricas y no las recalculan con el LLM.

---

# 21. Fuentes web revisadas

## Fuente primaria

TypeSafe AI — *Introducing System One Models & Jev*  
https://typesafe.ai/blog/introducing-system-one-models-and-jev

Aspectos relevantes:

- state estructurado;
- outputs tipados;
- probabilidades;
- preguntas descompuestas;
- workflows con comportamiento probabilístico;
- JEV como componente de software, no como generador de texto.

## Fuente comunitaria compartida

Hugging Face — *Jev System One Model: A Practical Guide to Typed AI Decisions*  
https://huggingface.co/blog/paidaxccc/jev-system-one-model-a-practical-guide-to-typed-ai

Aspectos relevantes:

- `Choice`, `Score`, `Noul`;
- state enfocado;
- atomicidad de preguntas;
- thresholds evaluados;
- JEV + LLM + aplicación;
- código conserva autoridad.

## Fuente comunitaria compartida

Hugging Face — *What Is OpenAI Decisions API? A Practical Guide*  
https://huggingface.co/blog/sora-2/what-is-openai-decisions-api-a-practical-guide

Aspectos relevantes:

- bounded decision;
- agent next-step selection;
- policy check posterior;
- confidence no equivale a accuracy;
- calibración;
- shadow mode;
- separación planner / decision model / policy / execution.

---

# 22. Resultado conceptual

La evolución más importante fue esta:

> Centinela deja de pensarse como una cadena que necesita ML para poder recomendar acciones y pasa a pensarse como un **entorno de decisión** capaz de funcionar con reglas, estadística, ML o ausencia de ML; capaz de invocar simulación para reducir incertidumbre; capaz de recomendar no actuar; y capaz de generar gradualmente el historial necesario para mejorar sus propias decisiones sin convertir inferencias de IA en hechos.
