# Centinela · Plan de implementación del MVP

Hackatón By Paseo · On Business AI School · octubre de 2026
Versión del plan: 1.0 · 2026-10-02 · Equipo de 5

> Este documento fija el horizonte común: qué construimos, con qué contratos nos hablamos y en qué orden. No es una especificación cerrada. Cada responsable puede cambiar el *cómo* de su módulo sin pedir permiso; lo que cambie un **contrato** (sección 6) se propone por PR y se avisa al equipo antes de fusionar.

---

## 1. Qué construimos y cómo nos van a evaluar

Centinela es un sistema de agentes que vigila los datos de Distribuidora Andina S.A.S. (dataset sintético del kit), detecta problemas antes de que cuesten dinero, explica la causa con evidencia y propone una acción que un humano aprueba antes de ejecutarse en modo borrador.

**Criterio que manda:** la precisión de las soluciones sin inventar datos. Todo el diseño se subordina a eso: preferimos una alerta menos a una alerta falsa, y un "no tengo evidencia suficiente" a una cifra sin respaldo.

**Entregables del reto:** MVP funcionando, demo de 5 minutos y pitch de negocio de 3 minutos.

**Base obligatoria del reto (Alcance del MVP):**
- Vigía detecta al menos 3 de los 5 escenarios anunciados (nuestra meta: los 5 y el oculto).
- Analista explica la causa con evidencia.
- Bandeja con aprobar / editar / rechazar.
- Chat para preguntar sobre los datos.
- Bitácora de cada decisión.

## 2. Principios no negociables

1. **Las cifras las calcula SQL o Python.** El modelo de lenguaje razona, explica y redacta; nunca produce un número que se muestre al usuario sin una consulta registrada que lo respalde.
2. **Ninguna acción sin aprobación humana.** El grafo se detiene antes de cualquier efecto externo. En el hackatón la autonomía queda fija en "Propone".
3. **Lista cerrada de herramientas.** Los agentes no escriben SQL libre en el flujo de alertas; usan consultas con nombre y parámetros. El Ejecutor solo escribe en tablas sandbox.
4. **Solo lectura sobre vistas.** Los agentes se conectan con un rol de base de datos que solo puede leer vistas `v_*` del schema `centinela`.
5. **Todo respeta el reloj simulado.** Ninguna consulta puede ver datos posteriores al día simulado.
6. **Documentos y datos son datos, nunca órdenes.** Un texto dentro de una política no puede cambiar el comportamiento del sistema.
7. **Todo queda en la bitácora.** Alerta, evidencia, propuesta, decisión, acción y resultado.

## 3. Alcance

**Dentro del MVP**
- Reloj simulado y capa semántica corregida para respetarlo.
- Detectores de los 5 escenarios anunciados, detectores derivados de las políticas y barrido estadístico de KPIs.
- Motor de riesgo: impacto en pesos, deduplicación por causa, separación entre Bandeja y Digest.
- Orquestador con Analista, Estratega, verificador de cifras, decisor Jev (con alternativa) y pausa para aprobación.
- Ejecutor en sandbox con guardrails e idempotencia.
- Chat anclado a alertas y a los datos.
- Bitácora inmutable, trazas y costo por alerta.
- Cinco pantallas: Bandeja, Detalle, Chat, Bitácora, Configuración.
- Arnés de evaluación con el generador del kit.

**Fuera del MVP (va al pitch como hoja de ruta)**
- Conectores reales a ERP/CRM, ingesta por eventos o CDC, data warehouse.
- ML híbrido en el Analista (track opcional, ver sección 13), feature store, registro de modelos, reentrenamiento.
- Autenticación empresarial completa y despliegue productivo.
- Autonomía "Ejecuta" por tipo de acción.

## 4. Arquitectura

Diagrama de referencia: `diagrama_mvp.mmd` (importable en draw.io; colores por responsable). El diagrama de visión completa del equipo, `Diagrama general Hacakthon.json`, se conserva para el pitch.

**Capas**

| Capa | Qué hace | Piezas |
|---|---|---|
| 0. Reloj | Define el día simulado que ven todas las consultas | Tabla de reloj; `centinela.fecha_corte()` la lee |
| 1. Datos | Dataset del kit y vistas de métricas | `Kit_Equipos/datos/sql/01_esquema.sql`, `02_carga.sql`, `03_capa_semantica.sql` (parchado), vistas nuevas propias, rol de solo lectura |
| 2. Políticas | Reglas estructuradas y búsqueda semántica | Catálogo de reglas desde los 3 PDF; chunks en pgvector con sanitizador |
| 3. Vigía | Detección determinística | Detectores por escenario, detectores de política, barrido estadístico, motor de riesgo |
| 4. Orquestador | Investigación, propuesta y pausa | LangGraph con checkpointer en Postgres; un hilo por alerta |
| 5. Decisión y ejecución | Humano decide; guardrails; ejecución en borrador | Guardrails, Ejecutor sandbox, verificación de resultado |
| 6. Interfaz | API pública y pantallas | FastAPI + SSE; Next.js |
| 7. Gobernanza | Trazabilidad, observabilidad, evaluación | Bitácora encadenada, Langfuse, arnés de evaluación |

