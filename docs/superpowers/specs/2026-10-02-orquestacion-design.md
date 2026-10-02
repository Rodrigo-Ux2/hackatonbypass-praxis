# Orquestación de agentes · diseño

Fecha: 2026-10-02 · Estado: para revisión · Responsable: Backend agentes
Contexto: `docs/plan-implementacion.md` (secciones 6 y 7) y `diagrama_mvp.mmd`.

## 1. Objetivo

Construir el orquestador que convierte una alerta del Vigía en un Decision Package verificado y espera la decisión humana antes de ejecutar nada. La primera iteración cubre un escenario completo, mora creciente (cliente C0496 en el dataset oficial), con llamadas reales a Claude; el diseño deja listo el patrón para que los demás escenarios se agreguen sin tocar el grafo.

**Éxito de esta iteración**

- Una alerta `mora_creciente` en estado `nueva` llega a `propuesta` con un Decision Package que cumple el contrato y cuyas cifras están todas verificadas contra consultas registradas.
- Desde el dashboard se aprueba o rechaza; aprobar ejecuta la acción en sandbox y deja el rastro en la bitácora; rechazar guarda el motivo y lo usa el siguiente análisis del mismo caso.
- Las pruebas automáticas corren sin red ni costo de modelos.

## 2. Alcance

**Dentro**: el grafo completo, las consultas con nombre de mora, el catálogo de acciones de mora, extractos de FIN-POL-004, verificador de cifras, decisor con modelo de respaldo, pausa y reanudación, guardrails, Ejecutor sandbox, memoria de rechazos, endpoint para disparar el análisis, botón mínimo y pasos en vivo en el Detalle.

**Fuera (y quién lo retoma)**

- Los otros cuatro escenarios anunciados y los detectores de política: Datos y Negocio/PM, usando el registro de escenarios (sección 9).
- Adaptador de Jev: Backend agentes, cuando exista acceso y documentación de su API.
- RAG con pgvector en lugar de extractos estáticos: Backend agentes.
- Persistencia en Postgres del estado del grafo, alertas y bitácora; trazas en Langfuse: Plataforma.
- Verificación de resultado al avanzar el reloj: espera al Vigía.
- Pulido visual del botón y de la línea de pasos: Frontend.

## 3. Decisiones

- **LangGraph para estado, pausa y reanudación; SDK oficial de Anthropic para los agentes.** El reto recomienda LangGraph y el jurado espera ver la pausa para aprobación. Las llamadas a Claude van directo con el SDK y salida estructurada validada con modelos Pydantic, no con envoltorios de terceros, para controlar esquemas, rechazos y reintentos.
- **Evidencia primero, con consultas con nombre.** El modelo nunca elige qué consultar en el flujo de alertas; recibe evidencia ya ejecutada. Así cada cifra queda ligada a una consulta revisada y el verificador sabe contra qué comparar.
- **La fecha de corte entra como parámetro de cada consulta.** No se depende de que `fecha_corte()` ya lea el reloj simulado: las cifras son correctas para cualquier día desde ya, y siguen siéndolo cuando Datos parche la capa semántica.
- **Vistas mínimas para el rol de solo lectura.** Se agregan `v_facturas`, `v_pagos` y `v_clientes_credito`. La última no incluye nombres, de modo que ningún nombre de cliente llega al modelo (Ley 1581) sin necesidad de enmascarar después.
- **Python decide lo permitido y calcula montos; el modelo solo ordena y redacta.** El Estratega elige la acción recomendada dentro de una enumeración limitada a las acciones que la política permite para el tramo de mora; las descripciones de las acciones salen del catálogo.
- **El decisor es una interfaz.** En esta iteración responde Claude Haiku 4.5 con salida estructurada; la probabilidad que declara no está calibrada y el paquete lo deja explícito (`proveedor: alternativa`). Jev se conecta detrás de la misma interfaz.
- **Modelos según el plan acordado.** Claude Sonnet 5.5 para Analista y Estratega, Claude Haiku 4.5 para el decisor de respaldo; respaldo del servidor activado para rechazos de seguridad.
- **Estado del grafo y almacén en memoria, cada uno detrás de una función.** Se reinician juntos al reiniciar la API, lo que los mantiene coherentes hasta que Plataforma los lleve a Postgres.

## 4. Componentes

