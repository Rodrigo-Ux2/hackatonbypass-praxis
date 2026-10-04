"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Anexo } from "@/componentes/anexo";
import { Icono } from "@/componentes/icono";
import { Nota } from "@/componentes/etiquetas";
import type { components } from "@/lib/api-tipos";

type Respuesta = components["schemas"]["RespuestaChat"];
type Turno = { pregunta: string; respuesta: Respuesta; alertId?: string };

/** Turnos previos que se envían para que el asistente recuerde la conversación. */
const MEMORIA = 6;

export function Chat({ alertId, compacto = false, visible = true }: { alertId?: string; compacto?: boolean; visible?: boolean }) {
  const inputId = useId();
  const fin = useRef<HTMLDivElement>(null);
  const entrada = useRef<HTMLTextAreaElement>(null);
  const [pregunta, setPregunta] = useState("");
  const [turnos, setTurnos] = useState<Turno[]>([]);
  const [pendiente, setPendiente] = useState(false);
  const [enCurso, setEnCurso] = useState<{ pregunta: string; alertId?: string }>();
  const [estado, setEstado] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (visible) fin.current?.scrollIntoView({ block: "nearest" });
  }, [turnos, estado, enCurso, visible]);

  async function enviar(event: React.FormEvent) {
    event.preventDefault();
    if (pendiente || pregunta.trim().length < 3) return;
    const enviada = pregunta.trim();
    const contextoEnviado = alertId;
    setEnCurso({ pregunta: enviada, alertId: contextoEnviado });
    setPendiente(true); setError(""); setEstado("Consultando…");
    try {
      const r = await fetch("/api/chat", { method: "POST", headers: { "content-type": "application/json" },
        body: JSON.stringify({ pregunta: enviada, alert_id: contextoEnviado,
          historial: turnos.slice(-MEMORIA).map((t) => ({ pregunta: t.pregunta, respuesta: t.respuesta.respuesta })) }) });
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
              setTurnos((previos) => [...previos, { pregunta: enviada, respuesta: contenido, alertId: contextoEnviado }]);
              setEnCurso(undefined);
              setPregunta("");
            }
            if (evento === "fin") termino = true;
          }
        }
        if (!termino) throw new Error("La conexión se interrumpió antes de terminar la consulta.");
      } finally { await lector.cancel(); }
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo consultar."); }
    finally { setPendiente(false); setEnCurso(undefined); setEstado(""); }
  }

  const sugerencias = alertId
    ? ["¿Cómo está la cartera del cliente?", "¿Qué compró en los últimos 90 días?", "¿Qué dice la política aplicable a este caso?"]
    : ["¿Cuál es el tope de descuento para mayoristas?", "¿Cuánta cartera vencida hay y en qué tramos?", "¿Qué alertas críticas hay hoy?", "¿Cómo está el margen por línea?"];

  return <div className={compacto ? "flex min-h-0 flex-1 flex-col" : "mt-6 flex flex-col gap-6"}>
    <div className={compacto ? "min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain bg-escritorio/50 p-4" : "space-y-6"} role="log" aria-label="Conversación con Centinela" aria-live="polite">
      {turnos.length === 0 && !pendiente && (
        <div className={compacto ? "py-3" : "rounded-doc border border-dashed border-linea bg-papel p-5"}>
          {compacto && <div className="mb-6"><span className="mb-4 grid size-11 place-items-center rounded-2xl bg-acento-suave text-acento"><Icono nombre="chispa" size={24} /></span><h3 className="font-display text-xl font-semibold tracking-tight">Conversemos con datos.</h3><p className="mt-2 text-[13px] leading-relaxed text-tinta-3">Consulta el negocio y explora la evidencia de cada respuesta.</p></div>}
          <p className="sr-only">Preguntas sugeridas</p>
          <div className="flex flex-wrap gap-2">
            {sugerencias.map((s) => (
              <button key={s} type="button" onClick={() => { setPregunta(s); entrada.current?.focus(); }}
                className="min-h-10 rounded-doc border border-linea bg-papel px-3 py-2 text-left text-[13px] text-tinta-2 transition-colors duration-150 ease-[var(--ease-salida)] hover:border-acento hover:text-acento">
                {s}
              </button>
            ))}
          </div>
        </div>
      )}
      {turnos.map((t, i) => <section key={i} aria-label={`Pregunta ${i + 1}`} className="aparecer space-y-3">
        {t.alertId && <p className="text-right text-[11px] text-tinta-3">Expediente {t.alertId}</p>}
        <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-marino px-4 py-3 text-[15px] wrap-anywhere text-papel">{t.pregunta}</p>
        <div className="max-w-[92%] rounded-doc border border-linea bg-papel px-4 py-3">
          <p className="whitespace-pre-wrap text-[15px] wrap-anywhere text-tinta">{t.respuesta.respuesta}</p>
          <p className="mt-2 text-[13px] text-tinta-3">{t.respuesta.alcance}</p>
          {(t.respuesta.politicas?.length ?? 0) > 0 && (
            <details className="group mt-3 border-t border-linea-suave pt-3">
              <summary className="cursor-pointer text-[14px] font-semibold text-marino">
                Ver {t.respuesta.politicas!.length === 1 ? "el fragmento de política consultado" : `los ${t.respuesta.politicas!.length} fragmentos de política consultados`}
              </summary>
              <ul className="mt-3 space-y-3">
                {t.respuesta.politicas?.map((p) => <li key={p.id} className="rounded-doc bg-escritorio p-3">
                  <p className="text-[12px] font-semibold text-tinta-2">{p.codigo} · {p.seccion} · versión {p.version}</p>
                  <p className="mt-1 text-[14px] text-tinta">{p.contenido}</p>
                </li>)}
              </ul>
            </details>
          )}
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
      {enCurso && <div className="aparecer space-y-3" aria-busy="true">
        {enCurso.alertId && <p className="text-right text-[11px] text-tinta-3">Expediente {enCurso.alertId}</p>}
        <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-marino px-4 py-3 text-[15px] wrap-anywhere text-papel">{enCurso.pregunta}</p>
        <p className="flex items-center gap-2 text-[13px] text-tinta-3"><Icono nombre="chispa" size={16} className="text-acento motion-safe:animate-pulse" />{estado || "Preparando respuesta…"}</p>
      </div>}
      <div ref={fin} />
    </div>

    <form onSubmit={enviar} className={compacto ? "shrink-0 border-t border-linea bg-papel p-3" : "sticky bottom-4 rounded-doc border border-linea bg-papel p-3 shadow-[0_8px_24px_-12px_rgba(15,35,65,0.3)]"}>
      <label htmlFor={inputId} className="sr-only">Pregunta al asistente</label>
      <textarea ref={entrada} id={inputId} rows={2} maxLength={2000} value={pregunta} disabled={pendiente}
        onChange={(e) => setPregunta(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }}
        className="w-full resize-none rounded-doc border border-linea bg-papel p-3 text-[16px]"
        placeholder={alertId ? "Pregunta sobre este expediente…" : "Escribe tu pregunta…"} />
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <p className="flex flex-1 items-center gap-1 text-[13px] text-tinta-3">Enter para enviar
          <Nota alinear="izquierda" texto="Pregunte por políticas, clientes, ventas, margen, cartera, inventario o alertas. El asistente recuerda los últimos turnos de esta conversación y solo lee datos: no aprueba ni ejecuta acciones." /></p>
        <button disabled={pendiente || pregunta.trim().length < 3}
          className="flex min-h-10 items-center gap-2 rounded-doc bg-acento px-4 text-[13px] font-semibold text-papel transition-colors duration-150 hover:bg-acento/90 disabled:opacity-50">
          {pendiente ? "Consultando…" : "Enviar"}<Icono nombre="enviar" size={15} />
        </button>
      </div>
      {error && <p role="alert" className="mt-2 rounded-lg bg-rechazo-suave p-3 text-[13px] text-rechazo">{error}{pregunta.trim() && " Tu pregunta se conserva para que puedas volver a enviarla."}</p>}
    </form>
  </div>;
}
