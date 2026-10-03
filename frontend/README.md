# Centinela · frontend

Interfaz Next.js 16 (App Router) con React 19, Tailwind 4 y Recharts. Contexto actualizado el 2026-10-03. Antes de editar código, lee [AGENTS.md](AGENTS.md); esta versión requiere consultar sus guías locales.

## Pantallas actuales

| Ruta | Función |
|---|---|
| `/` | Entrada que redirige a Bandeja |
| `/bandeja` | Expedientes, filtros, exposición y Digest |
| `/bandeja/[id]` | Evidencia, pasos del análisis, dictamen y seguimiento de churn |
| `/bitacora` | Eventos e integridad de la cadena |
| `/inventario` | Pronóstico/plan mensual, filtros y reajustes de OC; 20 combinaciones por página |

La navegación incluye Bandeja, Bitácora, Cartera, Inventario, Descuentos, Chat (`/chat`) y Configuración (`/config`). El expediente permite revisar versiones y ofertas, aprobar artefactos sandbox, registrar tareas y cerrar episodios con evidencia. La pantalla de pricing sigue pendiente. Inventario necesita un artefacto entrenado; muestra el error del backend cuando falta, sin predicciones de muestra.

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

Las mutaciones del flujo de alertas pasan por acciones de servidor en `src/app/acciones.ts`; SSE actualiza pasos/estado. Inventario usa un formulario GET con su propio corte, inicializado desde el reloj cuando no se suministra.

## Diseño y contexto

[PRODUCT.md](../PRODUCT.md) describe usuarios y límites actuales. Los tokens están en `src/app/globals.css`; el contrato visual de la Bandeja vive en [la guía de superficie](../.impeccable/surfaces/frontend-src-app-bandeja-page-tsx.md). El diseño de expediente aplica a alertas; inventario conserva sus tokens con una estructura de planificación.

La revisión de integración pasó typecheck y lint. No equivale a una auditoría visual, de accesibilidad o a un build de producción. Consulta [operación](../docs/operacion-y-validacion.md) y [contratos](../docs/contratos-y-api.md) para el entorno completo.