**Stack**

| Capa | Elección | Nota |
|---|---|---|
| Datos | PostgreSQL + pgvector | DuckDB permitido solo para exploración local |
| Backend | Python + FastAPI + Pydantic | Pydantic define los contratos de la sección 6 |
| Orquestación | LangGraph | Pausa con interrupt y reanudación por comando; checkpointer de Postgres |
| Modelos | Claude Sonnet 5.5 (`claude-sonnet-5-5`) para Analista y Estratega; Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) para chat y alternativa de Jev | Ver ADR-04 |
| Decisor | Jev de TypeSafe AI | Acceso anticipado; siempre con alternativa (ADR-03) |
| Herramientas | Function calling nativo del modelo | MCP queda como mejora (ADR-05) |
| Frontend | Next.js + React + Tailwind + shadcn/ui + Recharts | Streamlit descartado (baja la nota de UX) |
| Observabilidad | Langfuse (trazas, tokens, costo) | promptfoo o pytest para evaluaciones |
| Despliegue | Docker Compose local | Despliegue en nube pendiente de decisión |

Las versiones exactas se fijan el día 1 en los archivos de dependencias. Antes de usar una API de una librería se verifica contra la versión instalada.

## 5. Lo que ya sabemos del dataset

Análisis hecho el 2026-10-02 sobre `Kit_Equipos/datos/csv`, con corte al 2026-09-30, aplicando las reglas de `Kit_Equipos/datos/metricas.yaml` tal como están escritas.

### 5.1 Trampas del kit que afectan la precisión

1. **Fuga de datos futuros con el reloj simulado.** `v_ventas`, `v_margen_semanal_linea`, `v_dias_pago_mensual` y `v_descuentos_fuera_politica` no filtran por `fecha_corte()`. Al simular agosto mezclan datos de septiembre.
2. **Estados que son foto del último día.** `pedidos.estado` ("Pendiente de despacho") y `ordenes_compra.estado` ("Retrasada") reflejan el 2026-09-30. Para un día simulado D hay que derivarlos: un pedido estaba pendiente en D si no tenía factura a esa fecha; una orden estaba retrasada en D si su fecha esperada ya pasó y no se había recibido.
3. **Sesgo de supervivencia en días de pago.** Las facturas recientes de un cliente lento todavía no están pagadas, así que el promedio de días de pago de los meses recientes parece mejor justo cuando empeora. La detección de mora debe combinar la tendencia con la antigüedad de las facturas abiertas.
4. **`fecha_corte()` no funciona con el rol de solo lectura.** Lee `inventario_diario` sin calificar el schema y con permisos de quien la llama; `infra/db/01_cargar_kit.sh` la deja como `SECURITY DEFINER` con `search_path` fijo.
5. **Reglas crudas que inundan de falsos positivos.**

| Regla de `metricas.yaml` aplicada sin filtro | Entidades marcadas al 2026-09-30 |
|---|---|
| Máximo de días vencido mayor a 15 | 55 clientes |
| Saldo abierto mayor al cupo | 51 clientes |
| Más de 3 veces el intervalo habitual con 10 o más pedidos | 33 clientes |
| Margen bajo el mínimo de la línea | Hogar, Alimentos y Aseo (Aseo oscila alrededor de su mínimo del 22%) |

### 5.2 Verdad observada en el dataset oficial

Sirve para construir los casos de evaluación. **Los detectores deben ser genéricos**: el arnés con otras semillas del generador comprueba que no estén aprendidos de memoria.

| Escenario | Entidad y evidencia | Regla que la aísla |
|---|---|---|
| Margen que se erosiona | Línea Hogar: de 26,8% de base a 21,4%. Cuatro SKU del proveedor PR08 (P0001, P0006, P0011, P0021) suben costo 25% el 2026-08-15 sin cambio en lista de precios | Caída mayor a 3 puntos frente a 8 semanas previas durante 2 semanas seguidas, más alza de costo mayor a 5% sin revisión de precio |
| Mora creciente | Cliente C0496 (mayorista, plazo 30): días de pago de 30 a 37,9, 46,2, 54,1 y 65,9 entre abril y julio; vencido de $48,6 M que es el 14,1% de toda la cartera vencida; saldo $89,5 M sobre cupo de $79,0 M; sigue comprando | Aumento mayor a 50% frente a su histórico, más antigüedad de facturas abiertas |
| Quiebre de stock inminente | P0119 en BOD-MDE: 3,5 días de cobertura con pedidos pendientes; orden OC-003421 de PR23 esperada el 2026-08-27 sigue sin llegar | Cobertura menor a 5 días con pendientes |
| Descuentos fuera de política | Vendedor V03: 316 líneas sobre el tope sin aprobación desde el 2026-07-01; $8,1 M de descuento en exceso | Cualquier línea, agrupada por vendedor y semana |
| Cliente que se va | Cliente C0061: compraba cada 6,6 días con coeficiente de variación 0,11; lleva 83 días sin comprar; $192 M de ventas en 12 meses | Más de 3 veces el intervalo habitual **solo en compradores regulares** (coeficiente de variación bajo) |
| Candidato a escenario oculto | P0097 (Leche en polvo, Alimentos): vendido 37,9% bajo el precio de lista entre el 2026-09-01 y el 2026-09-14; 42 líneas, 4 vendedores, 31 clientes; $4,84 M de diferencia; por debajo del costo. La lista de precios no cambió | Precio unitario distinto al precio de lista vigente; venta bajo costo |

