"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Annex } from "@/components/annex";
import { Icon } from "@/components/icon";
import { Note } from "@/components/labels";
import type { components } from "@/lib/api-types";

type Response = components["schemas"]["ChatResponse"];
type Turn = { question: string; response: Response; alertId?: string };

/** Previous turns that are sent so the assistant remembers the conversation. */
const MEMORY = 6;

export function Chat({ alertId, compact = false, visible = true }: { alertId?: string; compact?: boolean; visible?: boolean }) {
  const inputId = useId();
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState(false);
  const [inProgress, setInProgress] = useState<{ question: string; alertId?: string }>();
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (visible) end.current?.scrollIntoView({ block: "nearest" });
  }, [turns, status, inProgress, visible]);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    if (pending || question.trim().length < 3) return;
    const sent = question.trim();
    const sentContext = alertId;
    setInProgress({ question: sent, alertId: sentContext });
    setPending(true); setError(""); setStatus("Consultando…");
    try {
      const r = await fetch("/api/chat", { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ question: sent, alert_id: sentContext,
          history: turns.slice(-MEMORY).map((t) => ({ question: t.question, response: t.response.response })) }) });
      if (!r.ok) throw new Error((await r.json()).message ?? "No se pudo consultar.");
      if (!r.body) throw new Error("La respuesta no contiene datos.");
      const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = ""; let term = false;
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += value;
          let separator: RegExpMatchArray | null;
          while ((separator = buffer.match(/\r?\n\r?\n/))) {
            const index = separator.index!;
            const block = buffer.slice(0, index);
            buffer = buffer.slice(index + separator[0].length);
            const lines = block.split(/\r?\n/);
            const event = lines.find((l) => l.startsWith("event:"))?.slice(6).trim();
            const data = lines.filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trimStart()).join("\n");
            if (!data) continue;
            const content = JSON.parse(data);
            if (event === "status") setStatus(content.message);
            if (event === "error") throw new Error(content.message);
            if (event === "response") {
              setTurns((previous) => [...previous, { question: sent, response: content, alertId: sentContext }]);
              setInProgress(undefined);
              setQuestion("");
            }
            if (event === "end") term = true;
          }
        }
        if (!term) throw new Error("La conexión se interrumpió antes de terminar la consulta.");
      } finally { await reader.cancel(); }
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo consultar."); }
    finally { setPending(false); setInProgress(undefined); setStatus(""); }
  }

  const suggestions = alertId
    ? ["¿Cómo está la cartera del cliente?", "¿Qué compró en los últimos 90 días?", "¿Qué dice la política aplicable a este caso?"]
    : ["¿Cuál es el tope de descuento para mayoristas?", "¿Cuánta cartera vencida hay y en qué tramos?", "¿Qué alertas críticas hay hoy?", "¿Cómo está el margen por línea?"];

  return <div className={compact ? "flex min-h-0 flex-1 flex-col" : "mt-6 flex flex-col gap-6"}>
    <div className={compact ? "min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain bg-desk/50 p-4" : "space-y-6"} role="log" aria-label="Conversación con Centinela" aria-live="polite">
      {turns.length === 0 && !pending && (
        <div className={compact ? "py-3" : "rounded-doc border border-dashed border-line bg-paper p-5"}>
          {compact && <div className="mb-6"><span className="mb-4 grid size-11 place-items-center rounded-2xl bg-accent-soft text-accent"><Icon name="chispa" size={24} /></span><h3 className="font-display text-xl font-semibold tracking-tight">Conversemos con datos.</h3><p className="mt-2 text-[13px] leading-relaxed text-ink-3">Consulta el negocio y explora la evidencia de cada respuesta.</p></div>}
          <p className="sr-only">Preguntas sugeridas</p>
          <div className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button key={s} type="button" onClick={() => { setQuestion(s); input.current?.focus(); }}
                className="min-h-10 rounded-doc border border-line bg-paper px-3 py-2 text-left text-[13px] text-ink-2 transition-colors duration-150 ease-[var(--ease-exit)] hover:border-accent hover:text-accent">
                {s}
              </button>
            ))}
          </div>
        </div>
      )}
      {turns.map((t, i) => <section key={i} aria-label={`Pregunta ${i + 1}`} className="appear space-y-3">
        {t.alertId && <p className="text-right text-[11px] text-ink-3">Expediente {t.alertId}</p>}
        <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-navy px-4 py-3 text-[15px] wrap-anywhere text-paper">{t.question}</p>
        <div className="max-w-[92%] rounded-doc border border-line bg-paper px-4 py-3">
          <p className="whitespace-pre-wrap text-[15px] wrap-anywhere text-ink">{t.response.response}</p>
          <p className="mt-2 text-[13px] text-ink-3">{t.response.scope}</p>
          {(t.response.policies?.length ?? 0) > 0 && (
            <details className="group mt-3 border-t border-line-soft pt-3">
              <summary className="cursor-pointer text-[14px] font-semibold text-navy">
                Ver {t.response.policies!.length === 1 ? "el fragmento de política consultado" : `los ${t.response.policies!.length} fragmentos de política consultados`}
              </summary>
              <ul className="mt-3 space-y-3">
                {t.response.policies?.map((p) => <li key={p.id} className="rounded-doc bg-desk p-3">
                  <p className="text-[12px] font-semibold text-ink-2">{p.code} · {p.section} · versión {p.version}</p>
                  <p className="mt-1 text-[14px] text-ink">{p.content}</p>
                </li>)}
              </ul>
            </details>
          )}
          {(t.response.queries?.length ?? 0) > 0 && (
            <details className="group mt-3 border-t border-line-soft pt-3">
              <summary className="cursor-pointer text-[14px] font-semibold text-navy">
                Ver {t.response.queries!.length === 1 ? "la consulta que la respalda" : `las ${t.response.queries!.length} consultas que la respaldan`}
              </summary>
              <div className="mt-3 space-y-6">
                {t.response.queries?.map((q, j) => <Annex key={q.query_id} prefix={`chat-${i}-`} letter={String.fromCharCode(65 + j)} query={q} />)}
              </div>
            </details>
          )}
        </div>
      </section>)}
      {inProgress && <div className="appear space-y-3" aria-busy="true">
        {inProgress.alertId && <p className="text-right text-[11px] text-ink-3">Expediente {inProgress.alertId}</p>}
        <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-navy px-4 py-3 text-[15px] wrap-anywhere text-paper">{inProgress.question}</p>
        <p className="flex items-center gap-2 text-[13px] text-ink-3"><Icon name="chispa" size={16} className="text-accent motion-safe:animate-pulse" />{status || "Preparando respuesta…"}</p>
      </div>}
      <div ref={end} />
    </div>

    <form onSubmit={send} className={compact ? "shrink-0 border-t border-line bg-paper p-3" : "sticky bottom-4 rounded-doc border border-line bg-paper p-3 shadow-[0_8px_24px_-12px_rgba(15,35,65,0.3)]"}>
      <label htmlFor={inputId} className="sr-only">Pregunta al asistente</label>
      <textarea ref={input} id={inputId} rows={2} maxLength={2000} value={question} disabled={pending}
        onChange={(e) => setQuestion(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }}
        className="w-full resize-none rounded-doc border border-line bg-paper p-3 text-[16px]"
        placeholder={alertId ? "Pregunta sobre este expediente…" : "Escribe tu pregunta…"} />
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <p className="flex flex-1 items-center gap-1 text-[13px] text-ink-3">Enter para enviar
          <Note align="left" text="Pregunte por políticas, clientes, ventas, margen, cartera, inventario o alertas. El asistente recuerda los últimos turnos de esta conversación y solo lee datos: no aprueba ni ejecuta acciones." /></p>
        <button disabled={pending || question.trim().length < 3}
          className="flex min-h-10 items-center gap-2 rounded-doc bg-accent px-4 text-[13px] font-semibold text-paper transition-colors duration-150 hover:bg-accent/90 disabled:opacity-50">
          {pending ? "Consultando…" : "Enviar"}<Icon name="send" size={15} />
        </button>
      </div>
      {error && <p role="alert" className="mt-2 rounded-lg bg-rejection-soft p-3 text-[13px] text-rejection">{error}{question.trim() && " Tu pregunta se conserva para que puedas volver a enviarla."}</p>}
    </form>
  </div>;
}
