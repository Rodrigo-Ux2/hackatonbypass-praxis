# Módulo de precios y descuentos

Responsable: Lucas Espinoza (Val). Rama: `precios/control-descuentos`. Código: `backend/precios/`.

Vigila el margen y los descuentos, propone un precio nuevo y el descuento máximo por segmento cuando el costo del proveedor sube, y deja la decisión al humano. Produce los contratos de `backend/contratos/` (Alerta, ConsultaRegistrada, DecisionPackage) sin cambiarlos.

## Qué detecta al 2026-09-30

| Alerta | Tipo | Severidad | Impacto | Desde cuándo la ve el reloj |
|---|---|---|---|---|
| PR08 subió 25% el costo de P0001, P0006, P0011 y P0021; P0006 se vende bajo el costo | `alza_costo_sin_ajuste` (`proveedor:PR08`) | crítica | $44,7 M de margen perdido | 2026-08-17, primer día hábil después del alza |
| V03 lleva 14 semanas con 316 líneas sobre el tope sin aprobación | `descuento_fuera_politica` (`vendedor:V03`) | crítica | $8,1 M de descuento en exceso | 2026-07-08, al cumplir 2 semanas |
| P0097 vendido 37,95% bajo la lista en 42 líneas, todas bajo el costo (candidato a oculto) | `precio_fuera_lista` (`sku:P0097:precio`) | crítica | $4,8 M de diferencia | desde 2026-09-01 |

Solo esas tres van a la Bandeja. La deriva mensual de costos de otros 20 proveedores (más de 5% acumulado desde la lista de enero, sin un salto) va al Digest: incumple OPE-POL-007 §4, pero no es urgente. Las ventas bajo costo se atribuyen a su causa y se fusionan por `clave_causa` con la alerta de esa causa.

## Cómo encaja con el plan

| Capa del plan | En este módulo | Archivo |
|---|---|---|
| 1. Datos | 6 vistas nuevas de solo lectura para `centinela_ro`, sin nombres de personas | `infra/db/02_vistas_precios.sql` |
| Consultas con nombre | 17 consultas del catálogo + el cálculo del modelo, todas como `ConsultaRegistrada` con `query_id` y `sql_hash`; filtran por la fecha de corte que reciben (sin fuga de futuro) | `precios/consultas.py` |
| 3. Vigía | 4 detectores determinísticos y fusión por `clave_causa` | `precios/detectores.py` |
| 4. Orquestador | Grafo LangGraph: evidencia → analista ⇄ verificador (1 reintento) → estrategia → paquete | `precios/grafo.py`, `precios/agentes.py` |
| Motor de impacto | Elasticidad por línea (log-log con efectos fijos + a priori) y opciones de precio A/B/C/D; descuento máximo por segmento | `precios/modelo.py`, `precios/acciones.py` |
| 5. Decisión y ejecución | Catálogo de acciones, guardrails de `editar`, efectos en borrador con clave de idempotencia | `precios/acciones.py`, `precios/ejecutor.py` |
| Chat | Disparador 2: «¿la ganancia está en peligro?» con cifras y `query_id` (forma de `chat_fin`) | `precios/chat.py` |
| Fachada | Lo que llaman plataforma y agentes | `precios/servicio.py` |

El modelo de lenguaje es Claude Sonnet 5.5 (`claude-sonnet-5-5`, ADR-04). No calcula nada: recibe evidencia delimitada como datos y su texto pasa por el verificador de cifras. Sin `ANTHROPIC_API_KEY`, o si falla dos veces, se usa una plantilla que también pasa por el verificador.

## Decisión del gerente

| Lo que quiere el gerente | Contrato actual | Función |
|---|---|---|
| Sí | `aprobar` + `accion_id` | `ModuloPrecios.efectos()` da las filas para el sandbox |
| No | `rechazar` + motivo | sin efecto |
| Ajustar el precio o los topes | `editar` + `parametros` (`precios`, `alza_maxima_pct`, `margen_objetivo_pct`) | `ModuloPrecios.editar()` recalcula y aplica guardrails |
| Volver al paso de estrategia | falta una ruta en la API (por ejemplo `POST /alertas/{id}/regenerar`) | `ModuloPrecios.regenerar()` sube `version_paquete` |

## Probar

Requisitos: `uv`, y el kit descomprimido en `data/Kit_Equipos/` (como dice el README).

```bash
cd backend
uv sync
uv run pytest                                  # 33 pruebas: 11 de la base + 22 del módulo
uv run python herramientas/generar_datos_precios.py --combinar
CENTINELA_DATOS=plataforma/datos_precios.json uv run uvicorn plataforma.app:app --reload --port 8000
cd ../frontend && pnpm install && pnpm dev      # http://localhost:3000
```

Para correr contra Postgres en lugar de los CSV, defina `DATABASE_URL` con el rol `centinela_ro` (`docker compose up -d db`; las vistas nuevas se crean solas si el volumen está vacío; si ya existía: `docker compose down -v`). Se comprobó que DuckDB y Postgres dan las mismas alertas y montos.

## Pendientes para otros roles

- **Plataforma:** llamar a `ModuloPrecios.detectar(fecha)` desde `/simulacion/avanzar` y `proponer()` en segundo plano; ruta para `regenerar`; tablas sandbox `precio_lista_borrador`, `descuento_maximo_borrador`, `revision_vendedor`, `regla_cotizador`, `tarea`.
- **Agentes:** montar los nodos de `precios/grafo.py` como subgrafo con el checkpointer; reemplazar `politicas.para_alerta` por el RAG en pgvector; decisor Jev (`recomendacion.decisor` queda vacío).
- **Datos:** fusionar las vistas de `02_vistas_precios.sql` con `04_vistas_centinela.sql` si lo prefieren; el motor de riesgo global puede reutilizar `detectores.fusionar`.
- **Negocio/PM:** revisar el catálogo de acciones y los umbrales de `precios/config.py` (alza máxima de una vez 20%, colchón de margen 1 punto).

## Límites conocidos

- El dataset es sintético y la demanda no reacciona al precio: la elasticidad estimada en Hogar es −0,12 (error 0,18) y en Bebidas y Aseo sale positiva, así que el modelo se apoya en el a priori de −1,0 y proyecta caídas de volumen pequeñas.
- `pedidos.estado` es una foto del último día (plan 5.1): se excluyen los cancelados igual que `v_ventas`.
