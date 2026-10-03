"use client";

import { useState, useTransition } from "react";

import { marcarRevisada } from "@/app/acciones";
import type { components } from "@/lib/api-tipos";

type Informe = components["schemas"]["InformeGerente"];

/** Mini informe de una venta bajo costo: quién, cuánto, si es mucho y qué hacer. El gerente lo marca como revisado. */
export function InformeGerente({ alertId, informe, abierto }: { alertId: string; informe: Informe; abierto: boolean }) {
  const [nota, setNota] = useState("");
  const [error, setError] = useState("");
  const [pendiente, iniciar] = useTransition();
  const secciones: [string, string][] = [
    ["Qué pasó", informe.que_paso], ["Quién", informe.quien], ["¿Es mucho?", informe.gravedad],
    ["Lo que aporta este vendedor", informe.aporte_del_vendedor],
  ];
  return (
    <section aria-labelledby="informe-titulo" className="mt-8 max-w-[68ch] border-l-4 border-rechazo bg-papel px-5 py-4">
      <p className="text-[13px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">
        Informe para el gerente · {informe.generado_por === "claude"
          ? "redactado por Claude con cifras contrastadas"
          : "resumen automático de las ventas registradas"}
      </p>
      <h2 id="informe-titulo" className="mt-2 text-[20px] leading-snug font-semibold text-pretty">{informe.titular}</h2>
      <dl className="mt-4 space-y-3 text-[16px]">
        {secciones.map(([titulo, texto]) => (
          <div key={titulo}>
            <dt className="text-[14px] font-semibold text-tinta-2">{titulo}</dt>
            <dd className="mt-0.5">{texto}</dd>
          </div>
        ))}
        <div>
          <dt className="text-[14px] font-semibold text-tinta-2">Qué hacer</dt>
          <dd><ol className="mt-1 list-decimal space-y-1 pl-5">{informe.que_hacer.map((a) => <li key={a}>{a}</li>)}</ol></dd>
        </div>
      </dl>
      {abierto && (
        <form className="mt-5 flex flex-wrap items-end gap-3 border-t border-linea-suave pt-4" onSubmit={(e) => {
          e.preventDefault();
          iniciar(async () => {
            const r = await marcarRevisada(alertId, nota.trim(), informe.generado_en);
            setError(r.ok ? "" : r.mensaje);
          });
        }}>
          <label className="min-w-64 flex-1 text-[14px]">Nota (opcional)
            <input value={nota} maxLength={1000} onChange={(e) => setNota(e.target.value)}
              className="mt-1 block w-full rounded-doc border border-linea px-3 py-2" placeholder="Qué se decidió con el vendedor" />
          </label>
          <button disabled={pendiente} className="min-h-11 rounded-doc bg-marino px-4 font-semibold text-papel disabled:opacity-60">
            {pendiente ? "Guardando…" : "Marcar como revisada"}
          </button>
          {error && <p role="alert" className="w-full text-rechazo">{error}</p>}
        </form>
      )}
    </section>
  );
}
