"use client";

import { useState, useTransition } from "react";

import { markReviewed } from "@/app/actions";
import type { components } from "@/lib/api-types";

type Report = components["schemas"]["ManagerReport"];

/** Mini report of a below-cost sale: who, how much, whether it is a lot and what to do. The manager marks it as reviewed. */
/** "facts" shows what happened and how serious it is; "actions" shows what to do and the review record. */
export function ManagerReport({ alertId, report, open, part }: {
  alertId: string; report: Report; open: boolean; part: "facts" | "actions";
}) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  const sections: [string, string][] = [
    ["Qué pasó", report.what_happened], ["Quién", report.who], ["¿Es mucho?", report.seriousness],
    ["Lo que aporta este vendedor", report.salesperson_contribution],
  ];
  if (part === "facts") return (
    <section aria-labelledby="informe-titulo">
      <h3 id="informe-titulo" className="text-[18px] leading-snug font-semibold text-pretty text-ink">{report.headline}</h3>
      <p className="mt-1 text-[13px] text-ink-3">
        {report.generated_by === "claude" ? "Redactado por Claude con cifras contrastadas" : "Resumen automático de las ventas registradas"}
      </p>
      <dl className="mt-4 space-y-3 text-[16px]">
        {sections.map(([title, text]) => (
          <div key={title}>
            <dt className="text-[14px] font-semibold text-ink">{title}</dt>
            <dd className="mt-0.5 text-ink-2">{text}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
  return (
    <section aria-label="Qué hacer">
      <ol className="mt-2 list-decimal space-y-1 pl-5 text-[15px] text-ink-2">{report.what_to_do.map((a) => <li key={a}>{a}</li>)}</ol>
      {open && (
        <form className="mt-4 flex flex-wrap items-end gap-3 border-t border-line-soft pt-4" onSubmit={(e) => {
          e.preventDefault();
          start(async () => {
            const r = await markReviewed(alertId, note.trim(), report.generated_at);
            setError(r.ok ? "" : r.message);
          });
        }}>
          <label className="min-w-64 flex-1 text-[14px]">Nota (opcional)
            <input value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)}
              className="mt-1 block w-full rounded-doc border border-line px-3 py-2" placeholder="Qué se decidió con el vendedor" />
          </label>
          <button disabled={pending} className="min-h-11 rounded-doc bg-navy px-4 font-semibold text-paper disabled:opacity-60">
            {pending ? "Guardando…" : "Marcar como revisada"}
          </button>
          {error && <p role="alert" className="w-full text-rejection">{error}</p>}
        </form>
      )}
    </section>
  );
}
