# Operación y validación

## Datos y arranque

Se necesita el kit descomprimido con `datos/sql` y `datos/csv`, Docker Compose, `uv` y `pnpm`. Los datos son sintéticos. El montaje predeterminado espera `data/Kit_Equipos`; `KIT_DIR` puede apuntar a otra ubicación. Copia `.env.example` a `.env`, cambia las contraseñas y ajusta las URL de Postgres al puerto de `DB_PORT` si se ejecuta fuera de Compose.

```powershell
docker compose up --build
```

La primera creación del volumen ejecuta los scripts de `infra/db/` en orden: kit y rol de lectura (`01`), vistas para agentes (`02`), vistas de clientes (`03`), esquema de aplicación (`04`), rol de aplicación (`05`), dimensiones de churn (`06`) y vistas de pricing (`07`). El servicio `migraciones` actualiza el esquema de aplicación y las vistas de los pasos `06` y `07` cuando ya existe volumen. Las vistas nuevas deben recibir `GRANT SELECT` para `centinela_ro`.

Para desarrollo local, el [README principal](../README.md) contiene los comandos de API y frontend. La API muestra alertas de ejemplo cuando no hay fuente configurada. Con `DATABASE_URL` usa las vistas; con `CENTINELA_DATOS=csv` y `KIT_DIR` permite replay CSV. Sin `ANTHROPIC_API_KEY` no analiza alertas con el grafo y devuelve 503 al intentarlo.

## Recorrido desde la API

1. Consulta `GET /simulacion` y usa `POST /simulacion/avanzar?dias=1` para progresar. `POST /simulacion/evaluar` barre el corte actual sin avanzar.
2. Consulta `GET /alertas?bandeja=bandeja` o `?bandeja=digest` y `GET /alertas/{id}` para leer evidencia y estado.
3. Usa `POST /alertas/{id}/analizar` para un escenario soportado cuando exista orquestador. El paquete aparece en el detalle cuando termina el análisis; `GET /eventos` publica pasos en vivo.
4. Revisa la propuesta y envía `POST /alertas/{id}/decision`. La aprobación valida rol, parámetros, versión del paquete y, en churn, que el corte y los datos sigan vigentes. Los artefactos resultantes quedan en sandbox y la bitácora en `GET /bitacora`.
5. Para churn, `POST /alertas/{id}/seguimientos` registra la investigación; `GET` del mismo recurso muestra observaciones a 7/30/60 días cuando ya transcurrió el horizonte.
6. `POST /pricing/simular` recibe SKU, nuevo costo y el corte del reloj, y devuelve el precio recomendado y el estado VIABLE/INVIABLE. Necesita un modelo entrenado hasta ese corte en `PRICING_MODEL_DIR`; ver el [escenario pricing](escenarios/pricing/README.md).

La API se puede inspeccionar en `/docs` cuando está levantada. La ejecución de un modelo externo puede consumir tokens. El script `backend/herramientas/probar_analisis.py` usa la alerta de mora `A-0001` para un recorrido real.

## Comprobaciones locales

Desde `backend`, `uv run pytest` ejecuta las pruebas Python. Las pruebas marcadas `db` requieren Postgres cargado y `DATABASE_URL`; se omiten si no hay conexión. Desde `frontend`, `pnpm typecheck`, `pnpm lint` y `pnpm build` comprueban la interfaz. Para comprobar churn sin modelos ni base, ejecuta:

```powershell
cd backend
uv run python -m herramientas.evaluar_churn --kit ../data/Kit_Equipos --corte 2026-09-30
```

El [replay archivado](escenarios/churn/evaluacion-kit.json) corresponde al kit disponible al 2026-09-30; usa otra ruta con `--kit` si corresponde. El resultado observado fue de **107 pruebas aprobadas y 4 omitidas** (estas últimas exigían Postgres), sin prueba de conexión real de esa migración. Es un resultado histórico del 2026-10-03, no un estado permanente de la rama.

## Precauciones de interpretación

- `fecha_corte()` y todas las consultas de negocio deben respetar el día simulado. Los estados de cancelación y ciertas dimensiones del kit son fotos finales; no hay historial para reconstruirlos.
- Los casos de ejemplo están precargados para mostrar interfaz y flujo. No demuestran que todos los detectores previstos estén activos.
- Las cifras de exposición, saldo y resultados observados tienen significados distintos. No sumar cohortes superpuestas ni presentar una exposición como pérdida o recuperación garantizada.
- Las políticas de crédito, descuentos e inventario tienen vigencia desde el 2026-01-01; el grafo filtra sus extractos por fecha.
