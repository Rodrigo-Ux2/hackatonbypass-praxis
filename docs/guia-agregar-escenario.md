# Cómo agregar un escenario

Revisión del 2026-10-03. Hay dos patrones actuales: **alertas investigadas por agentes** (churn/mora) y **servicios analíticos a petición** (pricing/inventario). Define primero cuál necesitas; una carpeta con un modelo no queda conectada al Vigía por sí sola.

## Alertas: detector, evidencia y flujo

1. **Datos y corte.** Agrega consultas fijas parametrizadas sobre vistas `centinela.v_*` o un adaptador CSV explícito. Registra resultados mediante `ConsultaRegistrada`, con corte y huella. Las vistas nuevas requieren `GRANT SELECT` y un paso de migración.
2. **Detector.** Implementa la regla, elegibilidad, exposición y deduplicación. Usa `backend/vigia/clientes.py` como referencia; el barrido `_barrer_todo` de `plataforma/app.py` llama a churn, descuentos, mora, margen y quiebre en una lista explícita: un nuevo detector necesita agregarse ahí.
3. **Política y alternativas.** Los extractos de `agentes/politicas.py` son datos con vigencia, no instrucciones del modelo. Las alternativas y sus importes se calculan en Python; copia el patrón de `acciones.py` o `retencion.py`. Separa dinero expuesto de beneficio de una acción.
4. **Registro.** Añade el escenario en `agentes/escenarios.py`. Mora usa `escenario.consultas`; churn pasa por `EvidenciaCliente` en `investigacion.py`. Si hay investigación adaptativa, amplía ese adaptador y su catálogo; no basta con una entrada en el registro.
5. **Evaluador.** Si el escenario necesita juicios propios del evaluador (por ejemplo, probabilidad de éxito por opción), defina `preguntas_jev` en su registro; las respuestas quedan en `evaluacion_opciones` del paquete, con JEV o con el respaldo.
6. **Propuesta y ejecución.** El grafo existente sirve para evidencia, análisis, verificación, propuesta y pausa. Revisa los guardrails específicos, tipos de parámetros, roles, idempotencia y vigencia del contexto. Añade una herramienta sandbox solo si hace falta un artefacto nuevo.
7. **API/interfaz.** Si agregas contratos, regenera OpenAPI y tipos. Verifica que los anexos y formularios soporten la semántica nueva, no solo la forma JSON.
8. **Evaluación.** Prueba límites de política, ausencia de futuro, datos insuficientes, deduplicación, rechazo/edición/aprobación y ejecución idempotente. Usa modelos simulados en las pruebas automáticas; las consultas SQL reales se marcan `db`.

No copies los ID sembrados del kit como condición de detección. Documenta lo que un indicador prueba y lo que sigue siendo hipótesis. El verificador de cifras no reemplaza pruebas de causalidad ni la validación de la fórmula.

## Servicios analíticos

Pricing e inventario muestran el patrón: módulo de datos/features, entrenamiento fuera de la API, artefacto verificable, validación temporal, servicio de inferencia y CLI. Deben declarar:

- Objetivo, variables, tratamiento de ceros, stock y datos ausentes.
- Corte máximo de entrenamiento y validación que reproduzca el uso previsto.
- Restricciones de decisión y separación entre predicción, optimización y política.
- Supuestos de extrapolación, incertidumbre y respuesta cuando falta evidencia.
- Ruta del artefacto, fuente de datos, esquema de respuesta y permisos de lectura.

Para convertir un servicio en una propuesta aprobable, agrega detector si corresponde, registro de evidencia, catálogo de acción, pausa y ejecución sandbox. Ninguna de esas piezas aparece automáticamente por exponer un endpoint.

## Comprobaciones y documentación

Sigue [Contratos y API](contratos-y-api.md) para regenerar interfaces y [Operación](operacion-y-validacion.md) para ejecutar pruebas. El script de análisis real presupone un expediente presente; no lo uses como sustituto de un detector o de la carga de datos.

Añade `docs/escenarios/<nombre>/README.md` con fuentes, reglas, uso, validación y límites; enlázalo desde el índice y actualiza arquitectura/pendientes. Conserva resultados medidos con fecha y procedencia. No añadas cronogramas de tareas ya ejecutadas como si fueran documentación de operación.
