# Operación y validación

Guía revisada el 2026-10-03. Los comandos PowerShell parten de la raíz salvo indicación. Se necesitan Docker Compose para Postgres, Python 3.12+ con `uv` y Node/pnpm para desarrollo local.

## Rutas y variables

El ejemplo común de estas guías sitúa el kit en `data/Kit_Equipos`. En este workspace está descomprimido en `Kit_Equipos-20261002T150609Z-1-001/Kit_Equipos`; cualquiera sirve si ajustas las rutas. El kit no se versiona.

`KIT_DIR` en Compose es relativo a la raíz del proyecto. En un proceso Python, las rutas relativas son relativas a su directorio de ejecución. Por eso `./data/Kit_Equipos` en el `.env` de Compose no equivale a la misma ruta al ejecutar desde `backend/`. Para procesos locales, una ruta absoluta evita esa diferencia.

| Variable | Uso real |
|---|---|
| `KIT_DIR` | Montaje del kit en Compose; raíz del kit para churn/pricing CSV |
| `CENTINELA_DATOS=csv` | Selecciona CSV para churn/pricing; necesita `KIT_DIR` |
| `DATABASE_URL` | Lectura analítica con `centinela_ro`; necesaria para mora SQL |
| `APP_DATABASE_URL` | Persistencia y checkpoints; vacía/ausente deja estado en memoria |
| `MIGRATION_DATABASE_URL` | DDL del esquema de aplicación, vistas recientes y checkpoints |
| `POSTGRES_PASSWORD`, `CENTINELA_RO_PASSWORD`, `CENTINELA_APP_PASSWORD` | Credenciales distintas para administración, lectura y aplicación |
| `DB_PORT` | Puerto del host; ajusta también las tres URL locales si lo cambias |
| `ANTHROPIC_API_KEY` | Habilita agentes si hay una fuente; no hace falta para reglas, pricing o inventario |
| `TYPESAFE_API_KEY`, `JEV_MODEL` | Decisor JEV opcional; en quiebre de stock también valida el peligro y evalúa éxito/riesgo de cada opción. Sin clave responde el respaldo Claude y el expediente lo indica |
| `PRICING_MODEL_DIR` | Raíz de artefactos por corte o un artefacto concreto; por defecto `backend/artifacts/pricing` |
| `INVENTARIO_KIT_DIR` | Fuente CSV de inventario; prevalece sobre `KIT_DIR` |
| `INVENTARIO_MODELO_DIR` | Artefacto LightGBM o una carpeta por corte (`<AAAA-MM-DD>/`); se usa el último entrenado hasta el corte. Por defecto `backend/artifacts/inventario` |
| `CORS_ORIGINS` | Orígenes permitidos por la API; predeterminado `http://localhost:3000` |
| `API_URL`, `NEXT_PUBLIC_API_URL` | URL servidor/navegador del frontend; la segunda se fija al compilar |

Compose configura explícitamente las URL internas, rutas del kit y modelos. No pasa automáticamente todas las variables de `.env` a la API. Para probar CSV usa el proceso local descrito abajo. Usa claves URL-encoded en las URL de conexión locales.

## Docker Compose

Copia `.env.example` a `.env` una sola vez y edítalo antes de arrancar:

```powershell
docker compose up --build
```

Servicios: `db`, `migraciones`, `api` y `web`. API en 8000; frontend en 3000. Un volumen nuevo ejecuta:

| Script | Resultado |
|---|---|
| `01_cargar_kit.sh` | Carga tablas/vistas del kit, instala vector en `public` y crea el rol de lectura |
| `02_vistas_agentes.sql` | Proyecciones para consultas de mora |
| `03_vistas_clientes.sql` | Proyecciones para Snapshot comercial |
| `04_plataforma.sql` | Estado, auditoría y archivo de simulaciones |
| `05_rol_aplicacion.sh` | Rol de escritura de aplicación separado |
| `06_churn_dimensiones.sql` | Canal y proveedor en vistas comerciales |
| `07_vistas_pricing.sql` | Ocho proyecciones de pricing |
| `08_politicas_vector.sql` | Esquema `centinela_conocimiento` para políticas con pgvector |

El servicio `migraciones` reaplica `02`, `03`, `04`, `06`, `07` y `08` y prepara checkpoints. Los scripts son idempotentes y el orden no importa entre `03` y `06` (definen las mismas vistas), así que `docker compose run --rm migraciones` pone al día un volumen creado antes de cualquiera de ellos. `08` mueve pgvector a `public` si un volumen antiguo lo tenía en `centinela`. Solo `01` y `05` corren únicamente al crear el volumen: el rol `centinela_app` de un volumen antiguo se crea a mano, y solo hace falta con `APP_DATABASE_URL`.

Si una vista falta, la API responde 503 `datos_no_disponibles` con la causa y la indicación de migrar, en vez de un 500.

