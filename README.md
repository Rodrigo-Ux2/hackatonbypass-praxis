# Centinela

Aplicación para detectar deterioro comercial, investigar alertas con evidencia y preparar decisiones humanas sobre los datos sintéticos de Distribuidora Andina. Incluye simulación de precios y planificación de inventario. Hackatón By Paseo · octubre de 2026.

Estado contrastado el **2026-10-03** con el código de `main` (`908ef09`). Consulte [cumplimiento y pruebas](docs/cumplimiento-kit.md), [autoridades simuladas](docs/autoridad-y-planes-demo.md) y [demo de cinco minutos](docs/demo-cinco-minutos.md). La entrada general es [docs/README.md](docs/README.md).

## Funciones disponibles

| Escenario | Implementado | Acceso y límite principal |
|---|---|---|
| [Churn](docs/escenarios/churn/README.md) | Detector de cadencia y deterioro parcial, cohortes, investigación con agentes, propuesta, aprobación y seguimiento | Bandeja/Detalle; señales exploratorias en Digest. No confirma abandono ni causalidad. |
| [Mora](docs/escenarios/mora/README.md) | Vigía SQL de FIN-POL-004 (tendencia de pago, vencido por tramo, sobrecupo, concentración), modelo de riesgo de mora (ML) como evidencia, grafo de agentes y verificación de resultado a 7, 30 y 60 días | Detección al avanzar el reloj con `DATABASE_URL`; Bandeja, Digest y Detalle. Sin base de datos no detecta mora en vivo. |
| [Descuentos](docs/escenarios/descuentos/README.md) | Control semanal PASA/NO PASA por vendedor con COM-POL-002, alerta al gerente, evaluación de beneficio con Claude y medidas fijadas por la política | Pantalla `/descuentos`, Bandeja/Detalle y API. La evaluación de beneficio es contexto: no cambia el resultado ni las medidas. |
| [Ventas bajo costo](docs/escenarios/bajo-costo/README.md) | Aviso al gerente, pérdida facturada por vendedor y mini informe con margen bruto de 30 días; redacción con Claude y respaldo automático | Bandeja/Detalle y avisos en vivo; `/ventas/evaluar` se invoca después de facturar en la fuente. Incluido en la simulación. No requiere grafo de agentes ni JEV. |
| [Margen](docs/escenarios/margen/README.md) | Alza de costo sin revisión de precio en 10 días hábiles (OPE-POL-007), precio bajo la lista, caída del margen por línea atribuida con puente contable; agentes, medidas de política y aprobación | Pantalla `/margen`, Bandeja/Detalle y API. Una causa, una alerta; la recuperación se estima a volumen constante con banda de elasticidad declarada. |
| [Pricing](docs/escenarios/pricing/README.md) | CatBoost global, simulación ante nuevo costo, margen mínimo y estado VIABLE/INVIABLE | API, CLI, simulador en `/margen` y anexo del flujo de margen. La elasticidad fuera del soporte es un supuesto explícito. |
| [Quiebre de stock](docs/escenarios/quiebre/README.md) | Cobertura y orden retrasada de OPE-POL-007 cada día, quiebre proyectado con LightGBM, opciones de proveedor (expeditar, cambiar, puente) con riesgo-beneficio y margen, evaluadas por JEV | Bandeja/Detalle, sección de riesgo en `/inventario` y API. El costo de un proveedor alterno es una estimación, no una cotización. |
| [Inventario](docs/escenarios/inventario/README.md) | LightGBM global, pronóstico mensual y propuestas de compra/reajuste de OC | Pantalla `/inventario`, API y CLI; no modifica órdenes. Su pronóstico alimenta el control de quiebre de stock. |

La interfaz tiene Bandeja, Detalle, planes y ofertas versionadas, tareas, seguimiento, cierre de episodios de cliente, Bitácora, Cartera, Inventario, Descuentos, Margen, Chat y Configuración. Churn, cartera, descuentos, margen y quiebre de stock recorren el flujo de evidencia y decisión humana; el Analista y el Estratega reciben como criterio las decisiones previas de la gerencia en casos parecidos (aprobadas, editadas o rechazadas con motivo clasificado) y su resultado verificado, sin que eso prevalezca sobre la política. Ventas bajo costo tiene informe y acuse de revisión propios. Las políticas admiten catálogo y pgvector, con las [limitaciones actuales por tipo de alerta](docs/estado-y-pendientes.md).

## Arranque con Docker Compose

