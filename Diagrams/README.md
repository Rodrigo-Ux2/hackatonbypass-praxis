# Diagramas de Centinela

Flujos revisados contra el código del checkout `bac006a` el **8 de octubre de 2026**. Cada módulo incluye una imagen PNG, un SVG ampliable y una explicación de costos, contexto y análisis debajo de la imagen. Los tres argumentos también aparecen en el pie de cada imagen.

La eficiencia que se explica aquí es una justificación del diseño para el alcance de Centinela. No hay una comparación experimental que demuestre un óptimo universal ni un ahorro porcentual frente a otras arquitecturas.

## Cómo leerlos

Sigue los números y las flechas: las filas alternan su dirección. Los colores separan activadores, datos/contexto, Python/SQL, machine learning local, LLM Claude, JEV TypeSafe, decisión humana y salidas. Las flechas punteadas indican la dependencia señalada en el texto o un retorno para corregir una respuesta.

- **Python/SQL:** aplica reglas, detecta, calcula montos y restringe acciones. No consume tokens de un proveedor.
- **ML predictivo:** CatBoost estima demanda para pricing; LightGBM pronostica demanda para inventario/quiebre; la regresión logística aporta riesgo de mora. Estos modelos se ejecutan localmente.
- **LLM:** explica evidencia, investiga mediante consultas del catálogo y redacta propuestas o respuestas. Los roles y alias se toman de [models.py](../backend/agents/models.py); son configuración del repositorio, no una verificación de disponibilidad del proveedor.
- **JEV:** evalúa alternativas con preguntas tipadas sobre acción, respaldo y política, y detecta posibles instrucciones en los extractos. En quiebre añade peligro, éxito y riesgo por opción. Su probabilidad no está calibrada con resultados de la empresa. En el código actual la urgencia se deriva de la severidad; JEV no la calcula. Si no tiene clave o falla, el grafo usa `FAST_MODEL` de Claude y registra el respaldo; si tampoco responde, el paquete conserva la falta del decisor.
- **Embeddings:** MiniLM multilingüe local con FastEmbed, opcional cuando se configura pgvector. Representa texto para recuperación, no es el modelo generativo ni decide una acción. El catálogo es el modo predeterminado.
- **Humano:** en las alertas aprobables, autoriza la versión vigente antes de generar tareas o borradores. Los servicios predictivos y el chat no tienen ese ciclo de aprobación. Ventas bajo costo usa un acuse de revisión.

Las rutas del backend que aparecen aquí son las del código actual en inglés (`/pricing/simulate`, `/inventory/plan`, etc.). Algunos documentos anteriores conservan nombres de rutas y carpetas en español.

### Modelos configurados en este checkout

| Rol | Modelo / alias local | Dónde entra |
|---|---|---|
| `REASON_MODEL` | `claude-sonnet-5-5` | Investigador de churn, Analista y Estratega |
| `FAST_MODEL` | `claude-haiku-4-5` | Clasificar alcance del chat y respaldar al decisor JEV |
| `REPORT_MODEL` / `CHAT_MODEL` | `claude-opus-5-5` | Informe opcional de bajo costo y respuesta del asistente |
| JEV | `jev-1.13.0` por defecto; configurable con `JEV_MODEL` | Preguntas tipadas del decisor de alertas |
| Pricing | `CatBoostRegressor`, global Poisson | Demanda por precio y simulación económica |
| Inventario | LightGBM global directo multihorizonte | Pronóstico por SKU/bodega; reutilizado por Quiebre |
| Cartera | `StandardScaler` + `LogisticRegression` | Score y contribuciones como evidencia de mora |
| Recuperación opcional | `paraphrase-multilingual-MiniLM-L12-v2`, local, 384 dimensiones | Embeddings de políticas para pgvector |
| Precios autónomo | Regresión log-log con efectos fijos y prior | Elasticidad y opciones en `backend/prices` |

Los alias generativos y JEV describen la configuración leída en [models.py](../backend/agents/models.py), [jev.py](../backend/agents/jev.py) y [embeddings.py](../backend/knowledge/embeddings.py). No se comprobó su disponibilidad externa ni se consultaron tarifas en vivo.

## Índice y reparto de responsabilidades

