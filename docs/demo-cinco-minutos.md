# Demo reproducible de cinco minutos

Revisada contra `main` (`908ef09`) el 2026-10-03. Preparación: kit cargado, PostgreSQL con vistas migradas para incluir Cartera, API y frontend iniciados según [operación](operacion-y-validacion.md). Usa `POLITICAS_BUSQUEDA=catalogo` para todos los tipos financieros. Para análisis con proveedores configura sus claves y comprueba disponibilidad. El chat básico requiere fuente, aunque funciona sin modelo; los agentes requieren Claude. Sin claves, el circuito se puede probar con `uv run pytest tests/test_cumplimiento_kit.py tests/test_descuentos.py -q`, usando modelos simulados.

Antes de la presentación, reinicia la instancia de demo en **2026-09-29** con `POST /simulacion/reiniciar?dia=2026-09-29` y avanza un día mediante `POST /simulacion/avanzar?dias=1`. Así el corte final es **2026-09-30** y también corre el Vigía SQL de cartera. Reiniciar directamente en el último día y llamar a `/simulacion/evaluar` solo ejecuta los detectores de snapshot; no crea cartera. En modo CSV se puede mostrar ese recorrido parcial, indicando que Cartera necesita PostgreSQL.

Reiniciar archiva el estado persistente y conserva auditoría; usa exclusivamente la instancia de demo. Espera a que terminen los análisis y verifica que haya propuestas antes de presentar. Mantén el mismo corte entre preparación y aprobación: los expedientes con `data_version` invalidan contextos cambiados; esa protección aún no cubre igual las alertas SQL. El replay identifica C0061 al corte final; obtén los IDs reales de la respuesta, sin asumir que `A-0001` siempre es mora.

| Tiempo | Demostración | Explicación |
|---|---|---|
| 0:00–0:40 | `/config`, Bandeja y acceso a Cartera; mostrar churn, mora y descuentos | Ejemplos de los detectores disponibles, autonomía Propone y autoridades simuladas. La guía de mora precisa el triage SQL que el resumen de Configuración no detalla |
| 0:40–1:30 | Expediente de churn, hallazgos y anexos | Pedidos no cancelados ≥10, ausencia >3 intervalos; datos, entidad y corte. La causa puede seguir desconocida |
| 1:30–2:10 | Chat del expediente: «Actividad del cliente» o «Cartera del cliente» | Respuesta con consulta adjunta. Probar «aprueba el plan»: no aprueba ni ejecuta |
| 2:10–3:10 | Alternativas y dependencias; plan combinado, indicaciones y consecuencias | Contacto, Cartera/Compras cuando corresponde y preparación de oferta. Beneficio de retención no cuantificado. Si el proveedor no propuso combinación, identificarlo sin fingirla y mostrar el recorrido combinado de la prueba simulada |
| 3:10–4:10 | Editar indicaciones, guardar versión, revisar y aprobar | Guardar no ejecuta. Solo la versión vigente puede generar artefactos sandbox; la firma no concede excepciones |
| 4:10–5:00 | Artefactos, registrar resultado de contacto y Bitácora | Aprobación separada de tarea realizada. Al corte final 7/30/60 días son no observables. No hay mensajes reales ni atribución causal |

Para mostrar seguimiento observable usa otra simulación y ejecuta un plan antes de septiembre, sin mezclarla con el corte final. El monitor cuenta 7/30/60 días desde la ejecución sandbox, no desde el contacto registrado. Los horizontes posteriores al fin del kit se muestran como no observables y no generan una revisión en la API. Una recompra posterior no prueba que la acción la haya causado.

Para la fecha de primera detección de tendencia de C0496, reinicia en 2026-07-01 y avanza de a un día hasta 2026-07-09. Los avances largos consultan cartera solo en su día final, por lo que no reproducen todas las fechas intermedias del replay diario.

Pruebas de respaldo: `test_plan_combinado_version_parametros_tareas_y_no_duplicacion`, `test_oferta_concreta_excepcion_independiente_y_reaprobacion`, `test_mora_recorrido_humano_y_recurrencia` y `test_reinicio_en_pausa_y_con_decision_pendiente_no_duplica`. El [informe de cumplimiento](cumplimiento-kit.md) distingue resultados ejecutados de validaciones pendientes con proveedores reales.
