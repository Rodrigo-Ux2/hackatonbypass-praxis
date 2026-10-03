# Centinela

Sistema de agentes que vigila los datos de una distribuidora, detecta problemas antes de que cuesten dinero, los explica con evidencia y propone una acción que un humano aprueba. Hackatón By Paseo · On Business AI School · octubre de 2026.

- Documentación e índice de escenarios: `docs/README.md`
- Arquitectura y estado implementado: `docs/arquitectura-actual.md`
- Plan de implementación y contratos: `docs/plan-implementacion.md`
- Diagrama del MVP (importable en draw.io): `diagrama_mvp.mmd`
- Contexto de producto para diseño: `PRODUCT.md`
- Churn: `docs/escenarios/churn/README.md`; mora: `docs/escenarios/mora/README.md`; pricing: `docs/escenarios/pricing/README.md`.
- Forecasting y compras: `docs/escenarios/inventario/README.md` (LightGBM, validación temporal y pantalla `/inventario`).

## Qué hay en esta base

| Pieza | Estado |
|---|---|
| `backend/contratos/` | Los tres contratos del plan (Alerta, Decision Package, API) como modelos Pydantic |
| `backend/plataforma/` | API FastAPI: datos de ejemplo sin fuente configurada; con fuente, reloj y barrido de churn; bitácora con huellas encadenadas, seguimiento comercial y eventos en vivo (SSE) |
| `backend/plataforma/datos_ejemplo.json` | 7 alertas y 1 Decision Package con cifras reales del kit al 2026-09-30, generadas por `backend/herramientas/generar_datos_ejemplo.py` |
| `backend/openapi.json` | Esquema exportado del que el frontend genera sus tipos |
| `frontend/` | Next.js 16: Bandeja, Detalle con anexos, Dictamen, seguimiento comercial y Bitácora |
| `backend/pricing/` | Simulación de precio ante alza de costo: CatBoost global de demanda, optimizador con margen mínimo por línea y `POST /pricing/simular` |
| `backend/agentes/` | Orquestador LangGraph para mora y churn: evidencia con consultas con nombre, Analista y Estratega con Claude, verificador de cifras, decisor de respaldo, pausa para aprobación y Ejecutor sandbox |
| `infra/db/` | Carga automática del kit en Postgres + pgvector y rol `centinela_ro` de solo lectura sobre las vistas `v_*` |
| `backend/inventario/` | Pronóstico mensual global por SKU/bodega, stock de seguridad ABC, compra adicional y reajustes exactos de OC; API y pantalla Inventario; proveedores separados de forecasting |

El Vigía implementado cubre churn. Falta detector automático de mora, agentes para los demás escenarios (guía en `docs/guia-agregar-escenario.md`), Chat y Configuración. La simulación ya tiene reloj y barrido de churn.

## Puesta en marcha

Requisitos: Docker, `uv` (Python 3.12+) y `pnpm` (Node 22).

1. Descomprima el kit del hackatón en `data/` (debe quedar `data/Kit_Equipos/datos/...`). El kit no se versiona.
2. `cp .env.example .env` y cambie las contraseñas. Si ya usa el puerto 5432, ponga `DB_PORT=5433`.
3. Todo en contenedores: `docker compose up --build` y abra http://localhost:3000.

Para desarrollar con recarga en caliente, levante solo la base y corra cada parte local:

- Base de datos: `docker compose up -d db`
- API: `cd backend && uv sync && uv run --env-file ../.env uvicorn plataforma.app:app --reload --port 8000` (sin `ANTHROPIC_API_KEY` y `DATABASE_URL` funciona todo menos el análisis de los agentes, que responde 503)
- Frontend: `cd frontend && pnpm install && pnpm dev`

La base se carga una sola vez, cuando el volumen está vacío. Para recargarla desde cero: `docker compose down -v` (borra los datos locales de Postgres).

## Verificación

- Backend: `cd backend && uv run pytest`
- Frontend: `cd frontend && pnpm typecheck && pnpm lint && pnpm build`

## Cambiar un contrato

1. Modifique el modelo en `backend/contratos/` y suba `version_schema` si el cambio no es compatible.
2. Regenere el esquema: `cd backend && uv run python -m plataforma.exportar_openapi`
3. Regenere los tipos del frontend: `cd frontend && pnpm gen:api`
4. Abra el PR avisando al equipo; nadie fusiona su propio cambio a un contrato.

## Ramas por responsable

Parta siempre de `main` y abra PR pequeños hacia `main`.

| Rol | Rama sugerida | Dónde trabaja |
|---|---|---|
| Negocio / PM | `pm/<tarea>` | Catálogo de reglas y acciones, casos de evaluación, guion de demo |
| Datos | `datos/<tarea>` | Reloj en la capa semántica, vistas nuevas, detectores (`backend/vigia/`), arnés de precisión |
| Backend agentes | `agentes/<tarea>` | Grafo LangGraph, Analista, Estratega, verificador, decisor Jev (`backend/agentes/`) |
| Backend plataforma | `plataforma/<tarea>` | API, persistencia en Postgres, guardrails, Ejecutor, Langfuse (`backend/plataforma/`) |
| Frontend | `frontend/<tarea>` | Pantallas en `frontend/src/` |

Commits en inglés. Secretos solo en `.env`.

## Notas de datos

- `centinela.fecha_corte()` del kit se ajusta en `infra/db/01_cargar_kit.sh` para que el rol de solo lectura pueda usar las vistas. Las vistas que se creen después necesitan su propio `GRANT SELECT ... TO centinela_ro`.
- Las trampas conocidas del kit (fuga de datos futuros con el reloj, estados que son foto del último día) están en la sección 5 del plan.
- Si la base ya existía antes de las vistas para agentes, aplíquelas una vez: `docker compose exec -T db psql -U centinela -d centinela < infra/db/02_vistas_agentes.sql`.
- Recorrido real de los agentes (gasta tokens): `cd backend && uv run --env-file ../.env python herramientas/probar_analisis.py A-0001`.
- Churn incluye deterioro parcial en Digest, migración y coincidencias por cohortes. Para bases existentes aplique `infra/db/06_churn_dimensiones.sql` con el rol de migración (Compose lo hace en `migraciones`).
- Pricing: entrene el modelo una vez por corte antes de simular, `cd backend && uv run python -m herramientas.pricing entrenar --kit ../data/Kit_Equipos --corte 2026-09-30` (queda en `backend/artifacts/pricing/<corte>/`, no versionado).
- Replay sin LLM: desde `backend`, `uv run python -m herramientas.evaluar_churn --kit ../data/Kit_Equipos --corte 2026-09-30`. Adapte `--kit` al directorio local del kit.
