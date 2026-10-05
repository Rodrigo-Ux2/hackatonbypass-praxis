"use client";

import { useState, useTransition } from "react";
import { recordFollowUp } from "@/app/actions";
import type { components } from "@/lib/api-types";
import { shortDateFormat } from "@/lib/format";
import { Note } from "@/components/labels";

export function CustomerFollowUp({ alertId, date, data }: {
  alertId: string; date: string; data: components["schemas"]["FollowUps"];
}) {
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  return <section className="mt-8 border-t border-line pt-6" aria-labelledby="seguimiento-titulo">
    <h2 id="seguimiento-titulo" className="flex items-center gap-1 font-display text-[20px] font-semibold">Seguimiento comercial
      <Note align="left" text="Contactos y observaciones del equipo. El resultado a 7, 30 y 60 días se revisa aparte, en «Qué pasó después»." /></h2>
    <ul className="mt-3 space-y-2">
      {data.records?.map((r) => <li key={r.follow_up_id}>{shortDateFormat(r.date)} · {r.note}</li>)}
    </ul>
    <label className="mt-4 block" htmlFor="nota-seguimiento">Resultado del contacto o información nueva</label>
    <textarea id="nota-seguimiento" value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000}
      className="mt-2 block w-full rounded-doc border border-line p-3" rows={3} />
    <button type="button" disabled={pending || note.trim().length < 10}
      className="mt-3 min-h-11 rounded-doc border border-ink px-4 disabled:opacity-50"
      onClick={() => start(async () => {
        const r = await recordFollowUp(alertId, date, note.trim());
        setError(r.ok ? null : r.message);
        if (r.ok) setNote("");
      })}>{pending ? "Guardando…" : "Registrar seguimiento"}</button>
    {error && <p role="alert" className="mt-2 text-rejection">{error}</p>}
  </section>;
}
