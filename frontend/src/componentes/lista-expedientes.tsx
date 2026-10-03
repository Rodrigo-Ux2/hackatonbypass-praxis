"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { Estado, Severidad } from "@/componentes/etiquetas";
import { IconoTipo } from "@/componentes/iconos";
import type { Alerta } from "@/lib/api";
import { agruparDigest } from "@/lib/digest";
import { ETIQUETA_IMPACTO, ETIQUETA_TIPO, formatoFechaCorta, formatoPesos, porDecidir } from "@/lib/formato";

const GRAVEDAD = ["baja", "media", "alta", "critica"];

const ORDENES = {
  urgencia: { nombre: "Más urgentes", comparar: (a: Alerta, b: Alerta) =>
    GRAVEDAD.indexOf(b.severidad) - GRAVEDAD.indexOf(a.severidad) || (b.impacto.monto_cop ?? 0) - (a.impacto.monto_cop ?? 0) },
  monto: { nombre: "Mayor monto", comparar: (a: Alerta, b: Alerta) => (b.impacto.monto_cop ?? -1) - (a.impacto.monto_cop ?? -1) },
  recientes: { nombre: "Más recientes", comparar: (a: Alerta, b: Alerta) => b.fecha_simulada.localeCompare(a.fecha_simulada) },
};
type Orden = keyof typeof ORDENES;
type Pestana = "pendientes" | "decididos" | "rutinarios";

function Tarjeta({ alerta, abierta }: { alerta: Alerta; abierta: boolean }) {
  return (
    <li>
      <Link
        href={`/bandeja/${alerta.alert_id}`}
        aria-current={abierta ? "page" : undefined}
        className={`group block rounded-doc border bg-papel p-4 no-underline transition-[border-color,box-shadow] duration-150 ease-[var(--ease-salida)] ${
          abierta
            ? "border-ambar shadow-[0_0_0_1px_var(--ambar),0_6px_16px_-10px_rgba(15,35,65,0.35)]"
            : "border-linea hover:border-tinta-3"
        }`}
      >
        <span className="flex items-center gap-2">
          <Severidad nivel={alerta.severidad} />
          <span className="text-[13px] text-tinta-3">{alerta.alert_id}</span>
          <span className="ml-auto text-[13px] text-tinta-3">{formatoFechaCorta(alerta.fecha_simulada)}</span>
        </span>
        <span className="mt-3 flex gap-2.5">
          <IconoTipo tipo={alerta.tipo} className="mt-0.5 text-tinta-2" />
          <span className="min-w-0">
            <span className="block text-[15px] leading-snug font-semibold text-tinta">
              {ETIQUETA_TIPO[alerta.tipo] ?? alerta.tipo} · {alerta.entidad.etiqueta}
            </span>
            <span className="mt-1 line-clamp-2 block text-[14px] leading-snug text-tinta-2">{alerta.titulo}</span>
          </span>
        </span>
        <span className="mt-3 flex items-baseline gap-2 pl-[30px]">
          <span className={`cifra font-display text-[18px] font-semibold tracking-[-0.01em] ${alerta.impacto.monto_cop == null ? "text-tinta-3" : "text-tinta"}`}>
            {formatoPesos(alerta.impacto.monto_cop)}
          </span>
          {alerta.impacto.monto_cop != null && (
            <span className="text-[13px] text-tinta-3">{ETIQUETA_IMPACTO[alerta.impacto.tipo_impacto]}</span>
          )}
          <span className="ml-auto text-[13px]">
            {alerta.tipo === "venta_bajo_costo"
              ? <span className="text-tinta-2">{alerta.estado_episodio === "cerrado" ? "Revisada" : "Por revisar"}</span>
              : <Estado estado={alerta.estado} />}
          </span>
        </span>
      </Link>
    </li>
  );
}

