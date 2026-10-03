"use client";

import { useState, useTransition } from "react";
import { prepararOferta } from "@/app/acciones";
import type { components } from "@/lib/api-tipos";
import { Nota } from "@/componentes/etiquetas";

type Esquemas = components["schemas"];
export function PrepararOferta({ alertId, version, alternativas }: { alertId: string; version: number; alternativas: Esquemas["Alternativa"][] }) {
  const [accion, setAccion] = useState(alternativas[0]?.accion_id ?? "");
  const [lineas, setLineas] = useState([{ sku: "", cantidad: 1, descuento_pct: 0 }]);
  const [contado, setContado] = useState(true);
  const [autoridad, setAutoridad] = useState<"" | "gerencia_comercial" | "direccion_financiera">("");
  const [motivo, setMotivo] = useState("");
  const [autorizaciones, setAutorizaciones] = useState<Esquemas["AutorizacionSimulada"][]>([]);
  const [error, setError] = useState("");
  const [pendiente, iniciar] = useTransition();
  return <details className="mt-8 border-t border-linea pt-4"><summary className="cursor-pointer font-semibold">Preparar una oferta concreta</summary>
    <p className="my-3 flex items-center gap-1 text-sm text-tinta-2">Crea una versión nueva por aprobar
      <Nota texto="Use los productos habituales del anexo. Precio, costo, margen, disponibilidad y crédito se validan al corte. Si faltan datos, complete primero las tareas de diagnóstico." /></p>
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); iniciar(async () => {
      const r = await prepararOferta(alertId, { accion_id: accion, version_paquete: version, lineas, contado, autorizaciones, usuario: "cfo.demo", rol: "gerencia" });
      setError(r.ok ? "" : r.mensaje);
    }); }}>
      <fieldset disabled={pendiente} className="space-y-4">
        <label className="block">Plan<select value={accion} onChange={(e) => setAccion(e.target.value)} className="mt-1 block w-full border p-2">{alternativas.map((a) => <option key={a.accion_id} value={a.accion_id}>{a.descripcion}</option>)}</select></label>
        {lineas.map((l, i) => <div key={i} className="flex flex-wrap gap-3 rounded-doc border border-linea p-3">
          <label>Producto<input required value={l.sku} onChange={(e) => setLineas(lineas.map((x, j) => j === i ? { ...x, sku: e.target.value.trim().toUpperCase() } : x))} className="block w-28 border p-2" placeholder="P0001" /></label>
          <label>Cantidad<input required type="number" min={1} max={100000} step={1} value={l.cantidad} onChange={(e) => setLineas(lineas.map((x, j) => j === i ? { ...x, cantidad: Number(e.target.value) } : x))} className="block w-28 border p-2" /></label>
          <label>Descuento %<input required type="number" min={0} max={99.99} step={0.01} value={l.descuento_pct} onChange={(e) => setLineas(lineas.map((x, j) => j === i ? { ...x, descuento_pct: Number(e.target.value) } : x))} className="block w-28 border p-2" /></label>
          {lineas.length > 1 && <button type="button" onClick={() => setLineas(lineas.filter((_, j) => j !== i))} className="underline">Quitar</button>}
        </div>)}
        <button type="button" disabled={lineas.length >= 10} onClick={() => setLineas([...lineas, { sku: "", cantidad: 1, descuento_pct: 0 }])} className="min-h-11 border px-3">Agregar producto</button>
        <label className="block"><input type="checkbox" checked={contado} onChange={(e) => setContado(e.target.checked)} /> Pago de contado</label>
        <details><summary className="cursor-pointer">Registrar una excepción simulada <Nota texto="El CFO no concede automáticamente estas atribuciones. Registre la autoridad y su justificación. No se habilitan ventas bajo costo ni se levantan bloqueos por mora." /></summary>
          <label className="block">Autoridad<select value={autoridad} onChange={(e) => setAutoridad(e.target.value as typeof autoridad)} className="ml-2 border p-2"><option value="">Seleccione</option><option value="gerencia_comercial">Gerencia Comercial</option><option value="direccion_financiera">Dirección Financiera</option></select></label>
          <label className="mt-2 block">Justificación<textarea value={motivo} maxLength={1000} onChange={(e) => setMotivo(e.target.value)} className="block w-full border p-2" /></label>
          <button type="button" disabled={!autoridad || motivo.trim().length < 10} className="mt-2 min-h-11 border px-3 disabled:opacity-50" onClick={() => {
            if (autoridad) setAutorizaciones([...autorizaciones.filter((a) => a.autoridad !== autoridad), { autoridad, motivo, usuario: `${autoridad}.demo` }]);
            setAutoridad(""); setMotivo("");
          }}>Registrar autoridad simulada</button>
          <ul>{autorizaciones.map((a) => <li key={a.autoridad}>{a.autoridad.replaceAll("_", " ")}: {a.motivo} <button type="button" className="underline" onClick={() => setAutorizaciones(autorizaciones.filter((x) => x !== a))}>Quitar</button></li>)}</ul>
        </details>
        <button className="min-h-11 rounded-doc bg-marino px-4 text-papel">Validar y guardar nueva versión</button>
        {error && <p role="alert" className="text-rechazo">{error}</p>}
      </fieldset>
    </form>
  </details>;
}