| Pieza | Ruta | Responsabilidad |
|---|---|---|
| Vistas para agentes | `infra/db/02_vistas_agentes.sql` | Facturas, pagos y condiciones de crédito por cliente sin nombres; permiso de lectura para `centinela_ro` |
| Consultas con nombre | `backend/agentes/consultas.py` | `tendencia_dias_pago`, `antiguedad_cartera`, `exposicion_cliente`; SQL parametrizado; devuelven Consulta registrada con huella del SQL |
| Políticas | `backend/agentes/politicas.py` | Extractos de FIN-POL-004 secciones 2 a 6 como datos delimitados; marca heurística de textos con instrucciones |
| Acciones | `backend/agentes/acciones.py` | Acciones permitidas por tramo de mora (FIN-POL-004 sección 4), responsable, fórmula de impacto |
| Verificador | `backend/agentes/verificador.py` | Extrae cifras en formato colombiano y comprueba que existan en las consultas citadas |
| Modelos | `backend/agentes/modelos.py` | Punto único de llamada a Claude: esquema Pydantic, rechazos, respaldo, cliente inyectable, registro de tokens y costo |
| Decisor | `backend/agentes/decisor.py` | Preguntas tipadas y su respuesta; implementación con Claude Haiku 4.5 |
| Escenarios | `backend/agentes/escenarios.py` | Registro tipo de alerta → consultas, acciones, políticas y contexto del prompt |
| Grafo | `backend/agentes/grafo.py` | Nodos, aristas condicionales, pausa, reanudación |
| Ejecutor | `backend/agentes/ejecutor.py` | Guardrails e idempotencia; acciones sandbox: correo de cobro en borrador, tarea, condición de contado |
| API | `backend/plataforma/app.py` | Nuevo `POST /alertas/{id}/analizar`; la decisión reanuda el grafo; eventos `paso_agente` |
| Interfaz | `frontend/src/componentes/` | Botón "Analizar con agentes" y lista de pasos en vivo en el Detalle |

Dependencias nuevas del backend: `langgraph`, `anthropic`, `psycopg`. Sus versiones se fijan en el lockfile y cada API se verifica contra la versión instalada antes de usarla.

## 5. Estado del grafo

Un estado por alerta, identificado por el `alert_id`. Contiene: la alerta y su fecha de corte; las consultas registradas indexadas por `query_id`; el análisis (causa, hallazgos con valores citados y su consulta, qué pasó, riesgos); las alternativas calculadas en Python; la redacción del Estratega (resumen, acción recomendada, justificación); la respuesta del decisor; contadores de intentos y la lista de cifras que no pasaron la verificación; la decisión humana al reanudar; y el resultado de la ejecución.

## 6. Flujo

1. **Disparo.** `POST /alertas/{id}/analizar` acepta solo alertas `nueva` de tipo registrado (en esta iteración, `mora_creciente`). Pasa la alerta a `en_analisis`, inicia el grafo en segundo plano y responde de inmediato. Cada nodo emite `paso_agente` con inicio, fin o error y su duración.
2. **Evidencia.** Ejecuta las consultas del escenario con la entidad y la fecha simulada de la alerta y las guarda en el almacén para que el Detalle las muestre como anexos.
3. **Analista.** Recibe métricas, tablas de evidencia con sus identificadores y extractos de política delimitados como datos, más los motivos de rechazos previos del mismo tipo y entidad. Devuelve el análisis estructurado.
4. **Verificación del análisis.** Cada valor citado en un hallazgo debe existir en la consulta citada; cada cifra del texto libre debe existir en alguna consulta. Si falla, un reintento con la lista de errores agregada como mensaje nuevo (nunca se edita el historial). Si vuelve a fallar, la alerta pasa a `evidencia_insuficiente` y el grafo termina.
5. **Estratega.** Python determina el tramo por la factura más atrasada, las acciones permitidas, su responsable y su impacto. Claude elige la acción recomendada dentro de esa lista y redacta resumen y justificación. Pasa por la misma verificación con un reintento.
6. **Decisor.** Responde acción recomendada, cumplimiento de política, suficiencia de evidencia, urgencia y, por extracto, si contiene instrucciones. Hay discrepancia si su acción difiere de la del Estratega o su probabilidad es menor a 0,7.
7. **Paquete.** Se arma y valida el Decision Package contra el contrato, se guarda y la alerta pasa a `propuesta`. La bitácora registra modelos, tokens y costo.
8. **Pausa.** El grafo se detiene hasta la decisión humana.
9. **Reanudación.** `POST /alertas/{id}/decision` valida como hoy y reanuda el grafo. Rechazar guarda el motivo en la memoria de decisiones y termina. Aprobar o editar pasa por guardrails y el Ejecutor sandbox; la alerta queda `ejecutada` y el resultado en la bitácora.