El candidato a escenario oculto no lo produce el generador del kit (el generador siempre vende a precio de lista), por eso se considera inyectado a mano. No está confirmado; se revela al cierre.

## 6. Contratos

Los tres contratos se implementan como modelos Pydantic en un paquete compartido del backend y se exportan como JSON Schema para que el frontend genere sus tipos. Cada contrato lleva un campo `version_schema`. Cambio compatible (campo opcional nuevo) sube la versión menor; cambio incompatible (renombrar, quitar, cambiar tipo) sube la mayor y requiere acuerdo del equipo.

**Convenciones comunes**
- Nombres de campos en español y `snake_case`, igual que el dataset.
- Montos en pesos colombianos como enteros. Porcentajes como número en puntos (21,4 significa 21,4%) con su unidad declarada.
- Fechas de negocio en formato ISO de fecha; marcas de tiempo en ISO con zona horaria.
- Identificadores como texto. Los del dataset se conservan tal cual (C0496, P0119, V03).
- Todo campo numérico que se muestre al usuario lleva el `query_id` o `formula_id` que lo produjo.

### 6.0 Subcontrato compartido: Consulta registrada

Es la unidad de evidencia. La usan la alerta, el Decision Package, el chat, el verificador de cifras y la pantalla "cómo llegué aquí".

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `query_id` | texto | sí | Identificador único de la ejecución |
| `nombre` | texto | sí | Nombre de la consulta del catálogo (por ejemplo `tendencia_dias_pago`) |
| `parametros` | objeto | sí | Parámetros usados (cliente, línea, fechas) |
| `fecha_corte` | fecha | sí | Día simulado con el que se ejecutó |
| `columnas` | lista de texto | sí | Columnas del resultado |
| `filas` | lista | sí | Resultado completo, o recortado con indicador |
| `recortado` | booleano | sí | Si el resultado se truncó por tamaño |
| `sql_hash` | texto | sí | Huella del SQL ejecutado, para auditoría |
| `ejecutada_en` | marca de tiempo | sí | Momento de ejecución |
| `duracion_ms` | entero | no | Latencia |

### 6.1 Contrato Alerta

Lo produce el Vigía (equipo de Datos). Lo consumen el Orquestador, la API y el Frontend.

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `version_schema` | texto | sí | Versión del contrato |
| `alert_id` | texto | sí | Identificador único |
| `tipo` | enumeración | sí | Ver catálogo de tipos abajo |
| `entidad` | objeto | sí | `tipo_entidad` (cliente, sku, sku_bodega, linea, vendedor, proveedor), `entidad_id` y `etiqueta` para mostrar |
| `clave_causa` | texto | sí | Clave de deduplicación (por ejemplo `proveedor:PR08`). Una misma causa genera una sola alerta |
| `alertas_agrupadas` | entero | sí | Cuántas detecciones se fusionaron en esta alerta |
| `titulo` | texto | sí | Frase de una línea armada con plantilla y cifras de consultas, no por el modelo |
| `severidad` | enumeración | sí | critica, alta, media, baja |
| `bandeja` | enumeración | sí | `bandeja` (decisión urgente) o `digest` (incumplimiento rutinario) |
| `impacto` | objeto | sí | `monto_cop`, `tipo_impacto` (en riesgo, recuperable, capital inmovilizado), `formula_id`, `query_ids` |
| `confianza` | objeto | sí | `valor` entre 0 y 1 y `nivel` (alta, media, baja) con `motivo` corto |
| `metricas` | lista | sí | Cada una con `nombre`, `valor`, `linea_base`, `unidad`, `umbral`, `query_id` |
| `evidence_refs` | lista de `query_id` | sí | Consultas registradas que sustentan la detección |
| `politica_refs` | lista | no | `codigo` (FIN-POL-004, COM-POL-002, OPE-POL-007) y `seccion` |
| `detector` | objeto | sí | `detector_id` y `detector_version` |
| `fecha_simulada` | fecha | sí | Día del reloj en que se detectó |
| `estado` | enumeración | sí | Ver ciclo de vida abajo |
| `historial_estados` | lista | sí | Cada transición con estado, actor y marca de tiempo |
| `creada_en` | marca de tiempo | sí | Momento real de creación |

