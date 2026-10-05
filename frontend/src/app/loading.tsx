export default function Loading() {
  return <div role="status" aria-label="Cargando sección" className="mx-auto max-w-[1500px] space-y-7 p-4 py-8 lg:px-8"><div className="h-8 w-64 animate-pulse rounded-lg bg-line" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="surface h-36 animate-pulse" />)}</div><div className="surface h-80 animate-pulse" /><span className="sr-only">Cargando datos…</span></div>;
}