| Flujo | Activador principal | ML predictivo | LLM | JEV |
|---|---|---|---|---|
| [00 · Arquitectura general](#00-arquitectura-general) | Arranque, revisar datos, avanzar reloj o reanalizar | LightGBM, CatBoost y regresión logística, según módulo | Investigación, Analista y Estratega | Evaluación del paquete de alerta |
| [01 · Fuga de clientes / churn](#01-churn) | Arranque, corte, avance diario o reanálisis | No hay predictor de abandono | Investigador, Analista y Estratega | Acción, respaldo y política |
| [02 · Mora y cartera](#02-cartera) | Arranque/corte o avance del reloj con DATABASE_URL | StandardScaler + LogisticRegression | Analista y Estratega | Acción, respaldo y política |
| [03 · Control de descuentos](#03-descuentos) | Cierre semanal observado en el barrido diario | No requiere predictor | Analista de beneficio y Estratega | Acción, respaldo y política |
| [04 · Ventas bajo costo](#04-ventas-bajo-costo) | Venta confirmada + POST /sales/evaluate, o barrido | No requiere predictor | REPORT_MODEL opcional para redactar | No participa |
| [05 · Erosión del margen](#05-margen) | Arranque, corte, avance diario o reanálisis | CatBoost opcional, como anexo de pricing | Analista y Estratega | Acción, respaldo y política |
| [06 · Quiebre de stock](#06-quiebre-stock) | Barrido al corte / avance diario / reanálisis | LightGBM; respaldo de promedio de salidas de 30 días | Analista y Estratega | Peligro, éxito y riesgo por opción, además del plan |
| [07 · Simulador de pricing](#07-pricing) | CLI de entrenamiento; POST /pricing/simulate o CLI | CatBoostRegressor global con pérdida Poisson | No participa; puede explicar el anexo en Margen | No participa; sí en el expediente de Margen |
| [08 · Pronóstico de inventario](#08-inventario) | CLI de entrenamiento; GET /inventory/plan o CLI | LightGBM global directo multihorizonte | No participa en forecast ni planificación | No participa; sí en Quiebre |
| [09 · Asistente de consulta](#09-asistente) | POST /chat con pregunta e historial | MiniLM local opcional para embeddings de políticas | FAST_MODEL clasifica; CHAT_MODEL responde | No participa |
| [10 · Precios: módulo autónomo](#10-precios-independiente) | Invocación explícita de la fachada PricesModule | Regresión log-log con efectos fijos y prior | Analista y Estratega opcionales; respaldo de plantillas | No implementado: decider=None |

## Por qué esta separación mejora la eficiencia

**Costos.** El barrido de datos, las reglas y los controles de consulta directa corren sin un LLM. El triage envía a análisis automático los expedientes nuevos de Bandeja, no cada fila ni todos los avisos del Digest. La deduplicación y la ejecución idempotente evitan repetir casos y artefactos. Los modelos globales comparten aprendizaje entre SKU; pricing e inventario reutilizan artefactos entrenados y no entrenan dentro de una petición. El clasificador del asistente usa `FAST_MODEL`, el análisis de alertas `REASON_MODEL` y el chat/informe `CHAT_MODEL`/`REPORT_MODEL`. Esto asigna capacidad según tarea, aunque chat e informes usan el modelo de mayor costo configurado y la regresión logística se entrena por análisis. JEV concentra la evaluación cerrada en vez de pedir otra redacción extensa al modelo de razonamiento. El ahorro real depende de entradas, salidas, reintentos y respaldos, y debe medirse en el panel de consumo.

**Contexto.** Cada escenario entrega consultas y reglas de su problema con fecha de corte y huella, en vez de enviar todo el dataset al modelo. Churn puede ampliar evidencia dentro de un catálogo cerrado. La memoria aporta hasta cinco precedentes relevantes, sin reentrenar. pgvector, si está activo, prioriza fragmentos de política y conserva todas las reglas obligatorias; no se promete una reducción automática de tokens por usarlo. Datos, políticas y precedentes llegan delimitados como información. El asistente limita a 40 las filas de cada consulta enviadas al modelo, conserva el total real y acota su ciclo de herramientas a seis iteraciones.

**Análisis.** Los cálculos económicos y restricciones provienen de código; el LLM se concentra en interpretación, evidencia faltante y elección entre opciones permitidas. Los verificadores comprueban números y, en el Analista, referencias y entidades. JEV añade un contraste separado de la propuesta y el paquete expone discrepancias. La validación temporal y los baselines de ML distinguen predicción útil de sobreajuste. Esto aumenta trazabilidad y reproducibilidad, pero una cifra verificada no prueba causalidad, una probabilidad de JEV no garantiza éxito y el resultado observado no demuestra el efecto de la acción.

**Cómo comprobarlo.** Comparar alternativas de arquitectura sobre el mismo corte y los mismos casos, con igual criterio de calidad: costo total de IA por expediente útil, latencia, tokens enviados, respuestas que pasan verificación, trabajo de corrección de gerencia y error temporal de cada predictor. [core/usage.py](../backend/core/usage.py) y [agents/models.py](../backend/agents/models.py) registran consumo estimado; no se confunde esa estimación con la factura del proveedor. Aquí se documenta el flujo, sin ejecutar llamadas de IA ni nuevos entrenamientos.

<a id="00-arquitectura-general"></a>

## 00 · Arquitectura general

Ruta de alertas aprobables. Los servicios predictivos, el asistente y los informes tienen flujos propios.

![00 · Arquitectura general: activadores, datos, reglas, ML, LLM y JEV](00-arquitectura-general.png)

[Abrir SVG ampliable](00-arquitectura-general.svg) · [Abrir PNG](00-arquitectura-general.png)

**Costos.** La detección y el triage se ejecutan sin llamadas generativas. Solo los expedientes que requieren decisión llegan al análisis automático; las consultas de control no disparan agentes. ML usa cómputo local, y JEV evalúa con una salida cerrada. Deduplicación, idempotencia y correcciones acotadas reducen trabajo repetido. El costo final incluye los respaldos y no se deduce solo del número de nodos.

**Contexto.** El registro de escenarios define qué evidencia, políticas y alternativas corresponden a cada alerta. Los modelos reciben datos con corte y huella, y hasta cinco precedentes relevantes. El catálogo es predeterminado; pgvector puede ordenar extractos vigentes y mantiene las reglas obligatorias. Esta selección conserva coherencia entre análisis, restricciones y decisión.

**Análisis.** Python establece hechos numéricos y permisos; los predictores añaden estimaciones, Claude interpreta y JEV contrasta opciones. Los verificadores detectan cifras sin respaldo antes de armar el paquete. La gerencia ve evidencia, hipótesis, incertidumbre y divergencias, y puede decidir sobre una versión auditable.

**Alcance y límites.** El verificador no prueba causalidad y JEV no garantiza el resultado. La regresión logística de cartera aún se reentrena en cada análisis; no debe describirse como artefacto compartido. La detección SQL de cartera no tiene aún la misma huella data_version de los snapshots. El seguimiento automático de resultados no está implementado para todos los módulos.

**Código de referencia:** [core/app.py](../backend/core/app.py), [agents/scenarios.py](../backend/agents/scenarios.py), [agents/graph.py](../backend/agents/graph.py), [agents/jev.py](../backend/agents/jev.py), [agents/memory.py](../backend/agents/memory.py), [lookout/results.py](../backend/lookout/results.py).

<a id="01-churn"></a>

## 01 · Fuga de clientes / churn

Interrupción o deterioro de compras: detección por reglas, investigación con LLM y decisión evaluada por JEV.

![01 · Fuga de clientes / churn: activadores, datos, reglas, ML, LLM y JEV](01-churn.png)

[Abrir SVG ampliable](01-churn.svg) · [Abrir PNG](01-churn.png)

**Costos.** Las métricas de actividad se calculan localmente y el detector decide el triage antes de llamar Claude. La investigación usa como máximo cuatro rondas y evita pedir herramientas ya usadas; las consultas obligatorias de validación se completan por código. No se paga un análisis generativo por cada cliente revisado ni se entrena un clasificador sin etiquetas fiables de salida.

**Contexto.** El investigador elige entre seis herramientas, como cartera, productos habituales, historial, mezcla/migración y precios. El snapshot cachea resultados por consulta. Los límites comerciales se incluyen aunque no los solicite el investigador. La mora conserva su propio expediente, y los precedentes del mismo tipo ayudan a evitar repetir propuestas ya rechazadas.

**Análisis.** El análisis contrasta continuidad total, frecuencia, ticket y mezcla antes de atribuir fuga. El modelo declara la causa como hipótesis o desconocida cuando falta evidencia. Python compone planes con pasos controlados, JEV evalúa su respaldo y el monitor solo resuelve una ejecución cuando hay recompra y la señal se apagó.

**Alcance y límites.** El kit no tiene CRM, motivos de salida ni contrafactual de retención. Exposición histórica no es pérdida confirmada o recuperación garantizada. Una recompra no prueba éxito causal; fuera del dataset no se genera una revisión del monitor.

**Código de referencia:** [lookout/customers.py](../backend/lookout/customers.py), [data/churn.py](../backend/data/churn.py), [agents/research.py](../backend/agents/research.py), [agents/retention.py](../backend/agents/retention.py), [agents/offers.py](../backend/agents/offers.py), [agents/graph.py](../backend/agents/graph.py), [lookout/results.py](../backend/lookout/results.py).

<a id="02-cartera"></a>

## 02 · Mora y cartera

Cuatro disparadores financieros por SQL; regresión logística de apoyo, LLM para análisis y JEV para evaluación.

![02 · Mora y cartera: activadores, datos, reglas, ML, LLM y JEV](02-cartera.png)

[Abrir SVG ampliable](02-cartera.svg) · [Abrir PNG](02-cartera.png)

**Costos.** Los cuatro detectores financieros calculan tendencias, tramos, cupos y concentración en SQL. La supresión y fusión de casos ya cubiertos por una tendencia evitan expedientes redundantes. La regresión logística local evita llamadas generativas para producir un score, pero entrenarla por cada análisis repite trabajo: reutilizar por corte y huella sería una mejora futura, aún no implementada.

**Contexto.** Todos los escenarios de cartera comparten evidencia de tendencia, antigüedad, exposición y riesgo del cliente. Las variables del ML usan solo lo conocido en la fecha de emisión de cada factura y las etiquetas maduras disponibles al corte. El Analista distingue ese score de la detección y no debe citar un modelo ausente.

**Análisis.** La tendencia detectada por mediana, los saldos abiertos y la probabilidad de mora son evidencias diferentes. Python restringe las alternativas al tramo y JEV contrasta el plan. La validación temporal del riesgo y sus contribuciones hacen el score inspeccionable. El monitor exige recuperación y señal apagada, en vez de asumir que aprobar o contactar equivale a cobrar.

**Alcance y límites.** Sin DATABASE_URL no hay detección ni verificación financiera en la API; el CSV solo apoya expedientes existentes. El ML y parte del seguimiento presuponen pagos completos. Falta data_version en alertas SQL. El modo pgvector no mapea todavía overdue_receivables, over_credit_limit ni receivables_concentration: para cobertura completa se conserva el modo catálogo.

**Código de referencia:** [lookout/arrears.py](../backend/lookout/arrears.py), [lookout/receivables.py](../backend/lookout/receivables.py), [agents/queries.py](../backend/agents/queries.py), [agents/arrears_risk.py](../backend/agents/arrears_risk.py), [agents/actions.py](../backend/agents/actions.py), [agents/scenarios.py](../backend/agents/scenarios.py), [agents/policy_retrieval.py](../backend/agents/policy_retrieval.py), [lookout/results.py](../backend/lookout/results.py).

<a id="03-descuentos"></a>

## 03 · Control de descuentos

Semana cerrada → PASA / NO PASA por política → análisis de beneficio → medidas obligatorias y aprobación.

![03 · Control de descuentos: activadores, datos, reglas, ML, LLM y JEV](03-descuentos.png)

[Abrir SVG ampliable](03-descuentos.svg) · [Abrir PNG](03-descuentos.png)

**Costos.** Un cumplimiento porcentual conocido se resuelve con aritmética y catálogo de política. El detector registra tanto vendedores conformes como incumplidores, pero solo los expedientes de Bandeja pasan a los agentes. El registro de semanas procesadas evita repetir el control y las llamadas por una simple relectura.

**Contexto.** La evidencia compara la racha actual con semanas anteriores y vendedores de la misma región. Incluye el precio compartido de un SKU entre vendedores, para distinguir una posible carga errónea de una práctica individual. Los topes y la vigencia permanecen presentes al redactar y evaluar.

**Análisis.** El cálculo de alternativas no lee la clasificación de beneficio del Analista. Por eso la redacción no puede eliminar obligaciones, aun cuando detecte crecimiento de ventas. El verificador revisa la justificación y JEV evalúa el plan, dejando al humano la decisión con cumplimiento y contexto separados.

**Alcance y límites.** Comparar con pares no demuestra que el descuento causó crecimiento. No se detecta fraccionamiento de pedidos y no se registran autorizaciones escritas de Gerencia General. Bajo costo con descuento permitido se informa, sin reprobar por ello al vendedor; genera además el aviso de ventas bajo costo.

**Código de referencia:** [data/discounts.py](../backend/data/discounts.py), [lookout/discounts.py](../backend/lookout/discounts.py), [agents/discounts.py](../backend/agents/discounts.py), [agents/roles.py](../backend/agents/roles.py), [agents/scenarios.py](../backend/agents/scenarios.py), [agents/graph.py](../backend/agents/graph.py).

<a id="04-ventas-bajo-costo"></a>

## 04 · Ventas bajo costo

Aviso inmediato con plantilla; redacción opcional con Claude y acuse del gerente. No pasa por JEV.

![04 · Ventas bajo costo: activadores, datos, reglas, ML, LLM y JEV](04-ventas-bajo-costo.png)

[Abrir SVG ampliable](04-ventas-bajo-costo.svg) · [Abrir PNG](04-ventas-bajo-costo.png)

**Costos.** La pérdida, gravedad y aporte se calculan en Python, y el resumen está disponible antes de encolar una redacción. No se ejecutan Analista, Estratega ni JEV para un aviso que no requiere escoger alternativas. La deduplicación de evidencia evita reencolar por las mismas ventas. La redacción usa REPORT_MODEL, el modelo de mayor costo configurado: puede medirse si aporta suficiente valor sobre la plantilla.

**Contexto.** El contexto incluye las cifras calculadas de pérdida, aporte de 30 días, productos y causa posible; no expone filas de importes de otros vendedores al redactar. El titular mantiene vendedor, fecha y pérdida determinados por código. La revisión usa la versión del informe consultado.

**Análisis.** El sistema separa pérdida realizada de montos históricos en riesgo. Claude aporta lectura de negocio, y el control numérico valida su texto sin asumir responsabilidad personal del vendedor. El gerente revisa evidencia; ninguna redacción dispara una sanción o acción externa, y las respuestas atrasadas no reemplazan un informe más reciente.

**Alcance y límites.** El endpoint lee la fuente al reloj simulado; no recibe ni inserta una venta. Para avisos de un ERP habría que integrar el evento confirmado. Las notificaciones son internas a Centinela y el acuse no recupera dinero ni ejecuta medidas.

**Código de referencia:** [data/below_cost.py](../backend/data/below_cost.py), [lookout/below_cost.py](../backend/lookout/below_cost.py), [agents/report.py](../backend/agents/report.py), [core/app.py](../backend/core/app.py), [core/jobs.py](../backend/core/jobs.py).

<a id="05-margen"></a>

## 05 · Erosión del margen

Incluye precio fuera de lista: reglas contables y piso de margen; CatBoost opcional como contraste de demanda.

![05 · Erosión del margen: activadores, datos, reglas, ML, LLM y JEV](05-margen.png)

[Abrir SVG ampliable](05-margen.svg) · [Abrir PNG](05-margen.png)

**Costos.** El detector y la descomposición contable responden a reglas y aritmética conocidas. El módulo reutiliza CatBoost de pricing solo como anexo en los casos de alza, en lugar de duplicar entrenamiento. La falta del artefacto no bloquea la propuesta determinista, y el LLM trabaja sobre la explicación del expediente.

**Contexto.** Las consultas se seleccionan según la causa del episodio, y la descomposición cuadra la variación de margen. El contexto incluye revisión pendiente, días hábiles y reglas de margen. Los precios fuera de lista pueden enlazarse con descuentos del vendedor sin duplicar sus medidas en este expediente.

**Análisis.** Python calcula opciones que cumplen el margen mínimo y un puente exacto; Claude explica los componentes y supuestos. La demanda del anexo es un contraste condicional, no elasticidad causal. JEV revisa el respaldo y la política del plan. Así la gerencia distingue recuperar el piso obligatorio de recuperar toda la ganancia histórica.

**Alcance y límites.** El kit no identifica la reacción causal de demanda al precio. Elasticidades de sensibilidad son supuestos. Una diferencia contable explicada no prueba toda causa comercial. No se publican listas ni se ejecutan modificaciones en la fuente.

**Código de referencia:** [data/margin.py](../backend/data/margin.py), [lookout/margin.py](../backend/lookout/margin.py), [agents/margin.py](../backend/agents/margin.py), [pricing/service.py](../backend/pricing/service.py), [agents/scenarios.py](../backend/agents/scenarios.py), [agents/graph.py](../backend/agents/graph.py).

<a id="06-quiebre-stock"></a>

## 06 · Quiebre de stock

LightGBM pronostica demanda; Python proyecta disponibilidad y opciones; JEV evalúa peligro y proveedores.

![06 · Quiebre de stock: activadores, datos, reglas, ML, LLM y JEV](06-quiebre-stock.png)

[Abrir SVG ampliable](06-quiebre-stock.svg) · [Abrir PNG](06-quiebre-stock.png)

**Costos.** La proyección reutiliza el predictor y las reglas de cobertura existentes, sin entrenar un modelo por alerta o preguntar diariamente al LLM cuánto stock queda. El triage conserva como Digest incumplimientos que ya cubre una llegada y otros avisos sin una decisión útil. JEV concentra la evaluación de peligro y de cada alternativa en el nodo decisor.

**Contexto.** La evidencia combina demanda del modelo compatible con el corte, stock disponible y llegadas fiables. Las opciones se calculan sobre la misma proyección, con historial del proveedor y advertencias si el costo se infiere de otros productos. JEV recibe ese contexto calculado para evaluar las preguntas propias de quiebre.

**Análisis.** Python distingue estar bajo la cobertura mínima de quedarse sin stock antes de una entrega; además determina si existe una opción que evita o acorta el quiebre. Claude explica costos y consecuencias, y JEV añade juicios de peligro/éxito/riesgo. La gerencia ve una discrepancia si el evaluador no confirma el peligro señalado por la regla.

**Alcance y límites.** Probabilidades JEV no calibradas y costos alternos no cotizados. La demanda diaria se deriva del plan mensual y presupone distribución uniforme. Sin modelo se identifica el promedio de 30 días como respaldo; sin fuente de inventario no se inventa control.

**Código de referencia:** [data/stockout.py](../backend/data/stockout.py), [lookout/stockout.py](../backend/lookout/stockout.py), [inventory/service.py](../backend/inventory/service.py), [agents/stockout.py](../backend/agents/stockout.py), [agents/graph.py](../backend/agents/graph.py), [agents/jev.py](../backend/agents/jev.py).

<a id="07-pricing"></a>

## 07 · Simulador de pricing

Dos entradas: entrenamiento explícito fuera de la petición y simulación a demanda con artefacto CatBoost.

![07 · Simulador de pricing: activadores, datos, reglas, ML, LLM y JEV](07-pricing.png)

[Abrir SVG ampliable](07-pricing.svg) · [Abrir PNG](07-pricing.png)

**Costos.** Un artefacto global aprovecha datos de los SKU con poca variación propia y evita mantener un modelo por producto. La grilla y las restricciones se calculan localmente. Cada simulación carga un modelo compatible, sin pagar tokens ni iniciar entrenamiento; el costo es cómputo de inferencia y preparación de datos.

**Contexto.** El panel al corte usa lista y mezcla de descuentos previos para el precio esperado, evitando leer el precio de la transacción del mismo día como si se conociera de antemano. Se censuran los días sin stock o sin dato, y el servicio selecciona un artefacto entrenado hasta la fecha solicitada. La simulación mantiene el contexto comercial congelado.

**Análisis.** La validación temporal compara el nivel pronosticado con un baseline. El optimizador aplica margen mínimo por código y distingue no cumplirlo de no mantener la ganancia histórica. Fuera del soporte observado, expone elasticidad y peso de datos; la confianza baja comunica que la recomendación depende de supuestos, sin fingir una respuesta causal aprendida.

**Alcance y límites.** La demanda del kit no identifica elasticidad causal; el supuesto fuera de rango puede determinar VIABLE/INVIABLE. La ganancia es potencial y no está limitada por el stock actual. La confianza es heurística, no probabilidad de éxito. Los subcomandos actuales de tools.pricing son train y simulate.

**Código de referencia:** [tools/pricing.py](../backend/tools/pricing.py), [pricing/data.py](../backend/pricing/data.py), [pricing/model.py](../backend/pricing/model.py), [pricing/optimizer.py](../backend/pricing/optimizer.py), [pricing/service.py](../backend/pricing/service.py), [core/app.py](../backend/core/app.py), [agents/margin.py](../backend/agents/margin.py).

<a id="08-inventario"></a>

## 08 · Pronóstico de inventario

Entrenamiento LightGBM por CLI; plan de compras a petición. El riesgo de proveedores se evalúa en Quiebre.

![08 · Pronóstico de inventario: activadores, datos, reglas, ML, LLM y JEV](08-inventario.png)

[Abrir SVG ampliable](08-inventario.svg) · [Abrir PNG](08-inventario.png)

**Costos.** El entrenamiento se separa del servicio y guarda un artefacto auditable. Un modelo global directo comparte señales entre combinaciones SKU/bodega y horizontes. La planificación convierte predicciones en cantidades con aritmética, y Quiebre reutiliza la demanda sin entrenar otro predictor. El respaldo de historia corta es local y explícito.

**Contexto.** Las ventanas y el ABC histórico se construyen con información disponible al origen. La demanda futura y sus etiquetas se usan solamente en entrenamiento/validación con periodos completos. OC abiertas y stock alimentan la planificación posterior, con fechas conocidas al corte; el modelo no usa riesgo de proveedor ni estado final futuro.

**Análisis.** La validación temporal purga etiquetas que se solapan con prueba y reporta desempeño por corte y horizonte. El balance arrastra stock final proyectado y asigna cada OC a su periodo. La compra adicional y el aumento de una OC no se cuentan dos veces. Los avisos explican cuándo la recomendación mensual no cubre un hueco diario antes de la primera entrega.

**Alcance y límites.** El balance es mensual y usa demanda diaria uniforme; no optimiza capacidad, lotes, caducidad, contratos ni costos logísticos. El baseline de historia corta no sustituye un artefacto inexistente. La extensión dias_adicionales existe, pero la API no la alimenta con JEV; no se dibuja como integración activa.

**Código de referencia:** [tools/inventory.py](../backend/tools/inventory.py), [inventory/features.py](../backend/inventory/features.py), [inventory/model.py](../backend/inventory/model.py), [inventory/planning.py](../backend/inventory/planning.py), [inventory/service.py](../backend/inventory/service.py), [core/inventory.py](../backend/core/inventory.py), [lookout/stockout.py](../backend/lookout/stockout.py).

<a id="09-asistente"></a>

## 09 · Asistente de consulta

Clasificación rápida, herramientas de solo lectura, recuperación de políticas y respuesta verificada. Sin JEV.

![09 · Asistente de consulta: activadores, datos, reglas, ML, LLM y JEV](09-asistente.png)

[Abrir SVG ampliable](09-asistente.svg) · [Abrir PNG](09-asistente.png)

**Costos.** El clasificador rápido evita usar el modelo principal para temas fuera del negocio. El asistente selecciona herramientas, limita el ciclo a seis iteraciones y manda como máximo 40 filas de cada consulta al modelo. Las llamadas con herramientas solicitan caché ephemeral. CHAT_MODEL usa el alias de REPORT_MODEL, el modelo de mayor costo configurado; el costo debe medirse y no se presenta como el chat más barato posible.

**Contexto.** Las herramientas reúnen evidencia bajo demanda y conservan los anexos completos aunque el contexto de filas se limite. La búsqueda usa catálogo o embeddings locales según configuración y falla de forma recuperable a búsqueda textual en los casos previstos. Código y sección permiten citar la política. El historial enviado se conserva; no hay un resumen automático que garantice ahorro en conversaciones largas.

**Análisis.** El modelo interpreta la pregunta y los resultados, pero no recibe SQL libre ni autoridad de escritura. El verificador comprueba respaldo numérico y solicita una corrección dentro del presupuesto de iteraciones. A diferencia del grafo de decisiones, el chat puede devolver una respuesta con advertencia si persisten cifras sin verificar, lo que permite al usuario valorar sus límites.

**Alcance y límites.** La revisión numérica del asistente es menos estricta que la del Analista de alertas y no prueba causalidad. Limitar filas puede omitir detalle relevante; el total real se conserva y los anexos están disponibles. El historial puede crecer y consumir contexto. Sin IA se ofrece la consulta más cercana del catálogo, no una respuesta generativa equivalente.

**Código de referencia:** [core/support.py](../backend/core/support.py), [agents/assistant.py](../backend/agents/assistant.py), [agents/chat.py](../backend/agents/chat.py), [agents/models.py](../backend/agents/models.py), [knowledge/embeddings.py](../backend/knowledge/embeddings.py), [knowledge/vector.py](../backend/knowledge/vector.py).

<a id="10-precios-independiente"></a>

## 10 · Precios: módulo autónomo

backend/prices conserva un flujo propio. No está conectado al barrido de core/app.py y no implementa decisor JEV.

![10 · Precios: módulo autónomo: activadores, datos, reglas, ML, LLM y JEV](10-precios-independiente.png)

[Abrir SVG ampliable](10-precios-independiente.svg) · [Abrir PNG](10-precios-independiente.png)

**Costos.** La fachada separa la detección y el cálculo económico de la redacción. Analista y Estratega son opcionales, con plantillas de respaldo que conservan datos y opciones cuando falta la clave o falla la verificación. El modelo estadístico por línea evita llamadas generativas para estimar elasticidad y la ruta de regeneración puede recalcular estrategia sin repetir todo el análisis.

**Contexto.** Su grafo reúne evidencia y reglas del tipo, con corte y huellas. Las opciones provienen de la regresión, demanda base y restricciones configuradas en este módulo. Al mostrarlo por separado se conserva la distinción entre la implementación autónoma y los escenarios que core/app.py usa actualmente.

**Análisis.** La regresión log-log usa efectos fijos, error robusto HC1, variación mínima y validación temporal contra una versión sin precio. Si los datos no aportan, domina el prior. Las opciones incluyen sensibilidad a la elasticidad, y el verificador puede sustituir textos sin respaldo por plantillas. Esto no equivale a una elasticidad causal validada.

**Alcance y límites.** No está integrado al barrido activo ni al decisor común; su README enumera integración pendiente. No se presenta como una segunda ruta de producción funcionando en paralelo. El kit sintético no contiene respuesta de cantidades al precio; el prior es un supuesto.

**Código de referencia:** [prices/service.py](../backend/prices/service.py), [prices/detectors.py](../backend/prices/detectors.py), [prices/graph.py](../backend/prices/graph.py), [prices/model.py](../backend/prices/model.py), [prices/actions.py](../backend/prices/actions.py), [prices/agents.py](../backend/prices/agents.py), [prices/executor.py](../backend/prices/executor.py), [core/app.py](../backend/core/app.py).

## Regenerar o ajustar las imágenes

Edita [flujos.json](flujos.json), que declara los pasos, dependencias, fuentes y explicaciones, y ejecuta desde la raíz:

```powershell
& backend/.venv/Scripts/python.exe Diagrams/generar.py
```

En Linux/macOS: `python Diagrams/generar.py`. El generador requiere Pillow y una fuente Segoe UI o DejaVu Sans; genera SVG y PNG con el mismo contenido, verifica que los textos quepan y valida los enlaces a código. No modifica archivos de aplicación ni usa el kit, credenciales, APIs, entrenamiento o facturación. Cada SVG incluye título y descripción accesibles. Las imágenes y este README se pueden leer sin ejecutar el generador.

Al cambiar la arquitectura, actualiza los pasos, el corte de revisión del generador y las explicaciones junto con el código. Los diagramas documentan lo implementado; las extensiones propuestas deben identificarse como pendientes.