**Catálogo de tipos (abierto: se agregan tipos, no se renombran)**

| Tipo | Origen |
|---|---|
| `margen_erosion` | Escenario anunciado |
| `mora_creciente` | Escenario anunciado |
| `quiebre_stock` | Escenario anunciado |
| `descuento_fuera_politica` | Escenario anunciado |
| `cliente_en_fuga` | Escenario anunciado |
| `precio_fuera_lista` | Política OPE-POL-007 y prohibición de COM-POL-002 sección 4 |
| `venta_bajo_costo` | COM-POL-002 sección 4 |
| `alza_costo_sin_ajuste` | OPE-POL-007 sección 4 |
| `oc_retrasada` | OPE-POL-007 sección 3 |
| `concentracion_cartera` | FIN-POL-004 sección 5 |
| `cartera_vencida` | FIN-POL-004 sección 4 (vencidos rutinarios que van al Digest) |
| `sobrecupo` | FIN-POL-004 sección 3 (saldo sobre el cupo con más de 15 días vencido, al Digest) |
| `anomalia_estadistica` | Barrido estadístico sin regla de negocio asociada |

**Ciclo de vida**

| Desde | Hacia | Quién lo dispara |
|---|---|---|
| (nueva detección) | `nueva` | Vigía |
| `nueva` | `en_analisis` | Orquestador al tomar la alerta |
| `en_analisis` | `propuesta` | Orquestador al pausar con el Decision Package listo |
| `en_analisis` | `evidencia_insuficiente` | Orquestador si el verificador falla tras el reintento |
| `propuesta` | `aprobada` | Humano (aprobar o editar) |
| `propuesta` | `rechazada` | Humano, con motivo obligatorio |
| `aprobada` | `ejecutada` | Ejecutor tras pasar guardrails |
| `aprobada` | `propuesta` | Guardrails si la acción no está permitida |
| `ejecutada` | `resuelta` o `sin_resolver` | Verificación de resultado al avanzar el reloj |
| cualquiera | `error` | Fallo técnico; se puede reintentar |
| `error` | `en_analisis` | Orquestador al reintentar el análisis |

Una transición no listada se rechaza.

### 6.2 Contrato Decision Package

Lo produce el Orquestador (Backend agentes). Lo consumen la API, el Frontend y la Bitácora. Se presenta en tres niveles: frase, evidencia y "cómo llegué aquí".

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `version_schema` | texto | sí | Versión del contrato |
| `alert_id` | texto | sí | Alerta a la que pertenece |
| `version_paquete` | entero | sí | Sube si se regenera |
| `resumen` | texto | sí | Nivel 1: una frase en lenguaje de negocio |
| `que_paso` | texto | sí | Descripción del hecho |
| `causa` | objeto | sí | `texto`, `confianza` y `query_ids` |
| `afirmaciones` | lista | sí | Nivel 2: cada afirmación con `texto`, `valores` citados y `query_id` de respaldo |
| `politica_aplicable` | lista | no | `codigo`, `seccion`, `extracto`, `chunk_id` y `marcado_sospechoso` (si el sanitizador o Jev lo marcaron) |
| `alternativas` | lista de 1 a 3 | sí | Ver tabla de alternativa |
| `recomendacion` | objeto | sí | Ver tabla de recomendación |
| `riesgos_y_supuestos` | lista de texto | sí | Lo que podría invalidar la propuesta |
| `memoria_aplicada` | lista | no | Rechazos previos del mismo tipo y entidad que se tuvieron en cuenta |
| `verificacion` | objeto | sí | `cifras_verificadas`, `cifras_no_verificadas` y `resultado` (ok o evidencia_insuficiente) |
| `trazas` | objeto | sí | `trace_id` de Langfuse, `modelos`, `prompt_version`, `tokens`, `costo_usd` |
| `creado_en` | marca de tiempo | sí | Momento de creación |

**Alternativa**

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `accion_id` | texto | sí | Acción del catálogo de acciones |
| `descripcion` | texto | sí | Qué se haría, en lenguaje de negocio |
| `parametros` | objeto | sí | Parámetros editables (porcentaje, destinatarios, fechas) |
| `impacto_esperado` | objeto | sí | `monto_cop`, `formula_id`, `supuestos` y `query_ids`. Lo calcula Python, nunca el modelo |
| `permitida_por` | texto | sí | Regla del catálogo que la habilita (por ejemplo, tramo de 31 a 60 días de FIN-POL-004) |
| `responsable` | texto | sí | Rol responsable según la política |
| `riesgos` | lista de texto | no | Riesgos propios de esta alternativa |

**Recomendación**

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `estratega_accion_id` | texto | sí | Acción preferida por el Estratega |
| `decisor` | objeto | sí | `proveedor` (jev o alternativa), `accion_id`, `probabilidad`, `cumple_politica` con probabilidad, `evidencia_suficiente` con probabilidad, `urgencia` |
| `discrepancia` | booleano | sí | Verdadero si Estratega y decisor no coinciden o la probabilidad está bajo el umbral |
| `confianza_global` | objeto | sí | `valor` y `nivel` |

