"use client";

import { useState } from "react";
import { Anexo } from "@/componentes/anexo";
import { Nota } from "@/componentes/etiquetas";
import type { components } from "@/lib/api-tipos";

type Respuesta = components["schemas"]["RespuestaChat"];
type Turno = { pregunta: string; respuesta: Respuesta };

export function Chat({ alertId }: { alertId?: string }) {
  const [pregunta, setPregunta] = useState("");
  const [turnos, setTurnos] = useState<Turno[]>([]);
  const [pendiente, setPendiente] = useState(false);
  const [estado, setEstado] = useState("");
  const [error, setError] = useState("");

  async function enviar(event: React.FormEvent) {
    event.preventDefault();
    if (pendiente || pregunta.trim().length < 3) return;
    const enviada = pregunta.trim();
    setPendiente(true); setError(""); setEstado("Consultando…");
    try {
      const r = await fetch("/api/chat", { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ pregunta: enviada, alert_id: alertId }) });
      if (!r.ok) throw new Error((await r.json()).mensaje ?? "No se pudo consultar.");
      if (!r.body) throw new Error("La respuesta no contiene datos.");
      const lector = r.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = ""; let termino = false;
      try {
        while (true) {
          const { value, done } = await lector.read();
          if (done) break;
          buffer += value;
          let separador: RegExpMatchArray | null;
          while ((separador = buffer.match(/\r?\n\r?\n/))) {
            const indice = separador.index!;
            const bloque = buffer.slice(0, indice);
            buffer = buffer.slice(indice + separador[0].length);
            const lineas = bloque.split(/\r?\n/);
            const evento = lineas.find((l) => l.startsWith("event:"))?.slice(6).trim();
            const datos = lineas.filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trimStart()).join("\n");
            if (!datos) continue;
            const contenido = JSON.parse(datos);
            if (evento === "estado") setEstado(contenido.mensaje);
            if (evento === "error") throw new Error(contenido.mensaje);
            if (evento === "respuesta") {
              setTurnos((previos) => [...previos, { pregunta: enviada, respuesta: contenido }]);
              setPregunta("");
            }
            if (evento === "fin") termino = true;
          }
        }
        if (!termino) throw new Error("La conexión se interrumpió antes de terminar la consulta.");
      } finally { await lector.cancel(); }
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo consultar."); }
    finally { setPendiente(false); setEstado(""); }
  }

  const sugerencias = alertId
    ? ["¿Cómo está la cartera del cliente?", "¿Qué compró en los últimos 90 días?", "¿Qué dice la política aplicable?"]
    : ["Ventas entre 2026-08-01 y 2026-08-31", "Cartera del cliente C0061", "Margen por línea en septiembre", "Descuentos fuera de política esta semana"];

  return <div className="mt-6 flex flex-col gap-6">
    <div className="space-y-6" aria-live="polite">
      {turnos.length === 0 && (
        <div className="rounded-doc border border-dashed border-linea bg-papel p-5">
          <p className="sr-only">Preguntas sugeridas</p>
          <div className="flex flex-wrap gap-2">
            {sugerencias.map((s) => (
              <button key={s} type="button" onClick={() => setPregunta(s)}
                className="min-h-10 rounded-doc border border-linea bg-escritorio px-3 text-left text-[14px] text-tinta-2 transition-colors duration-150 ease-[var(--ease-salida)] hover:border-marino hover:text-marino">
                {s}
              </button>
            ))}
          </div>
        </div>
      )}
      {turnos.map((t, i) => <section key={i} aria-label={`Pregunta ${i + 1}`} className="aparecer space-y-3">
        <p className="ml-auto w-fit max-w-[85%] rounded-doc bg-marino px-4 py-3 text-[15px] text-papel">{t.pregunta}</p>
        <div className="max-w-[92%] rounded-doc border border-linea bg-papel px-4 py-3">
          <p className="text-[16px] text-tinta">{t.respuesta.respuesta}</p>
          <p className="mt-2 text-[13px] text-tinta-3">{t.respuesta.alcance}</p>
          {(t.respuesta.consultas?.length ?? 0) > 0 && (
            <details className="group mt-3 border-t border-linea-suave pt-3">
              <summary className="cursor-pointer text-[14px] font-semibold text-marino">
                Ver {t.respuesta.consultas!.length === 1 ? "la consulta que la respalda" : `las ${t.respuesta.consultas!.length} consultas que la respaldan`}
              </summary>
              <div className="mt-3 space-y-6">
                {t.respuesta.consultas?.map((q, j) => <Anexo key={q.query_id} prefijo={`chat-${i}-`} letra={String.fromCharCode(65 + j)} consulta={q} />)}
              </div>
            </details>
          )}
        </div>
      </section>)}
    </div>

    <form onSubmit={enviar} className="sticky bottom-4 rounded-doc border border-linea bg-papel p-3 shadow-[0_8px_24px_-12px_rgba(15,35,65,0.3)]">
      <label htmlFor="pregunta" className="sr-only">Pregunta</label>
      <textarea id="pregunta" rows={2} maxLength={2000} value={pregunta} disabled={pendiente}
        onChange={(e) => setPregunta(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }}
        className="w-full resize-none rounded-doc border border-linea bg-papel p-3 text-[16px]"
        placeholder={alertId ? "¿Cómo está la cartera del cliente?" : "Ventas entre 2026-08-01 y 2026-08-31"} />
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <p className="flex flex-1 items-center gap-1 text-[13px] text-tinta-3">Enter para enviar
          <Nota alinear="izquierda" texto="Sin modelo configurado, use fechas YYYY-MM-DD e identificadores como C0061. Cada pregunta es independiente." /></p>
        <button disabled={pendiente || pregunta.trim().length < 3}
          className="min-h-11 rounded-doc bg-marino px-5 font-semibold text-papel transition-colors duration-150 ease-[var(--ease-salida)] hover:bg-marino-2 disabled:opacity-50">
          {pendiente ? "Consultando…" : "Consultar"}
        </button>
      </div>
      <p role="status" className="text-[14px] text-tinta-2 empty:hidden">{estado}</p>
      {error && <p role="alert" className="mt-1 text-[14px] text-rechazo">{error}</p>}
    </form>
  </div>;
}