Los pesos se entrenan fuera de las peticiones y se montan desde `backend/artifacts` en `/app/artifacts`, solo lectura. Inventario lee `/kit`; pricing usa PostgreSQL en este Compose. Cambiar una contraseña del `.env` no altera un rol ya creado en el volumen.

`docker compose down` conserva datos. `docker compose down -v` borra la base local y su estado de aplicación; Úsalo únicamente si quieres recrearlos desde cero.

## Desarrollo local con Postgres

Desde la raíz, con `.env` configurado:

```powershell
docker compose up -d db
docker compose run --rm migraciones
Set-Location backend
uv sync --locked
uv run --env-file ../.env uvicorn plataforma.app:app --reload --port 8000
```

En otra terminal, desde `frontend/`:

```powershell
corepack pnpm install --frozen-lockfile
corepack pnpm dev
```

Ajusta `INVENTARIO_KIT_DIR` del `.env`: el valor de ejemplo `../Kit_Equipos` solo sirve si esa carpeta existe desde `backend/`. La configuración PostgreSQL no proporciona a inventario sus CSV.

## Replay CSV sin base ni llamadas de modelos

Desde `backend/`, para un kit en la ubicación común:

```powershell
uv sync --locked
$env:CENTINELA_DATOS='csv'
$env:KIT_DIR=(Resolve-Path '../data/Kit_Equipos').Path
$env:INVENTARIO_KIT_DIR=$env:KIT_DIR
$env:APP_DATABASE_URL=''
$env:ANTHROPIC_API_KEY=''
uv run uvicorn plataforma.app:app --reload --port 8000
```

Este comando no carga `.env`. Para la ubicación real de este workspace cambia el argumento de `Resolve-Path` por `../Kit_Equipos-20261002T150609Z-1-001/Kit_Equipos`. El detector funciona sin LLM; `analizar` responde 503 sin clave. Los endpoints ML necesitan además sus artefactos.

## Recorrido y modelos

1. Consulta `GET /simulacion`. En una instalación con fuente y sin estado previo se inicia en 2025-10-01.
2. Para replay en otra fecha, `POST /simulacion/reiniciar?dia=2026-09-30` reinicia el estado de la simulación; después `POST /simulacion/evaluar` detecta churn en ese corte. Reiniciar no barre por sí solo.
3. `POST /simulacion/avanzar?dias=1` avanza y barre; `GET /alertas` muestra Bandeja/Digest. Con orquestador, las nuevas alertas de Bandeja pueden generar llamadas de modelos automáticamente.
4. El detalle permite analizar, decidir y consultar evidencia. Churn añade seguimiento a 7/30/60 días. Revisa [contratos y API](contratos-y-api.md).
5. Entrena y simula [pricing](escenarios/pricing/README.md), y entrena/consulta [inventario](escenarios/inventario/README.md), siguiendo los cortes de sus artefactos.

Con fuente, mora genera episodios `M-…` automáticamente mediante evaluar/avanzar. A-0001 queda solo como muestra sin fuente. Los tres detectores usan CSV o vistas PostgreSQL. Siga la [demo integrada](demo-cinco-minutos.md) y la [matriz de pruebas](cumplimiento-kit.md).

## Comprobaciones

Desde `backend/`:

```powershell
uv run pytest -q
uv lock --check
uv run python -m herramientas.evaluar_churn --kit ../data/Kit_Equipos --corte 2026-09-30
```

Para ejecutar las pruebas de PostgreSQL, carga el kit/vistas y usa `uv run --env-file ../.env pytest -q -m db`. No tener conexión provoca omisiones, no validación de esa integración.

Desde `frontend/`, ejecuta `corepack pnpm typecheck`, `corepack pnpm lint` y, para validar el empaquetado, `corepack pnpm build`. El build usa fuentes de Google a través de `next/font` y puede necesitar acceso de red.

Los resultados actuales, exclusiones y comandos de PostgreSQL aislado están en [cumplimiento del kit](cumplimiento-kit.md). La suite de inventario quedó bloqueada por la DLL de LightGBM en Windows; no se relajó la política del equipo. No había claves de proveedores reales configuradas.

## Diagnóstico habitual

| Síntoma | Revisión |
|---|---|
| Bandeja vacía al arrancar con fuente | Es lo esperado antes de avanzar/evaluar un corte con historia suficiente |
| Pricing/inventario responde 503 | Entrenar modelo y comprobar rutas/montajes; no basta con tener los CSV |
| Pricing responde 409 | `fecha_corte` debe coincidir con el reloj |
| Inventario rechaza un corte anterior | Entrenar un modelo para ese replay; no usar etiquetas del futuro |
| Mora no tiene datos en modo CSV | Verifique KIT_DIR y archivos de facturas/pagos al corte; PostgreSQL es opcional |
| Modelo incompatible | El esquema de features o la huella no coincide; reentrenar con la versión actual |
| API local no encuentra kit/modelo | Las rutas se resuelven desde el proceso, no desde el archivo `.env` |