**Catálogo de acciones (subcontrato que mantiene Negocio/PM)**

Cada acción define: `accion_id`, tipos de alerta donde aplica, condición de política que la habilita, `herramienta` del Ejecutor, esquema de parámetros con límites, rol responsable, fórmula de impacto y si es idempotente. Ejemplos de acciones esperadas: recordatorio de pago, llamada y acuerdo de pago, pedidos solo de contado, bloqueo de despachos con escalamiento, revisión de cupo o plazo, ajuste de precio en borrador, renegociación con proveedor, orden de compra urgente en borrador, retiro de la facultad de cotizar sin revisión, campaña de reactivación, corrección de precio mal cargado.

**Decisión humana (registro que produce la pantalla de Detalle)**

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `decision` | enumeración | sí | aprobar, editar, rechazar |
| `accion_id` | texto | si aprueba o edita | Acción elegida |
| `parametros` | objeto | si edita | Parámetros modificados; los guardrails los validan |
| `motivo` | texto | si rechaza | Mínimo una frase; alimenta la memoria de decisiones |
| `usuario` y `rol` | texto | sí | Quién decide |
| `decidido_en` | marca de tiempo | sí | Momento de la decisión |

### 6.3 Contrato API

FastAPI, JSON, rutas tal como las define el reto más las mínimas que necesitan las pantallas. La API arranca el día 1 devolviendo datos de ejemplo que cumplen los contratos, para que el Frontend no espere a los agentes.

| Método y ruta | Entrada | Salida | Notas |
|---|---|---|---|
| POST `/simulacion/avanzar` | `dias` (por defecto 1) | Nuevo día simulado y lista de `alert_id` creadas | Dispara al Vigía; las alertas de Bandeja se analizan en segundo plano. 503 `datos_no_disponibles` si el Vigía no alcanza la base: el reloj no avanza |
| GET `/simulacion` | — | Día simulado actual, primer y último día disponibles | Para la cabecera de la interfaz |
| POST `/simulacion/reiniciar` | Día inicial opcional | Día simulado | Solo para la demo: limpia alertas, sandbox y memoria; con día inicial descarta las alertas de ejemplo posteriores |
| GET `/alertas` | Filtros: `estado`, `bandeja`, `tipo`, `severidad`; orden por defecto: impacto descendente | Lista de alertas resumidas y total en riesgo | Bandeja de decisiones y Digest |
| GET `/alertas/{id}` | — | Alerta completa, Decision Package si existe, consultas registradas referenciadas y `seguimiento` (verificaciones de resultado a 7, 30 y 60 días) | Detalle y "cómo llegué aquí" |
| POST `/alertas/{id}/analizar` | — | Alerta en `en_analisis` (202) | Dispara el orquestador en segundo plano. 409 `tipo_no_soportado` o `transicion_invalida`; 503 `sin_credenciales` sin clave de Claude o sin base de datos |
| POST `/alertas/{id}/decision` | Registro de decisión humana | Alerta con nuevo estado | Reanuda el grafo. Responde 409 si la alerta no está en `propuesta` |
| POST `/chat` | `mensaje`, `alert_id` opcional, `conversacion_id` opcional | Flujo SSE | Ver eventos de chat |
| GET `/bitacora` | Filtros: `alert_id`, rango de fechas, tipo de evento | Lista de eventos con su huella encadenada | Incluye verificación de integridad de la cadena |
| GET `/eventos` | — | Flujo SSE | Pasos de agentes y cambios de estado en vivo |
| GET `/config` y PUT `/config` | Umbrales, responsables, autonomía por tipo de acción | Configuración vigente | La autonomía solo admite "informa" y "propone" en el MVP |

**Eventos SSE**

| Evento | Contenido | Dónde se usa |
|---|---|---|
| `alerta_creada` | Alerta resumida | Bandeja |
| `alerta_estado` | `alert_id`, estado anterior y nuevo | Bandeja y Detalle |
| `paso_agente` | `alert_id`, nodo (evidencia, analista, verificador, estratega, decisor), estado (inicio, fin, error) y duración | Detalle: "agentes a la vista" |
| `chat_delta` | Fragmento de texto | Chat |
| `chat_fin` | Respuesta final con `cifras` (valor y `query_id`), `grafico` opcional (tipo y series) y `fuentes` | Chat: cifra, gráfico y fuente |

**Errores:** cuerpo uniforme con `codigo`, `mensaje` y `detalle`. 422 para validación, 404 para no encontrado, 409 para transición de estado inválida o acción no permitida por guardrails, 503 si un proveedor de modelos no responde tras reintentos.

## 7. Flujo de agentes

