import Link from "next/link";
import type { ReactNode } from "react";

import { CabeceraControl } from "@/componentes/control";
import { api, type Bitacora } from "@/lib/api";
import { contar, formatoFechaHora } from "@/lib/formato";

const TIPO_EVENTO: Record<string, string> = {
  consumo_ia: "Consumo de IA registrado",
  cambio_estado: "Cambio de estado",
  decision_humana: "Decisión humana",
  reloj_avanzado: "Corte de datos actualizado",
  simulacion_reiniciada: "Estado reiniciado",
  oferta_simulada: "Oferta preparada",
  pricing_simulado: "Precio evaluado",
  paquete_generado: "Propuesta de los agentes",
  evidencia_insuficiente: "Evidencia insuficiente",
  error_agente: "Error de los agentes",
  decisor_no_disponible: "Decisor sin respuesta",
  accion_ejecutada: "Acción ejecutada en borrador",
  accion_bloqueada: "Acción bloqueada por guardrails",
  rechazo_memorizado: "Motivo de rechazo guardado",
};

const trazo = { fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" } as const;

/** Tono e ícono por familia de evento: decisiones en marino, problemas en rojo, ejecuciones en verde. */
const ESTILO: Record<string, { tono: string; icono: ReactNode }> = {
  decision_humana: { tono: "bg-marino text-papel", icono: <path d="m5 10.5 3.2 3L15 6.5" {...trazo} /> },
  rechazo_memorizado: { tono: "bg-marino-suave text-marino", icono: <path d="M4 5h12v8H8l-4 3z" {...trazo} /> },
  paquete_generado: { tono: "bg-marino-suave text-marino", icono: <><circle cx="10" cy="10" r="6.5" {...trazo} /><path d="M10 7v3l2 1.5" {...trazo} /></> },
  accion_ejecutada: { tono: "bg-exito-suave text-exito", icono: <path d="M4 10h9M10 6l4 4-4 4" {...trazo} /> },
  error_agente: { tono: "bg-rechazo-suave text-rechazo", icono: <path d="M10 4v7M10 14.5v.5" {...trazo} /> },
  accion_bloqueada: { tono: "bg-rechazo-suave text-rechazo", icono: <><circle cx="10" cy="10" r="6.5" {...trazo} /><path d="m5.5 14.5 9-9" {...trazo} /></> },
  evidencia_insuficiente: { tono: "bg-ambar-suave text-ambar-tinta", icono: <path d="M10 4v7M10 14.5v.5" {...trazo} /> },
  decisor_no_disponible: { tono: "bg-ambar-suave text-ambar-tinta", icono: <path d="M10 4v7M10 14.5v.5" {...trazo} /> },
  reloj_avanzado: { tono: "bg-linea-suave text-tinta-2", icono: <><circle cx="10" cy="10" r="6.5" {...trazo} /><path d="M10 6.5V10l2.5 1.5" {...trazo} /></> },
};
const ESTILO_BASE = { tono: "bg-linea-suave text-tinta-2", icono: <circle cx="10" cy="10" r="2.5" {...trazo} /> };

function resumen(datos: Record<string, unknown>): string {
  if ("hacia" in datos) return `${datos.desde} → ${datos.hacia}${datos.actor ? ` por ${datos.actor}` : ""}`;
  if ("decision" in datos) {
    const motivo = datos.motivo ? `: «${datos.motivo}»` : "";
    return `${datos.decision} ${datos.accion_id ?? ""} (${datos.usuario})${motivo}`;
  }
  if ("fecha_simulada" in datos) return `datos al ${datos.fecha_simulada}`;
  return Object.entries(datos)
    .filter(([, v]) => v !== null && v !== undefined && typeof v !== "object")
    .map(([k, v]) => `${k.replaceAll("_", " ")}: ${v}`)
    .join(" · ");
}

const nombreEvento = (tipo: string) => TIPO_EVENTO[tipo] ?? tipo.charAt(0).toUpperCase() + tipo.slice(1).replaceAll("_", " ");

export default async function PaginaBitacora({ searchParams }: PageProps<"/bitacora">) {
  const { tipo } = await searchParams;
  const { integra, eventos } = await api<Bitacora>("/bitacora");
  const conteo = new Map<string, number>();
  eventos.forEach((e) => conteo.set(e.tipo, (conteo.get(e.tipo) ?? 0) + 1));
  const filtro = typeof tipo === "string" && conteo.has(tipo) ? tipo : null;
  const recientes = [...eventos].reverse().filter((e) => !filtro || e.tipo === filtro);
  const chip = (activo: boolean) =>
    `inline-flex min-h-9 items-center gap-1.5 rounded-doc border px-3 text-[14px] no-underline transition-colors duration-150 ease-[var(--ease-salida)] ${
      activo ? "border-marino bg-marino text-papel" : "border-linea bg-papel text-tinta-2 hover:border-tinta-3"}`;

  return (
    <main className="mx-auto max-w-[1080px] space-y-6 px-4 py-8 lg:px-8">
      <CabeceraControl titulo="Bitácora" politicas={["Auditoría encadenada"]}
        nota="Todo lo que hicieron la detección automática, los agentes y las personas. Cada evento guarda la huella del anterior: cualquier cambio posterior rompe la cadena." />

      <p role="status" className={`flex items-center gap-2 rounded-doc border px-4 py-3 text-[15px] ${
        integra ? "border-exito/30 bg-exito-suave text-exito" : "border-rechazo/40 bg-rechazo-suave font-semibold text-rechazo"}`}>
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20">
          {integra ? <path d="m5 10.5 3.2 3L15 6.5" {...trazo} /> : <path d="m6 6 8 8M14 6l-8 8" {...trazo} />}
        </svg>
        {integra ? `Cadena íntegra · ${contar(eventos.length, "evento")}` : "La cadena de huellas no coincide: la bitácora fue alterada"}
      </p>

      {eventos.length > 0 && (
        <nav aria-label="Filtrar por tipo de evento" className="flex flex-wrap gap-2">
          <Link href="/bitacora" className={chip(!filtro)} aria-current={!filtro ? "page" : undefined}>Todos</Link>
          {[...conteo].map(([t, n]) => (
            <Link key={t} href={`/bitacora?tipo=${encodeURIComponent(t)}`} className={chip(filtro === t)} aria-current={filtro === t ? "page" : undefined}>
              {nombreEvento(t)} <span className="cifra opacity-70">{n}</span>
            </Link>
          ))}
        </nav>
      )}

      {recientes.length === 0 ? (
        <p className="rounded-doc border border-dashed border-linea px-4 py-8 text-[16px] text-tinta-2">
          Sin eventos todavía.
        </p>
      ) : (
        <ol className="relative space-y-3 before:absolute before:top-2 before:bottom-2 before:left-[19px] before:w-px before:bg-linea">
          {recientes.map((e) => {
            const estilo = ESTILO[e.tipo] ?? ESTILO_BASE;
            return (
              <li key={e.secuencia} className="relative flex gap-4">
                <span aria-hidden className={`z-[1] grid size-10 shrink-0 place-items-center rounded-full ${estilo.tono}`}>
                  <svg width="18" height="18" viewBox="0 0 20 20">{estilo.icono}</svg>
                </span>
                <div className="min-w-0 flex-1 rounded-doc border border-linea bg-papel px-4 py-3">
                  <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="font-semibold text-tinta">{nombreEvento(e.tipo)}</span>
                    {e.alert_id && <Link href={`/bandeja/${e.alert_id}`} className="text-[14px] text-marino underline">{e.alert_id}</Link>}
                    <time dateTime={e.en} className="ml-auto text-[13px] text-tinta-3">{formatoFechaHora(e.en)}</time>
                  </p>
                  {resumen(e.datos) && <p className="mt-1 text-[15px] [overflow-wrap:anywhere] text-tinta-2">{resumen(e.datos)}</p>}
                  <p className="mt-1 text-[12px] text-tinta-3" title={e.huella}>N.º {e.secuencia} · huella {e.huella.slice(0, 10)}</p>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </main>
  );
}