## 7. Manejo de errores

| Situación | Comportamiento |
|---|---|
| No hay clave de Claude configurada | `POST /analizar` responde 503 `sin_credenciales` sin iniciar nada |
| Base de datos caída o consulta fallida | La alerta pasa a `error` con código `datos_no_disponibles` |
| Límite de uso, error del servidor o de red | Reintentos del SDK; si persiste, `error` con `modelo_no_disponible` |
| Rechazo del modelo | Respaldo del servidor; si persiste, `error` con `rechazo_del_modelo` y su categoría |
| Respuesta cortada o que no cumple el esquema | Cuenta como falla de verificación: un reintento, luego `evidencia_insuficiente` |
| Cifras que no se verifican dos veces | `evidencia_insuficiente`, respuesta válida según el reto |
| Falla del decisor | El paquete sale sin decisor y la confianza global baja un nivel |
| Acción editada que los guardrails no permiten | 409 `accion_no_permitida`; la alerta vuelve a `propuesta` |
| Análisis o aprobación repetidos | 409 por transición inválida; el Ejecutor es idempotente por alerta y acción |

Toda falla deja estado del contrato, evento `paso_agente` de error y entrada en la bitácora. Nunca se traga una excepción en silencio.

## 8. Pruebas

- **Unitarias**: verificador (formato colombiano, tolerancia de redondeo, citas equivocadas), catálogo de acciones (fronteras de tramo 15/16, 30/31 y 60/61 y montos), marca de instrucciones en políticas.
- **Integración con base de datos** (se omiten si Postgres no está arriba): las consultas devuelven para C0496 lo ya verificado (34 días de vencimiento máximo, 14,1% del vencido total, tendencia de 30 a 65,9 días) y con corte 2026-06-30 no incluyen pagos posteriores.
- **Grafo con cliente falso de Claude**: camino feliz hasta `propuesta` con paquete válido; falla y éxito de verificación; doble falla hasta `evidencia_insuficiente`; rechazo del modelo hasta `error`; aprobar hasta `ejecutada` con acción sandbox y bitácora; rechazar guarda el motivo y el análisis siguiente lo recibe; política con instrucciones queda marcada y el grafo igual se detiene ante el humano.
- **Extremo a extremo real**: script `backend/herramientas/probar_analisis.py`, ejecutado una vez con la clave del equipo después de aprobar el costo estimado.

Ninguna prueba automática llama a un modelo real.

## 9. Bases para el resto del equipo

El grafo no conoce la mora: trabaja con el registro de escenarios. Agregar un escenario es registrar sus consultas, acciones, extractos de política y contexto del prompt, sin tocar nodos ni aristas. `docs/` incluirá una guía paso a paso.

| Rol | Recibe | Sigue con |
|---|---|---|
| Datos | Patrón de consultas con nombre, tres vistas base, corte como parámetro | Consultas de los otros escenarios; el Vigía llama a `POST /analizar` al crear alertas |
| Negocio / PM | Catálogo de acciones y extractos de política como datos editables; casos de prueba de mora en el formato de la plantilla del kit | Acciones, fórmulas y casos de los demás escenarios |
| Backend agentes | Grafo completo, punto único de llamada a Claude, interfaz del decisor | Adaptador de Jev, RAG con pgvector, más escenarios |
| Plataforma | Estado del grafo y almacén detrás de una función cada uno; tokens y costo medidos en un solo lugar | Persistencia en Postgres, Langfuse |
| Frontend | Eventos `paso_agente`, endpoint de análisis, botón y pasos mínimos | Pulido visual |

## 10. Cambios a contratos

- **API**: nuevo `POST /alertas/{id}/analizar` (respuesta 202 con el estado de la alerta; 409 si no está en `nueva` o su tipo no está registrado; 503 sin credenciales). Cambio compatible.
- **Alerta**: nueva transición `error → en_analisis` para reintentar, como ya dice el plan. Cambio compatible; se actualiza la sección 6.1 del plan.
- Ningún campo existente cambia.

## 11. Riesgos

- **Costo y latencia de los modelos en la demo**: el análisis corre en segundo plano y el Detalle muestra los pasos; se mide el costo por alerta en el primer recorrido real.
- **Probabilidades del decisor de respaldo no calibradas**: se etiquetan como tales y nunca deciden solas.
- **Extractos de política estáticos**: suficientes para mora; el RAG llega antes de cubrir más escenarios.
