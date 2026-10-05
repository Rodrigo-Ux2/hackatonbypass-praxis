"use client";

import { useState, useTransition } from "react";
import { prepareOffer } from "@/app/actions";
import type { components } from "@/lib/api-types";
import { Note } from "@/components/labels";
import { legible } from "@/lib/display";

type Schemas = components["schemas"];
export function PrepareOffer({ alertId, version, alternatives }: { alertId: string; version: number; alternatives: Schemas["Alternative"][] }) {
  const [action, setAction] = useState(alternatives[0]?.action_id ?? "");
  const [lines, setLines] = useState([{ sku: "", quantity: 1, discount_pct: 0 }]);
  const [cash, setCash] = useState(true);
  const [authority, setAuthority] = useState<"" | "commercial_management" | "financial_direction">("");
  const [reason, setReason] = useState("");
  const [authorizations, setAuthorizations] = useState<Schemas["SimulatedAuthorization"][]>([]);
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  return <details className="mt-8 border-t border-line pt-4"><summary className="cursor-pointer font-semibold">Preparar una oferta concreta</summary>
    <p className="my-3 flex items-center gap-1 text-sm text-ink-2">Crea una versión nueva por aprobar
      <Note text="Use los productos habituales del anexo. Precio, costo, margen, disponibilidad y crédito se validan al corte. Si faltan datos, complete primero las tareas de diagnóstico." /></p>
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); start(async () => {
      const r = await prepareOffer(alertId, { action_id: action, package_version: version, lines, cash, authorizations, user: "cfo", role: "management" });
      setError(r.ok ? "" : r.message);
    }); }}>
      <fieldset disabled={pending} className="space-y-4">
        <label className="block">Plan<select value={action} onChange={(e) => setAction(e.target.value)} className="mt-1 block w-full border p-2">{alternatives.map((a) => <option key={a.action_id} value={a.action_id}>{a.description}</option>)}</select></label>
        {lines.map((l, i) => <div key={i} className="flex flex-wrap gap-3 rounded-doc border border-line p-3">
          <label>Producto<input required value={l.sku} onChange={(e) => setLines(lines.map((x, j) => j === i ? { ...x, sku: e.target.value.trim().toUpperCase() } : x))} className="block w-28 border p-2" placeholder="P0001" /></label>
          <label>Cantidad<input required type="number" min={1} max={100000} step={1} value={l.quantity} onChange={(e) => setLines(lines.map((x, j) => j === i ? { ...x, quantity: Number(e.target.value) } : x))} className="block w-28 border p-2" /></label>
          <label>Descuento %<input required type="number" min={0} max={99.99} step={0.01} value={l.discount_pct} onChange={(e) => setLines(lines.map((x, j) => j === i ? { ...x, discount_pct: Number(e.target.value) } : x))} className="block w-28 border p-2" /></label>
          {lines.length > 1 && <button type="button" onClick={() => setLines(lines.filter((_, j) => j !== i))} className="underline">Quitar</button>}
        </div>)}
        <button type="button" disabled={lines.length >= 10} onClick={() => setLines([...lines, { sku: "", quantity: 1, discount_pct: 0 }])} className="min-h-11 border px-3">Agregar producto</button>
        <label className="block"><input type="checkbox" checked={cash} onChange={(e) => setCash(e.target.checked)} /> Pago de contado</label>
        <details><summary className="cursor-pointer">Registrar una excepción autorizada <Note text="El CFO no concede automáticamente estas atribuciones. Registre la autoridad y su justificación. No se habilitan ventas bajo costo ni se levantan bloqueos por mora." /></summary>
          <label className="block">Autoridad<select value={authority} onChange={(e) => setAuthority(e.target.value as typeof authority)} className="ml-2 border p-2"><option value="">Seleccione</option><option value="commercial_management">Gerencia Comercial</option><option value="financial_direction">Dirección Financiera</option></select></label>
          <label className="mt-2 block">Justificación<textarea value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)} className="block w-full border p-2" /></label>
          <button type="button" disabled={!authority || reason.trim().length < 10} className="mt-2 min-h-11 border px-3 disabled:opacity-50" onClick={() => {
            if (authority) setAuthorizations([...authorizations.filter((a) => a.authority !== authority), { authority, reason, user: authority }]);
            setAuthority(""); setReason("");
          }}>Registrar autorización</button>
          <ul>{authorizations.map((a) => <li key={a.authority}>{legible(a.authority)}: {a.reason} <button type="button" className="underline" onClick={() => setAuthorizations(authorizations.filter((x) => x !== a))}>Quitar</button></li>)}</ul>
        </details>
        <button className="min-h-11 rounded-doc bg-navy px-4 text-paper">Validar y guardar nueva versión</button>
        {error && <p role="alert" className="text-rejection">{error}</p>}
      </fieldset>
    </form>
  </details>;
}
