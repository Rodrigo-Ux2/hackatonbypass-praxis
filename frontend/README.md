# Centinela · frontend

Next.js 16 (App Router, Turbopack) + Tailwind 4 + Recharts. Lea `AGENTS.md` antes de escribir código: esta versión de Next.js cambia APIs respecto a versiones anteriores.

- `pnpm dev`: servidor de desarrollo en http://localhost:3000 (necesita la API en `API_URL`, por defecto http://localhost:8000).
- `pnpm gen:api`: regenera `src/lib/api-tipos.ts` desde `../backend/openapi.json`.
- `pnpm typecheck`, `pnpm lint`, `pnpm build`.

Variables: `API_URL` (servidor, para leer la API) y `NEXT_PUBLIC_API_URL` (navegador, para los eventos en vivo; se fija al compilar).

Dirección visual: expediente de comité. El contrato de diseño está en `../.impeccable/surfaces/`.