export function ListaExpedientes({ bandeja, digest }: { bandeja: Alerta[]; digest: Alerta[] }) {
  const ruta = usePathname();
  const abierta = (a: Alerta) => ruta === `/bandeja/${a.alert_id}`;
  const cerrada = (a: Alerta) => !porDecidir(a.estado) || a.cerrada_por_recompra || a.estado_episodio === "cerrado";
  const listas: Record<Pestana, Alerta[]> = {
    pendientes: bandeja.filter((a) => !cerrada(a)),
    decididos: bandeja.filter(cerrada),
    rutinarios: digest,
  };
  const grupos = agruparDigest(digest);
  const [pestana, setPestana] = useState<Pestana>(
    () => (Object.keys(listas) as Pestana[]).find((p) => listas[p].some(abierta)) ?? "pendientes",
  );
  const [orden, setOrden] = useState<Orden>("urgencia");
  const nombres: Record<Pestana, string> = { pendientes: "Por decidir", decididos: "Decididos", rutinarios: "Rutinarios" };

  return (
    <div className="px-4 pt-5 pb-6 lg:px-5">
      <div role="tablist" aria-label="Expedientes" className="grid grid-cols-3 gap-1 rounded-doc bg-linea-suave p-1">
        {(Object.keys(nombres) as Pestana[]).map((p) => (
          <button
            key={p}
            type="button"
            role="tab"
            id={`pestana-${p}`}
            aria-selected={pestana === p}
            aria-controls="lista-pestana"
            onClick={() => setPestana(p)}
            className={`min-h-10 rounded-doc px-2 text-[14px] transition-colors duration-150 ease-[var(--ease-salida)] ${
              pestana === p ? "bg-papel font-semibold text-tinta shadow-[0_1px_2px_rgba(15,35,65,0.12)]" : "text-tinta-2 hover:text-tinta"
            }`}
          >
            {nombres[p]} <span className="cifra text-tinta-3">{p === "rutinarios" ? grupos.length : listas[p].length}</span>
          </button>
        ))}
      </div>

      <div id="lista-pestana" role="tabpanel" aria-labelledby={`pestana-${pestana}`}>
        {pestana !== "rutinarios" && (
          <>
            <div className="mt-4 mb-3 flex items-center justify-between gap-3">
              <h2 className="text-[15px] font-semibold text-tinta">{nombres[pestana]}</h2>
              <label className="flex items-center gap-2 text-[14px] text-tinta-2">
                <span className="sr-only">Ordenar por</span>
                <select
                  value={orden}
                  onChange={(e) => setOrden(e.target.value as Orden)}
                  className="min-h-10 rounded-doc border border-linea bg-papel px-2 text-[14px] text-tinta"
                >
                  {(Object.keys(ORDENES) as Orden[]).map((o) => <option key={o} value={o}>{ORDENES[o].nombre}</option>)}
                </select>
              </label>
            </div>
            {listas[pestana].length === 0 ? (
              <p className="rounded-doc border border-dashed border-linea px-4 py-6 text-[15px] text-tinta-2">
                {pestana === "pendientes"
                  ? "No hay expedientes por decidir a esta fecha. Avance el reloj para que los vigías revisen el día siguiente."
                  : "Todavía no hay expedientes decididos."}
              </p>
            ) : (
              <ol className="space-y-2.5">
                {[...listas[pestana]].sort(ORDENES[orden].comparar).map((a) => (
                  <Tarjeta key={a.alert_id} alerta={a} abierta={abierta(a)} />
                ))}
              </ol>
            )}
          </>
        )}

        {pestana === "rutinarios" && (
          <>
            <p className="mt-4 mb-3 text-[14px] text-tinta-2">
              {digest.length} avisos de {grupos.length} clientes. Se agrupan por cliente y no piden decisión inmediata.
            </p>
            {grupos.length === 0 ? (
              <p className="rounded-doc border border-dashed border-linea px-4 py-6 text-[15px] text-tinta-2">Sin incumplimientos rutinarios.</p>
            ) : (
              <ol className="space-y-2.5">
                {grupos.map((g) => {
                  const tipos = [...new Set(g.alertas.map((a) => ETIQUETA_TIPO[a.tipo] ?? a.tipo))];
                  return (
                    <li key={g.clave}>
                      <details open={g.alertas.some(abierta)} className="group rounded-doc border border-linea bg-papel">
                        <summary className="block cursor-pointer list-none p-4">
                          <span className="flex items-center gap-2">
                            <Severidad nivel={g.peor} />
                            <span className="text-[13px] text-tinta-3">{g.entidadId}</span>
                            <span className="ml-auto text-[13px] text-tinta-2">
                              {g.alertas.length} {g.alertas.length === 1 ? "aviso" : "avisos"}
                              <svg aria-hidden width="14" height="14" viewBox="0 0 20 20" className="ml-1 inline transition-transform duration-150 group-open:rotate-180">
                                <path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                              </svg>
                            </span>
                          </span>
                          <span className="mt-2 block text-[15px] font-semibold text-tinta">{tipos.join(" · ")}</span>
                          {g.vencido !== null && (
                            <span className="mt-1 flex items-baseline gap-2">
                              <span className="cifra font-display text-[17px] font-semibold text-tinta">{formatoPesos(g.vencido)}</span>
                              <span className="text-[13px] text-tinta-3">vencidos en el último aviso{g.sobreCupo && " · sobre cupo"}</span>
                            </span>
                          )}
                        </summary>
                        <ol className="space-y-2 border-t border-linea-suave bg-escritorio/60 p-2">
                          {g.alertas.map((a) => <Tarjeta key={a.alert_id} alerta={a} abierta={abierta(a)} />)}
                        </ol>
                      </details>
                    </li>
                  );
                })}
              </ol>
            )}
          </>
        )}
      </div>
    </div>
  );
}