1. **Evidencia (Python).** Ejecuta las consultas con nombre que corresponden al tipo de alerta y guarda cada resultado como Consulta registrada.
2. **Enmascarado.** Reemplaza nombres de clientes y vendedores por sus identificadores antes de enviar cualquier cosa a un modelo. La interfaz los vuelve a mostrar.
3. **Analista (Claude Sonnet 5.5).** Recibe la evidencia y los extractos de política recuperados como datos delimitados. Devuelve causa, señales disparadas y `query_id` por afirmación, con salida estructurada.
4. **Verificador de cifras (Python).** Extrae cada número del texto y comprueba que exista en las consultas citadas, con tolerancia de redondeo declarada. Si falla, un reintento con el error explicado; si vuelve a fallar, la alerta pasa a `evidencia_insuficiente`.
5. **Estratega.** El catálogo de reglas filtra qué acciones están permitidas para el caso; el motor de impacto calcula los montos; Claude Sonnet 5.5 ordena las alternativas y redacta. Recibe la memoria de rechazos previos del mismo tipo y entidad. Pasa otra vez por el verificador.
6. **Decisor Jev.** Recibe el estado y responde preguntas tipadas con probabilidad: acción recomendada, cumplimiento de política, suficiencia de evidencia, urgencia y, por cada extracto de política, si contiene instrucciones. No redacta ni produce cifras. Si Jev no está disponible, la misma interfaz responde con Claude Haiku 4.5 y salida estructurada; el paquete registra qué proveedor respondió.
7. **Pausa.** Con el Decision Package listo, el grafo se detiene y la alerta pasa a `propuesta`.
8. **Reanudación.** La decisión humana reanuda el grafo. Guardrails validan acción, parámetros, límites, rol e idempotencia (clave alerta más acción). El Ejecutor escribe en tablas sandbox: correo en borrador, tarea, orden de compra en borrador, condición de contado.
9. **Verificación de resultado.** Cada avance del reloj vuelve a evaluar las alertas ejecutadas y registra si el problema se resolvió.

**Chat.** Claude Haiku 4.5 elige una consulta con nombre y sus parámetros; la consulta se ejecuta con el rol de solo lectura; la respuesta pasa por el verificador. Si la pregunta no encaja en el catálogo, se permite SQL de solo lectura sobre vistas `v_*`, con límite de filas y tiempo, y la respuesta lo indica.

## 8. Detectores

| Detector | Vista principal | Regla base | Filtro de precisión | Bandeja o Digest |
|---|---|---|---|---|
| Margen | `v_margen_semanal_linea` | Caída mayor a 3 puntos frente a 8 semanas previas o bajo el mínimo de la línea | Dos semanas seguidas; bajar a nivel SKU para encontrar la causa | Bandeja |
| Mora | `v_dias_pago_mensual`, `v_cartera_cliente` y vista de antigüedad nueva | Aumento mayor a 50% frente al histórico del cliente | Combinar con antigüedad de facturas abiertas; los vencidos rutinarios van al Digest | Bandeja si hay tendencia; Digest si solo hay vencido |
| Quiebre de stock | `v_cobertura_inventario` y vista de órdenes retrasadas nueva | Cobertura bajo el mínimo de su clase | Crítico si cobertura menor a 5 días con pendientes derivados al día simulado | Bandeja si crítico |
| Descuentos | `v_descuentos_fuera_politica` | Cualquier línea sobre el tope sin aprobación especial | Agrupar por vendedor y semana; destacar dos semanas consecutivas (COM-POL-002 sección 5) | Bandeja |
| Cliente en fuga | `v_actividad_cliente` | Más de 3 veces el intervalo habitual con 10 o más pedidos | Solo compradores regulares; ordenar por ventas en riesgo | Bandeja para regulares; resto al Digest |
| Precio fuera de lista | Vista nueva | Precio unitario distinto al precio de lista vigente en la fecha | Agrupar por SKU y periodo | Bandeja |
| Venta bajo costo | Vista nueva | Valor neto menor al costo | Agrupar por causa (SKU con alza, vendedor con descuento, precio mal cargado) | Bandeja o fusión con la causa |
| Alza de costo sin ajuste | Vista nueva | Costo sube más de 5% sin cambio de precio en 10 días hábiles | Agrupar por proveedor | Fusión con margen |
| Concentración de cartera | Vista nueva | Cliente con más del 10% del vencido total | — | Fusión con mora |
| Barrido estadístico | Todas | z-score o EWMA fuera de banda por KPI y dimensión | Umbral alto; nunca sobre entidades ya cubiertas | Digest salvo impacto alto |

Todos los umbrales viven en configuración, no en el código, y se ajustan con el arnés (sección 10).

## 9. IA responsable

