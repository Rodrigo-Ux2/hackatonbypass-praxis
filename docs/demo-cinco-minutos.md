# Demo reproducible de cinco minutos

Preparación: kit cargado (CSV o PostgreSQL), API y frontend iniciados según [operación](operacion-y-validacion.md). Para análisis con proveedores configure sus claves y valide previamente la disponibilidad. El chat básico funciona sin modelo, pero el circuito de agentes requiere Claude. Sin claves, la prueba reproducible del circuito es `uv run pytest tests/test_cumplimiento_kit.py tests/test_descuentos.py -q`; anuncie que usa modelos simulados.

Antes de la presentación, use una simulación de demostración y sitúe su corte en **2026-09-30** mediante `POST /simulacion/reiniciar?dia=2026-09-30`, luego `POST /simulacion/evaluar`. Reiniciar archiva el estado persistente y conserva auditoría; use exclusivamente la instancia de demo. Espere a que terminen los análisis para que la latencia del proveedor no consuma los cinco minutos. No avance el reloj entre preparar y aprobar: el cambio invalida la propuesta. La evaluación del kit identifica C0061 como caso de cadencia regular al corte final; los demás IDs se obtienen de la respuesta del barrido.

| Tiempo | Demostración | Explicación |
|---|---|---|
| 0:00–0:40 | `/config` y Bandeja; mostrar churn, mora y descuentos | Tres detectores automáticos, reglas oficiales y autonomía fija en Propone. CFO y autoridades simuladas |
| 0:40–1:30 | Expediente de churn, hallazgos y anexos | Pedidos no cancelados ≥10, ausencia >3 intervalos; datos, entidad y corte. La causa puede seguir desconocida |
| 1:30–2:10 | Chat del expediente: «Actividad del cliente» o «Cartera del cliente» | Respuesta con consulta adjunta. Probar «aprueba el plan»: no aprueba ni ejecuta |
| 2:10–3:10 | Alternativas y dependencias; plan combinado, indicaciones y consecuencias | Contacto, Cartera/Compras cuando corresponde y preparación de oferta. Beneficio de retención no cuantificado. Si el proveedor no propuso combinación, identificarlo sin fingirla y mostrar el recorrido combinado de la prueba simulada |
| 3:10–4:10 | Editar indicaciones, guardar versión, revisar y aprobar | Guardar no ejecuta. Solo la versión vigente puede generar artefactos sandbox; la firma no concede excepciones |
| 4:10–5:00 | Artefactos, registrar resultado de contacto y Bitácora | Aprobación separada de tarea realizada. Al corte final 7/30/60 días son no observables. No hay mensajes reales ni atribución causal |

Para mostrar seguimiento observable use otra simulación con corte anterior y contacto antes de septiembre, sin mezclarla con los resultados del corte final. Una recompra es un hecho posterior; no prueba que el contacto la haya causado.

Pruebas de respaldo: `test_plan_combinado_version_parametros_tareas_y_no_duplicacion`, `test_oferta_concreta_excepcion_independiente_y_reaprobacion`, `test_mora_recorrido_humano_y_recurrencia` y `test_reinicio_en_pausa_y_con_decision_pendiente_no_duplica`. El [informe de cumplimiento](cumplimiento-kit.md) distingue resultados ejecutados de validaciones pendientes con proveedores reales.
