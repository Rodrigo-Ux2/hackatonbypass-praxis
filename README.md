# Centinela

Sistema de agentes que vigila los datos de una distribuidora, detecta problemas antes de que cuesten dinero, los explica con evidencia y propone una acción que un humano aprueba. Hackatón By Paseo · On Business AI School · octubre de 2026.

- Plan de implementación y contratos: `docs/plan-implementacion.md`
- Diagrama del MVP (importable en draw.io): `diagrama_mvp.mmd`
- Contexto de producto para diseño: `PRODUCT.md`

## Qué hay en esta base

| Pieza | Estado |
|---|---|
| `backend/contratos/` | Los tres contratos del plan (Alerta, Decision Package, API) como modelos Pydantic |
| `backend/plataforma/` | API FastAPI con todos los endpoints del contrato sirviendo datos de ejemplo, bitácora con huellas encadenadas y eventos en vivo (SSE) |
| `backend/plataforma/datos_ejemplo.json` | 7 alertas y 1 Decision Package con cifras reales del kit al 2026-09-30, generadas por `backend/herramientas/generar_datos_ejemplo.py` |
| `backend/openapi.json` | Esquema exportado del que el frontend genera sus tipos |
| `frontend/` | Next.js 16: Bandeja, Detalle con anexos y Dictamen (aprobar/rechazar con sello), Bitácora |
| `backend/agentes/` | Orquestador LangGraph para mora creciente: evidencia con consultas con nombre y modelo de riesgo de mora (ML), Analista y Estratega con Claude, verificador de cifras, decisor de respaldo, pausa para aprobación y Ejecutor sandbox |
| `backend/vigia/` | Detectores de cartera de FIN-POL-004 (tendencia de pago, vencido por tramo, sobrecupo, concentración) y verificación de resultado a 7, 30 y 60 días; corren al avanzar el reloj, las alertas de Bandeja se analizan solas y las del Digest con el botón |
| `infra/db/` | Carga automática del kit en Postgres + pgvector y rol `centinela_ro` de solo lectura sobre las vistas `v_*` |

Todavía no existen (cada responsable los crea en su rama): detectores y agentes para los demás escenarios (guía en `docs/guia-agregar-escenario.md`), Chat, Configuración, reloj sobre la base de datos.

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
- Demo de mora con el reloj: `POST /simulacion/reiniciar?dia=2026-07-01` y avanzar día a día; con `DATABASE_URL` la alerta de C0496 aparece el 2026-07-09 y, con `ANTHROPIC_API_KEY`, llega sola a propuesta.
- Recorrido real de los agentes (gasta tokens): `cd backend && uv run --env-file ../.env python herramientas/probar_analisis.py A-0001`.
