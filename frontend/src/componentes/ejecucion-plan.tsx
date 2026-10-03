"use client";

import { useState, useTransition } from "react";
import { actualizarTarea, cerrarEpisodio } from "@/app/acciones";
import type { components } from "@/lib/api-tipos";
import { Nota } from "@/componentes/etiquetas";

type Esquemas = components["schemas"];

function Tarea({ alertId, fecha, tarea }: { alertId: string; fecha: string; tarea: Esquemas["ArtefactoSandbox"] }) {
  const [nota, setNota] = useState("");
  const [estado, setEstado] = useState<"realizada" | "fallida">("realizada");
  const [dia, setDia] = useState(fecha);
  const [error, setError] = useState("");
  const [pendiente, iniciar] = useTransition();
  return <li className="rounded-doc border border-linea p-4">
    <p className="font-semibold">{tarea.descripcion ?? tarea.tipo.replaceAll("_", " ")}</p>
    <p>{tarea.responsable} · {tarea.estado ?? "borrador"}{tarea.vence && ` · vence ${tarea.vence}`}</p>
    {!!tarea.depende_de?.length && <p className="text-sm">Requiere completar: {tarea.depende_de.join(", ")}</p>}
    {tarea.nota && <p className="mt-2">Indicaciones aprobadas: {tarea.nota}</p>}
    {tarea.resultado && <p className="mt-2">{tarea.fecha_realizacion} · {tarea.usuario}: {tarea.resultado}</p>}
    <details className="mt-2 text-sm"><summary className="cursor-pointer underline">Ver artefacto completo</summary><pre className="mt-2 overflow-auto whitespace-pre-wrap">{JSON.stringify(tarea, null, 2)}</pre></details>
    {tarea.paso_id && tarea.estado !== "realizada" && <form className="mt-3 space-y-3" onSubmit={(e) => {
      e.preventDefault(); iniciar(async () => {
        const r = await actualizarTarea(alertId, tarea.paso_id!, { estado, fecha: dia, nota, usuario: "cfo.demo", rol: "gerencia" });
        setError(r.ok ? "" : r.mensaje); if (r.ok) setNota("");
      });
    }}>
      <label className="block">Resultado de la tarea<textarea required minLength={10} maxLength={2000} value={nota}
        onChange={(e) => setNota(e.target.value)} className="mt-1 block w-full border border-linea p-2" /></label>
      <div className="flex flex-wrap gap-3">
        <label>Fecha <input required type="date" max={fecha} value={dia} onChange={(e) => setDia(e.target.value)} className="border p-2" /></label>
        <label>Estado <select value={estado} onChange={(e) => setEstado(e.target.value as "realizada" | "fallida")} className="border p-2"><option value="realizada">Realizada</option><option value="fallida">Fallida</option></select></label>
        <button disabled={pendiente || nota.trim().length < 10} className="min-h-11 border px-4 disabled:opacity-50">Registrar resultado</button>
      </div>
      {error && <p role="alert" className="text-rechazo">{error}</p>}
    </form>}
  </li>;
}

export function EjecucionPlan({ alertId, fecha, ejecuciones }: { alertId: string; fecha: string; ejecuciones: Esquemas["EjecucionSandbox"][] }) {
  return <section className="mt-8 border-t border-linea pt-6">
    <h2 className="flex items-center gap-1 font-display text-[20px] font-semibold">Artefactos sandbox y tareas
      <Nota alinear="izquierda" texto="La aprobación prepara borradores. Registre por separado lo realizado y el resultado del contacto. Identidad: CFO simulado." /></h2>
    {ejecuciones.length === 0 && <p className="mt-3 text-tinta-2">Sin artefactos aprobados.</p>}
    {ejecuciones.map((e) => <div key={e.clave} className="mt-4">
      <p className="font-semibold">{e.accion_id} · versión {e.version_paquete} · aprobó {e.aprobado_por ?? "ver bitácora"}</p>
      <ul className="mt-3 space-y-3">{e.artefactos.map((t, i) => <Tarea key={t.paso_id ?? i} alertId={alertId} fecha={fecha} tarea={t} />)}</ul>
    </div>)}
  </section>;
}

export function CerrarEpisodio({ alertId, consultas }: { alertId: string; consultas: Esquemas["ConsultaRegistrada"][] }) {
  const [motivo, setMotivo] = useState("");
  const [evidencia, setEvidencia] = useState(consultas[0]?.query_id ?? "");
  const [error, setError] = useState("");
  const [pendiente, iniciar] = useTransition();
  return <details className="mt-8 border-t border-linea pt-4"><summary className="cursor-pointer font-semibold">Cerrar episodio con evidencia <Nota texto="Documente la revisión. Una recompra solo cierra la ausencia; no acredita recuperación sostenida ni atribución causal. Para evidencia actual, consulte al cliente en Chat y recargue." /></summary>
    <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); iniciar(async () => {
      const r = await cerrarEpisodio(alertId, { motivo, query_ids: [evidencia], usuario: "cfo.demo", rol: "gerencia" });
      setError(r.ok ? "" : r.mensaje);
    }); }}>
      <label className="block">Evidencia del corte actual<select required value={evidencia} onChange={(e) => setEvidencia(e.target.value)} className="mt-1 block w-full border p-2">
        <option value="">Seleccione una consulta</option>{consultas.map((q) => <option key={q.query_id} value={q.query_id}>{q.nombre} · {q.fecha_corte} · {q.query_id}</option>)}
      </select></label>
      <label className="block">Motivo<textarea required minLength={10} maxLength={2000} value={motivo} onChange={(e) => setMotivo(e.target.value)} className="mt-1 block w-full border p-2" /></label>
      <button disabled={pendiente || !evidencia || motivo.trim().length < 10} className="min-h-11 border px-4 disabled:opacity-50">Cerrar episodio</button>
      {error && <p role="alert" className="text-rechazo">{error}</p>}
    </form>
  </details>;
}
