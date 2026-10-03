# Contratos y API actuales

Fuente de verdad: [modelos Pydantic](../backend/contratos/) y [OpenAPI exportado](../backend/openapi.json). API 0.2.0, revisión del 2026-10-03. Esta guía resume el comportamiento; los campos, valores por defecto y validaciones completos viven en el esquema.

## Contratos

| Archivo | Función |
|---|---|
| `alerta.py` | Tipos, estados, entidad, impacto, métricas, detector y episodio; Alerta 2.1 con `InformeGerente` opcional y tipo de impacto `perdida_realizada` |
| `consulta.py` | Evidencia registrada: consulta, corte, parámetros y resultados |
| `paquete.py` | Causa, afirmaciones, alternativas, recomendación, verificación, trazas, evaluación de beneficio opcional y decisión humana |
| `seguimiento.py` | Registro comercial y observaciones posteriores |
| `pricing.py` | Solicitud de costo, curva, escenarios, confianza y resultado de simulación |
| `inventario.py` | Plan mensual de compras y `ControlAbastecimiento` (riesgo de quiebre del día) |
| `margen.py` | Control de margen: líneas con serie y explicación, revisiones de precio con plazo hábil, deriva y precios bajo la lista |
| `inventario.py` | Plan por SKU/bodega, periodos, stock y reajustes de órdenes |
| `descuentos.py` | Control semanal PASA/NO PASA por vendedor según COM-POL-002 |
| `api.py` | Respuestas de simulación, detalle, lista, bitácora y error |

Fechas de negocio en ISO; horas de eventos con zona horaria. Moneda COP. Los contratos de alertas usan importes enteros donde lo declaran; pricing conserva decimales. No impongas una representación única a campos con semánticas diferentes.

## Endpoints de negocio

| Método | Ruta | Comportamiento |
|---|---|---|
| GET | `/simulacion` | Fecha actual y límites |
| POST | `/simulacion/avanzar` | `dias` entre 1 y 31; barrido diario de churn, descuentos, margen, quiebre y ventas bajo costo, Vigía SQL de cartera y verificación de resultado en el día final, y análisis automático de las alertas nuevas de Bandeja. 503 `datos_no_disponibles` si el Vigía o la base no responden: el reloj no avanza |
| POST | `/simulacion/evaluar` | Barrido de churn, descuentos, margen, quiebre y ventas bajo costo al corte actual; 503 sin fuente. La mora la detecta el Vigía SQL al avanzar |
| POST | `/ventas/evaluar` | Evalúa solo ventas bajo costo en la fuente al reloj actual; emite notificaciones y programa informes sin esperar a Claude. Idempotente si no cambian las ventas |
| POST | `/alertas/{alert_id}/revisada` | Gerencia da por recibida una notificación de venta bajo costo; usuario, rol, nota opcional y `informe_generado_en` opcional (409 si la versión cambió) |
| POST | `/simulacion/reiniciar` | `dia` opcional; reinicia estado de demo, no ejecuta barrido; con día inicial descarta las alertas de ejemplo posteriores |
| GET | `/alertas` | Filtros `estado`, `bandeja`, `tipo`, `severidad`; orden por importe e importe agregado con deduplicación de exposición |
| GET | `/alertas/{alert_id}` | Alerta, paquete si existe, consultas referenciadas, `ejecuciones` y `verificaciones` (resultado a 7, 30 y 60 días de la ejecución, para cartera y churn) |
| POST | `/alertas/{alert_id}/analizar` | Respuesta 202 y análisis en segundo plano; solo escenarios registrados |
| POST | `/alertas/{alert_id}/decision` | Aprobar, editar o rechazar según el contrato y estado |
| GET | `/alertas/{alert_id}/seguimientos` | Registros comerciales (contactos y observaciones); el resultado a 7, 30 y 60 días está en `verificaciones` del detalle |
| POST | `/alertas/{alert_id}/seguimientos` | Registro comercial de churn; respuesta 201 |
| GET | `/bitacora` | Filtro opcional `alert_id`, eventos y verificación de integridad |
| GET | `/eventos` | SSE del proceso de la API |
| POST | `/chat` | Consultas permitidas, contexto opcional y respuesta SSE con evidencia |
| GET | `/config` | Reglas, autoridades simuladas y autonomía Propone |
| POST | `/alertas/{alert_id}/oferta` | Oferta validada y nueva versión de propuesta |
| POST | `/alertas/{alert_id}/tareas/{paso_id}` | Registrar realización o fallo con dependencias |
| POST | `/alertas/{alert_id}/cierre` | Cierre explícito con motivo y evidencia actual |
| GET | `/descuentos/control` | `semana_fin` opcional; PASA/NO PASA por vendedor en una semana cerrada al reloj, con enlace al expediente |
| GET | `/inventario/riesgo` | Control de abastecimiento al día simulado: cobertura, órdenes vencidas, quiebre proyectado y enlace al expediente; 503 sin kit de inventario |
| GET | `/cartera/control` | Control de cartera al día simulado: antigüedad por tramo, cupo, concentración, tendencia de pago y expedientes de cada cliente; 503 `sin_base` sin `DATABASE_URL` |
| GET | `/margen/control` | Control de margen al día simulado con enlace a los expedientes; 422 antes de la vigencia de OPE-POL-007, 503 sin fuente |
| POST | `/pricing/simular` | Costo nuevo, SKU y corte igual al reloj; registra evidencia y bitácora |
| GET | `/politicas` | `modulo` y `corte` obligatorios; fragmentos vigentes con metadatos, huella y texto para embeddings |
| GET | `/inventario/modelo` | Metadatos del artefacto LightGBM |
| GET | `/inventario/plan` | `corte`, `meses` 1–6, `sku` y `bodega_id` opcionales; límite efectivo según modelo entrenado |