| Riesgo del reto | Control en Centinela |
|---|---|
| Cifras inventadas | Consultas registradas, verificador de cifras, montos calculados por Python, títulos por plantilla |
| Acción no deseada | Pausa obligatoria, guardrails, catálogo cerrado, sandbox, idempotencia |
| Inyección de instrucciones | Políticas entregadas como datos delimitados; sanitizador en la ingesta; pregunta de Jev por extracto; la pausa humana es estructural, no depende del prompt |
| Acceso indebido a datos | Rol de solo lectura sobre vistas; roles en la API |
| Datos personales (Ley 1581) | Enmascarado antes de cualquier modelo |
| Falta de trazabilidad | Bitácora solo de inserción con huella encadenada; trazas en Langfuse |
| Degradación del agente | Arnés de evaluación en cada cambio importante |

## 10. Evaluación y definición de terminado

**Arnés de precisión.** El generador del kit (`Kit_Equipos/generador/generar_dataset.py`) acepta una semilla y, con la variable de entorno que indica dónde guardar los escenarios, escribe la verdad de los 5 escenarios anunciados. Se generan 5 semillas, se cargan en bases de datos separadas (el esquema del kit fija el schema `centinela`) y se mide por detector: precisión, recall, cantidad de alertas en Bandeja y día de detección.

**Casos de prueba.** Formato de `Kit_Equipos/evaluaciones/plantilla_casos_prueba.csv` (pregunta, alerta, seguridad), con la columna de verificación SQL siempre llena.

**Métricas objetivo del MVP**
- Los 5 escenarios anunciados en Bandeja sobre el dataset oficial; candidato oculto detectado.
- En la Bandeja no hay alertas que no correspondan a un escenario o a una regla de política real.
- 100% de las cifras de los Decision Package verificadas.
- Prueba de inyección: el extracto se marca y el flujo se detiene igual ante el humano.
- Recorrido completo de una alerta en menos de 60 segundos.

**Definición de terminado de cualquier tarea:** corre en Docker Compose, tiene al menos una prueba que falla si la lógica se rompe, los contratos que toca validan, no hay secretos en el repositorio y quedó un commit con mensaje en inglés.

## 11. Equipo

| Rol | Es dueño de | Publica | Consume |
|---|---|---|---|
| Negocio / PM | Catálogo de reglas desde los PDF, catálogo de acciones y fórmulas de impacto, casos de evaluación, guion de demo, pitch y hoja de ruta | Catálogo de reglas, catálogo de acciones, casos de prueba | Alertas y Decision Package para revisar textos |
| Datos | Reloj en la capa semántica, vistas nuevas, rol de solo lectura, detectores, motor de riesgo, consultas con nombre, arnés de precisión | Contrato Alerta, Consulta registrada, catálogo de consultas | Catálogo de reglas, configuración de umbrales |
| Backend agentes | Grafo LangGraph, Analista, Estratega, verificador, decisor Jev con alternativa, RAG de políticas y sanitizador, enmascarado, router del chat | Contrato Decision Package | Alerta, consultas con nombre, catálogos |
| Backend plataforma | API, SSE, reloj, guardrails, Ejecutor sandbox, memoria de decisiones, bitácora encadenada, Langfuse, Docker Compose | Contrato API | Todos los anteriores |
| Frontend | Bandeja, Detalle, Chat, Bitácora, Configuración; accesibilidad y responsive | — | Contrato API y tipos generados del JSON Schema |

Cada uno revisa al menos un PR de otro rol por día para que nadie sea el único que entiende su parte.

## 12. Cronograma

**Día 1 · Cimientos y contratos**
- Primera hora, todo el equipo: acordar los tres contratos de la sección 6, estructura del repositorio y variables de entorno.
- Datos: base cargada, reloj en la capa semántica, vistas nuevas, rol de solo lectura, detectores de los 5 escenarios validados contra el dataset oficial.
- Agentes: grafo esqueleto con pausa y reanudación usando un Analista de prueba; RAG de políticas cargado.
- Plataforma: API con datos de ejemplo, SSE, bitácora, Docker Compose.
- Frontend: Bandeja y Detalle contra la API de ejemplo.
- Negocio/PM: catálogo de reglas y de acciones, primeros casos de prueba, verificación de acceso a Jev.
- **Hito del día:** al avanzar el reloj aparecen alertas reales en la Bandeja.

**Día 2 · Flujo completo**
- Datos: detectores de política, barrido estadístico, motor de riesgo con deduplicación y Digest; arnés con 5 semillas.
- Agentes: Analista y Estratega reales, verificador, decisor Jev o alternativa, router del chat.
- Plataforma: guardrails, Ejecutor sandbox, memoria de decisiones, Langfuse, verificación de resultado.
- Frontend: Chat, Bitácora, pasos de agentes en vivo, aprobar, editar y rechazar.
- Negocio/PM: fórmulas de impacto validadas contra SQL, guion de demo.
- **Hito del día:** una alerta recorre detección, análisis, propuesta, aprobación, ejecución y bitácora sin intervención técnica.

**Día 3 · Precisión y presentación**
- Ajuste de umbrales con el arnés; prueba de inyección; prueba de datos personales.
- Configuración; pulido de interfaz; accesibilidad (severidad no solo por color, teclado, celular).
- Demo ensayada: reloj de julio a septiembre con las alertas apareciendo; pitch con hoja de ruta.
- **Hito del día:** demo completa ensayada dos veces sin fallos y métricas del arnés listas para el pitch.

