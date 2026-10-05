"use client";

import { useState, useTransition } from "react";
import { updateTask, closeEpisode } from "@/app/actions";
import type { components } from "@/lib/api-types";
import { Note } from "@/components/labels";
import { legible, original } from "@/lib/display";

type Schemas = components["schemas"];

function Task({ alertId, date, task }: { alertId: string; date: string; task: Schemas["SandboxArtifact"] }) {
  const [note, setNote] = useState("");
  const [status, setStatus] = useState<"realized" | "failed">("realized");
  const [day, setDay] = useState(date);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  return <li className="rounded-doc border border-line p-4">
    <p className="font-semibold">{task.description ?? legible(task.type)}</p>
    <p>{task.owner} · {task.status ?? "draft"}{task.expires && ` · vence ${task.expires}`}</p>
    {!!task.depends_of?.length && <p className="text-sm">Requiere completar: {task.depends_of.join(", ")}</p>}
    {task.note && <p className="mt-2">Indicaciones aprobadas: {task.note}</p>}
    {task.result && <p className="mt-2">{task.realization_date} · {task.user}: {task.result}</p>}
    <details className="mt-2 text-sm"><summary className="cursor-pointer underline">Ver artefacto completo</summary><pre className="mt-2 overflow-auto whitespace-pre-wrap">{JSON.stringify(task, null, 2)}</pre></details>
    {task.step_id && task.status !== "realized" && <form className="mt-3 space-y-3" onSubmit={(e) => {
      e.preventDefault(); start(async () => {
        const r = await updateTask(alertId, task.step_id!, { status, date: day, note, user: "cfo", role: "management" });
        setError(r.ok ? "" : r.message); if (r.ok) setNote("");
      });
    }}>
      <label className="block">Resultado de la tarea<textarea required minLength={10} maxLength={2000} value={note}
        onChange={(e) => setNote(e.target.value)} className="mt-1 block w-full border border-line p-2" /></label>
      <div className="flex flex-wrap gap-3">
        <label>Fecha <input required type="date" max={date} value={day} onChange={(e) => setDay(e.target.value)} className="border p-2" /></label>
        <label>Estado <select value={status} onChange={(e) => setStatus(e.target.value as "realized" | "failed")} className="border p-2"><option value="realized">Realizada</option><option value="failed">Fallida</option></select></label>
        <button disabled={pending || note.trim().length < 10} className="min-h-11 border px-4 disabled:opacity-50">Registrar resultado</button>
      </div>
      {error && <p role="alert" className="text-rejection">{error}</p>}
    </form>}
  </li>;
}

export function PlanExecution({ alertId, date, executions }: { alertId: string; date: string; executions: Schemas["SandboxExecution"][] }) {
  return <section className="mt-8 border-t border-line pt-6">
    <h2 className="flex items-center gap-1 font-display text-[20px] font-semibold">Borradores y tareas
      <Note align="left" text="La aprobación prepara borradores. Registre por separado lo realizado y el resultado del contacto." /></h2>
    {executions.length === 0 && <p className="mt-3 text-ink-2">Sin artefactos aprobados.</p>}
    {executions.map((e) => <div key={e.key} className="mt-4">
      <p className="font-semibold">{e.action_id} · versión {e.package_version} · aprobó {e.approved_by ?? "ver bitácora"}</p>
      <ul className="mt-3 space-y-3">{e.artifacts.map((t, i) => <Task key={t.step_id ?? i} alertId={alertId} date={date} task={t} />)}</ul>
    </div>)}
  </section>;
}

export function CloseEpisode({ alertId, queries }: { alertId: string; queries: Schemas["RecordedQuery"][] }) {
  const [reason, setReason] = useState("");
  const [evidence, setEvidence] = useState(queries[0]?.query_id ?? "");
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  return <details className="mt-8 border-t border-line pt-4"><summary className="cursor-pointer font-semibold">Cerrar episodio con evidencia <Note text="Documente la revisión. Una recompra solo cierra la ausencia; no acredita recuperación sostenida ni atribución causal. Para evidencia actual, consulte al cliente en Chat y recargue." /></summary>
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); start(async () => {
      const r = await closeEpisode(alertId, { reason, query_ids: [evidence], user: "cfo", role: "management" });
      setError(r.ok ? "" : r.message);
    }); }}>
      <label className="block">Evidencia del corte actual<select required value={evidence} onChange={(e) => setEvidence(e.target.value)} className="mt-1 block w-full border p-2">
        <option value="">Seleccione una consulta</option>{queries.map((q) => <option key={q.query_id} value={q.query_id}>{original(q.name)} · {q.cutoff_date} · {q.query_id}</option>)}
      </select></label>
      <label className="block">Motivo<textarea required minLength={10} maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} className="mt-1 block w-full border p-2" /></label>
      <button disabled={pending || !evidence || reason.trim().length < 10} className="min-h-11 border px-4 disabled:opacity-50">Cerrar episodio</button>
      {error && <p role="alert" className="text-rejection">{error}</p>}
    </form>
  </details>;
}
