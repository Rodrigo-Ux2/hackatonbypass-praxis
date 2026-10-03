# Centinela · frontend

Interfaz Next.js 16.3.8 (App Router) con React 19.2.8, Tailwind 4 y Recharts, según `package.json`. Contexto contrastado el 2026-10-03 con `main` (`908ef09`). Antes de editar código, lee [AGENTS.md](AGENTS.md); esta versión requiere consultar sus guías locales.

## Pantallas actuales

| Ruta | Función |
|---|---|
| `/` | Entrada que redirige a Bandeja |
| `/bandeja` | Memorando del día, tres decisiones de mayor valor y lista de expedientes; pérdidas facturadas separadas de exposición |
| `/bandeja/[id]` | Evidencia, agentes, dictamen, ofertas/tareas; contactos de churn, resultados de churn/cartera e informe de bajo costo según tipo |
| `/bitacora` | Eventos e integridad de la cadena |
| `/cartera` | Decisiones financieras, tramos, cupo, concentración, tendencia y avisos rutinarios; requiere PostgreSQL |
| `/inventario` | Riesgo de quiebre al reloj y plan mensual con filtros/reajustes de OC; 20 combinaciones por página |
| `/descuentos` | Control semanal PASA/NO PASA por vendedor y enlace al expediente |
| `/margen` | Control de margen, revisión de precios, puente contable y simulador de pricing |
| `/chat` | Consultas de solo lectura con respuesta SSE y evidencia; proxy Next en `/api/chat` |
| `/config` | Reglas de referencia, autoridades y autonomía Propone |

La navegación incluye todas las pantallas anteriores. Los avisos rutinarios de cartera viven en Cartera; los que requieren decisión aparecen también en Bandeja. El expediente permite revisar versiones y ofertas comerciales, aprobar artefactos sandbox y registrar tareas. El cierre manual con evidencia está limitado a churn/mora creciente; las notificaciones de bajo costo tienen acuse de revisión. Pricing está integrado en Margen, sin ruta `/pricing` propia. El plan de inventario necesita artefacto; el control de quiebre puede recurrir al promedio histórico y lo declara.

## Ejecutar y verificar

Usa Node 22 o un runtime compatible con las dependencias fijadas; `package.json` declara pnpm 11.23.0. Desde esta carpeta:

```powershell
corepack pnpm install --frozen-lockfile
corepack pnpm dev
corepack pnpm typecheck
corepack pnpm lint
corepack pnpm build
```

El servidor de desarrollo se abre en `http://localhost:3000`. La API debe estar levantada para cargar datos. El build usa `next/font/google` para Source Sans 3 y Courier Prime y puede requerir red.

## Conexión y contratos

- `API_URL`: peticiones desde el servidor Next; por defecto `http://localhost:8000`.
- `NEXT_PUBLIC_API_URL`: navegador, principalmente SSE; se fija al compilar.
- Compose configura `API_URL=http://api:8000` y la URL pública `http://localhost:8000`.
- `corepack pnpm gen:api` genera `src/lib/api-tipos.ts` desde `../backend/openapi.json`. No editar ese archivo manualmente.

Las mutaciones del flujo de alertas pasan por acciones de servidor en `src/app/acciones.ts`; SSE actualiza pasos/estado y avisos de bajo costo. Inventario usa un formulario GET con su propio corte, inicializado desde el reloj. Su sección de riesgo usa siempre el reloj. El simulador de Margen también exige el corte del reloj.

«Seguimiento comercial» guarda contactos y observaciones. «Qué pasó después» muestra `DetalleAlerta.verificaciones` desde la ejecución, a 7/30/60 días; los horizontes fuera del kit se rotulan no observables sin inventar un resultado de API.

## Diseño y contexto

[PRODUCT.md](../PRODUCT.md) describe usuarios y límites actuales. Los tokens están en `src/app/globals.css`; el contrato visual de la Bandeja vive en [la guía de superficie](../.impeccable/surfaces/frontend-src-app-bandeja-page-tsx.md). El diseño de expediente aplica a alertas; inventario conserva sus tokens con una estructura de planificación.

Los informes históricos registran tipos, lint y build aprobados en sus respectivas revisiones. No se ejecutaron de nuevo en esta actualización documental: `node_modules` no está instalado en el checkout. Consulta [cumplimiento](../docs/cumplimiento-kit.md) para la procedencia y [operación](../docs/operacion-y-validacion.md) para reproducirlos. No hay auditoría completa de accesibilidad.