Swagger está en `/docs`. No existen endpoints `/chat` ni `/config`, ni uno para modificar precios u órdenes reales. Inventario admite un corte explícito distinto del reloj; pricing no.

## Estados y decisiones

El flujo habitual es `nueva → en_analisis → propuesta → aprobada → ejecutada`. Un análisis puede terminar en `evidencia_insuficiente`; una propuesta puede rechazarse. `error → en_analisis` permite reintentar. El contrato contempla `resuelta` y `sin_resolver`, pero no hay un verificador automático general para todos los escenarios.

Churn permite solicitar reanálisis desde propuesta, impide aprobar contexto obsoleto y registra cierre del episodio de ausencia por recompra. Editar una propuesta de churn aumenta `version_paquete` y conserva el estado de propuesta para aprobar después. Una compra aislada no cierra deterioro parcial.

La petición contiene usuario/rol declarados; no hay autenticación que los certifique. Un dictamen de muestra sin grafo pausado no demuestra una ejecución real del Ejecutor.

## Evidencia, errores y eventos

`DetalleAlerta.consultas` reúne evidencia de la alerta y del paquete. Pricing devuelve escenarios y `consulta_id`; no existe un endpoint genérico para consultar cualquier ID. Inventario expone validación y supuestos en su propio contrato.

La envoltura de error incluye `codigo`, `mensaje` y `detalle`. Se usan 404 para entidades ausentes, 409 para conflictos de estado/corte/modelo y 422 para validación o falta de evidencia utilizable. Falta de credenciales, configuración o artefactos tiene respuestas 503 explícitas; esto no garantiza que toda falla de infraestructura se convierta en 503.

SSE transmite creación/estado de alertas, pasos de agentes y registros de actividad según lo que emite el almacén. `POST /chat` tiene su propio flujo SSE (estado, respuesta, error y fin), con evidencia y sin operaciones de escritura. No hay recuperación de eventos perdidos ni difusión entre procesos.

Ventas bajo costo emite `notificacion` con `alert_id`, vendedor, fecha, pérdida del día, acumulado y gravedad; `informe_actualizado` al terminar la redacción y `notificacion_revisada` al acusar recibo. El informe permanece en el detalle aunque se pierda el aviso SSE. `total_en_riesgo_cop` excluye `perdida_realizada`: es pérdida facturada, no exposición futura. Los consumidores de Alerta 2.1 deben reconocer ese nuevo valor del enum.

Contratos añadidos: `/config`; `POST /alertas/{id}/oferta` para una nueva versión con oferta validada; `POST /alertas/{id}/tareas/{paso_id}` para realización/fallo; `POST /alertas/{id}/cierre` para cierre con evidencia. `DetalleAlerta.ejecuciones` expone artefactos tipados. Las decisiones requieren versión vigente en expedientes con fuente y no pueden cambiar parámetros al aprobar.

## Actualizar un contrato

1. Cambia el modelo Pydantic, considera su compatibilidad y comunica el cambio a consumidores. Versiona los contratos que exponen `version_schema`.
2. Desde `backend/`: `uv run python -m plataforma.exportar_openapi`.
3. Desde `frontend/`: `corepack pnpm gen:api`.
4. Ejecuta las pruebas afectadas y `corepack pnpm typecheck`.

No edites manualmente los tipos generados ni mantengas otra copia completa del esquema en Markdown.