1. Descomprime el kit en `data/Kit_Equipos` o ajusta `KIT_DIR` a la carpeta que contiene `datos/sql` y `datos/csv`.
2. Copia `.env.example` a `.env`, cambia las contraseñas y ajusta `DB_PORT` si 5432 está ocupado.
3. Desde la raíz:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Edita .env antes de continuar.
docker compose up --build
```

Abre la aplicación en [localhost:3000](http://localhost:3000) y la API en [localhost:8000/docs](http://localhost:8000/docs). Compose inicia la base, ejecuta migraciones y arranca API/frontend. La carga del kit solo ocurre al crear un volumen vacío.

**Pricing e inventario requieren entrenamiento previo.** Los artefactos no están en Git ni en la imagen; se montan desde `backend/artifacts/`. Las guías de cada escenario incluyen comandos. Sin ellos, los endpoints correspondientes responden 503.

**El catálogo de políticas también es requisito de arranque.** El directorio configurado en `POLITICAS_DIR` debe existir y contener JSONL válido antes de iniciar la API: los agentes cargan el catálogo durante la importación, por lo que una ruta ausente o inválida puede impedir el arranque, en vez de limitarse a que `/politicas` responda 503. Docker Compose monta el catálogo predeterminado; valida cualquier catálogo alternativo antes de desplegarlo.

Para desarrollo local, modo CSV sin Postgres, variables y solución de errores, sigue [Operación y validación](docs/operacion-y-validacion.md). Con una fuente configurada, la API opera al último día con datos (2026-09-30): al arrancar lleva allí el estado y detecta las alertas de ese corte, y el botón «Revisar datos» repite la revisión; sin fuente, se cargan los ejemplos al 2026-09-30. Churn, descuentos, margen, ventas bajo costo y pricing admiten CSV o PostgreSQL; inventario y quiebre necesitan los CSV de inventario. La detección de cartera en la API y `/cartera/control` requieren `DATABASE_URL`. El análisis con agentes necesita una fuente y `ANTHROPIC_API_KEY`; el chat necesita una fuente: con Claude responde con herramientas de solo lectura (políticas vectorizadas, consultas fijas, alertas y controles), verifica sus cifras y rechaza temas ajenos al negocio; sin modelo, usa el selector local de consultas.

## Estructura

| Ruta | Responsabilidad |
|---|---|
| `backend/datos/`, `backend/vigia/` | Snapshots al corte, reglas de churn, cartera, descuentos, margen, quiebre y ventas bajo costo; verificación de resultados de churn/cartera |
| `backend/agentes/` | Investigación, verificación, propuestas, JEV con respaldo y ejecución sandbox |
| `backend/pricing/`, `backend/inventario/` | Modelos globales y cálculos de decisión determinísticos |
| `backend/precios/` | Módulo independiente de precios y descuentos (detectores, modelo de precio, grafo de agentes y guardrails), todavía no conectado a la API; ver [docs/modulo-precios.md](docs/modulo-precios.md) |
| `backend/contratos/` | Modelos Pydantic; fuente de los contratos publicados |
| `backend/plataforma/` | FastAPI, reloj, persistencia opcional, trabajos, SSE y bitácora |
| `backend/herramientas/` | Entrenamiento, simulación, replay, migración y exportación de OpenAPI |
| `frontend/` | Next.js 16, React 19, Tailwind 4 y Recharts |
| `infra/db/` | Inicialización, roles y vistas PostgreSQL; scripts `01` a `08` |
| `docs/` | Arquitectura, datos, contratos, operación y escenarios |

## Desarrollo y comprobaciones

Python 3.12+ con `uv`; Node y pnpm según [frontend/README.md](frontend/README.md). `backend/uv.lock` y `frontend/pnpm-lock.yaml` fijan dependencias. CatBoost y LightGBM conviven con `pandas>=2.2,<3`.

```powershell
Set-Location backend
uv sync --locked
uv run pytest -q
Set-Location ../frontend
corepack pnpm install --frozen-lockfile
corepack pnpm typecheck
corepack pnpm lint
```

Al cambiar Pydantic, regenera `backend/openapi.json` y `frontend/src/lib/api-tipos.ts`; consulta [Contratos y API](docs/contratos-y-api.md). Commits en inglés y secretos solo en variables de entorno. Cambios de contratos deben avisarse a sus consumidores.

## Contexto

- [Arquitectura actual](docs/arquitectura-actual.md), [datos y políticas](docs/datos-y-politicas.md) y [contexto de producto](PRODUCT.md).
- Demo de mora con el reloj: `POST /simulacion/reiniciar?dia=2026-07-01` y avanzar día a día; el replay archivado detecta la tendencia de C0496 el 2026-07-09. Con `DATABASE_URL`, fuente disponible y `ANTHROPIC_API_KEY`, se programa su análisis; llegar a propuesta depende de que modelos, evidencia y verificación respondan correctamente.
- [Material original del reto](<Hackathon By Paseo.pptx.md>): requisitos de la organización, no inventario de funciones construidas.
- `diagrama_mvp.mmd` y `Diagrama general Hacakthon.json` conservan diseños anteriores; el diagrama actualizado está en la arquitectura actual.

Todos los datos del kit son sintéticos. Exposición histórica, ganancia simulada y efecto causal de una acción son conceptos distintos; cada escenario documenta sus supuestos y límites.
