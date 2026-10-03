"use client";

import { useState, useTransition } from "react";
import { registrarSeguimiento } from "@/app/acciones";
import type { components } from "@/lib/api-tipos";
import { formatoFechaCorta, formatoPesos } from "@/lib/formato";

export function SeguimientoCliente({ alertId, fecha, datos }: {
  alertId: string; fecha: string; datos: components["schemas"]["Seguimientos"];
}) {
  const [nota, setNota] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pendiente, iniciar] = useTransition();
  return <section className="mt-8 border-t border-linea pt-6" aria-labelledby="seguimiento-titulo">
    <h2 id="seguimiento-titulo" className="text-[20px] font-semibold">Seguimiento comercial</h2>
    <p className="mt-2 text-[14px] text-tinta-2">Los resultados observados se registran aparte de la decisión. Una recompra no demuestra que el borrador la haya provocado.</p>
    <ul className="mt-3 space-y-2">
      {datos.resultados?.map((r) => <li key={r.horizonte_dias}>
        A {r.horizonte_dias} días · {formatoFechaCorta(r.fecha_horizonte)}: {r.estado === "pendiente" ? "Pendiente de observar" :
          r.estado === "no_observable" ? "No observable: fuera del período del dataset" :
          `${r.recompro ? "Recompra observada" : "Sin recompra observada"} · ventas ${formatoPesos(r.ventas_cop)} · margen ${formatoPesos(r.margen_cop)}`}
      </li>)}
      {datos.registros?.map((r) => <li key={r.seguimiento_id}>{formatoFechaCorta(r.fecha)} · {r.nota}</li>)}
    </ul>
    <label className="mt-4 block" htmlFor="nota-seguimiento">Resultado del contacto o información nueva</label>
    <textarea id="nota-seguimiento" value={nota} onChange={(e) => setNota(e.target.value)} maxLength={2000}
      className="mt-2 block w-full rounded-doc border border-linea p-3" rows={3} />
    <button type="button" disabled={pendiente || nota.trim().length < 10}
      className="mt-3 min-h-11 rounded-doc border border-tinta px-4 disabled:opacity-50"
      onClick={() => iniciar(async () => {
        const r = await registrarSeguimiento(alertId, fecha, nota.trim());
        setError(r.ok ? null : r.mensaje);
        if (r.ok) setNota("");
      })}>{pendiente ? "Guardando…" : "Registrar seguimiento"}</button>
    {error && <p role="alert" className="mt-2 text-rechazo">{error}</p>}
  </section>;
}
