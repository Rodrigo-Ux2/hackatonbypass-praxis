"use client";

import { useState } from "react";
import { Anexo } from "@/componentes/anexo";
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

  return <>
    <form onSubmit={enviar} className="mt-6 space-y-3">
      <label htmlFor="pregunta" className="block font-semibold">Pregunta</label>
      <textarea id="pregunta" rows={3} maxLength={2000} value={pregunta} disabled={pendiente}
        onChange={(e) => setPregunta(e.target.value)} className="w-full rounded-doc border border-linea bg-papel p-3"
        placeholder={alertId ? "¿Cómo está la cartera del cliente?" : "Ventas entre 2026-08-01 y 2026-08-31"} />
      <p className="text-sm text-tinta-2">Cada pregunta es independiente. Sin modelo configurado, use fechas YYYY-MM-DD e identificadores como C0061.</p>
      <button disabled={pendiente || pregunta.trim().length < 3} className="min-h-11 rounded-doc bg-marino px-5 text-papel disabled:opacity-50">Consultar</button>
      <p role="status">{estado}</p>
      {error && <p role="alert" className="text-rechazo">{error}</p>}
    </form>
    <div className="mt-8 space-y-8">{turnos.map((t, i) => <section key={i} className="border-t border-linea pt-5">
      <h2 className="text-xl font-semibold">{t.pregunta}</h2>
      <p className="my-3">{t.respuesta.respuesta}</p>
      <p className="mb-4 text-sm text-tinta-2">{t.respuesta.alcance}</p>
      {t.respuesta.consultas?.map((q, j) => <Anexo key={q.query_id} prefijo={`chat-${i}-`} letra={String.fromCharCode(65 + j)} consulta={q} />)}
    </section>)}</div>
  </>;
}