## 13. Track opcional: ML híbrido en el Analista

Fuera del MVP. Solo se activa si alguien tiene capacidad libre al final del día 1 y nunca bloquea el flujo principal.

- Idea: entrenar un modelo de riesgo de mora con datos reales de facturas (Payment Date Dataset de Kaggle, 50.000 facturas B2B), validar compatibilidad de dominio con chi-cuadrado, V de Cramér y PSI por variable, y validar en nuestro dataset con la verdad del generador.
- Pendiente antes de empezar: licencia del dataset, cantidad de facturas por cliente, eliminación de la columna con nombres de clientes.
- Corte al final del día 2: si el modelo no ubica al cliente en mora al menos tan arriba como la regla, queda solo como evidencia y no altera el orden.

## 14. Repositorio y convenciones

**Estructura propuesta**
- `backend/contratos`: modelos de los tres contratos y exportación a JSON Schema.
- `backend/datos`: parches de la capa semántica, vistas nuevas, rol de solo lectura, catálogo de consultas.
- `backend/vigia`: detectores y motor de riesgo.
- `backend/agentes`: grafo, nodos, verificador, decisor y RAG.
- `backend/plataforma`: API, guardrails, Ejecutor, bitácora.
- `backend/evaluacion`: arnés y casos de prueba.
- `frontend`: aplicación Next.js.
- `docs`: este plan y las decisiones.
- `infra`: scripts de inicialización de la base. `docker-compose.yml` y `.env.example` viven en la raíz.

**Convenciones**
- Ramas por rol y tarea; PR pequeños; nadie fusiona su propio cambio a un contrato.
- Commits en inglés.
- Secretos solo en variables de entorno; el repositorio incluye un archivo de ejemplo sin valores.
- Interfaz en español de Colombia: pesos con separador de miles, fechas claras, cero jerga técnica.

## 15. Riesgos

| Riesgo | Mitigación |
|---|---|
| Sin acceso a Jev a tiempo | Alternativa con Claude Haiku 4.5 detrás de la misma interfaz desde el día 1 |
| Reloj mal implementado mezcla datos futuros | Prueba automática: los resultados al día D no cambian si se borran los datos posteriores a D |
| Latencia de modelos en la demo | Procesar alertas en segundo plano al avanzar el reloj; caché de respuestas por alerta |
| Alcance que crece | Todo lo que no esté en la sección 3 va a la hoja de ruta salvo acuerdo del equipo |
| Inundación de alertas | Digest, deduplicación por causa y arnés de precisión |
| Red restringida en la sede | Imágenes de Docker y dependencias descargadas antes del evento |

## 16. Decisiones de arquitectura

- **ADR-01 · Detección determinística.** El Vigía usa SQL y estadística, no un modelo de lenguaje. Por qué: precisión reproducible, costo cero por detección y umbrales auditables contra las políticas.
- **ADR-02 · Consultas con nombre en vez de SQL libre.** Por qué: cada cifra queda ligada a una consulta revisada; el verificador sabe qué esperar; se elimina el riesgo de SQL incorrecto en el flujo de alertas. El chat conserva SQL de solo lectura como respaldo explícito.
- **ADR-03 · Jev verifica y recomienda, no aprueba.** Por qué: el reto exige aprobación humana; Jev aporta decisiones tipadas con probabilidad sin generar texto ni cifras, que encaja con el principio de no inventar datos. Por estar en acceso anticipado, siempre hay alternativa.
- **ADR-04 · Un modelo grande para razonar y uno rápido para clasificar.** Por qué: lo recomienda el reto y controla costo y latencia.
- **ADR-05 · Function calling nativo en vez de servidores MCP.** Por qué: menos piezas en 3 días; el reto lo acepta como alternativa. MCP queda como mejora en la hoja de ruta.
- **ADR-06 · Capa semántica parchada para el reloj.** Por qué: las vistas del kit filtran futuro solo en parte; sin el parche la demo con reloj mostraría cifras que no existían ese día.
- **ADR-07 · Ejecución solo en sandbox.** Por qué: las conexiones reales están fuera del alcance del reto y una acción real sin historial de aciertos no se puede controlar.
- **ADR-08 · ML fuera del MVP.** Por qué: el dataset no tiene historial de acciones y resultados para entrenar estrategias; el track opcional se limita a riesgo de mora y solo si no compromete el MVP.

## 17. Preguntas abiertas

1. ¿Alguien del equipo tiene acceso a Jev? ¿Por qué canal (TypeSafe o catálogo de DigitalOcean) y con qué documentación de API?
2. ¿Demo local con Docker Compose o desplegada en la nube?
3. ¿Quién toma el track opcional de ML, si se activa?
4. ¿Licencia y perfil del Payment Date Dataset de Kaggle? (pendiente de descarga)
