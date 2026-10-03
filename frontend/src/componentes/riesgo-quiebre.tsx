import Link from "next/link";

import { api, FalloApi, type ControlAbastecimiento } from "@/lib/api";
import { formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";

const ESTADO: Record<string, string> = {
  critico: "Crítico", en_peligro: "En peligro", oc_retrasada: "Orden retrasada", bajo_minimo: "Bajo el mínimo",
};
const BODEGA: Record<string, string> = { "BOD-MDE": "Medellín", "BOD-BOG": "Bogotá" };

/** Control diario de OPE-POL-007: cobertura, órdenes vencidas y quiebre proyectado al día simulado. */
export async function RiesgoQuiebre() {
  let control: ControlAbastecimiento | null = null;
  let error = "";
  try {
    control = await api<ControlAbastecimiento>("/inventario/riesgo");
  } catch (fallo) {
    error = fallo instanceof FalloApi ? fallo.message : "No se pudo consultar el riesgo de quiebre.";
  }
  return (
    <section aria-labelledby="titulo-riesgo" className="my-6 border-y border-linea py-5">
      <h2 id="titulo-riesgo" className="text-xl font-semibold">Riesgo de quiebre al día</h2>
      <p className="mt-1 max-w-3xl text-sm text-tinta-2">
        Cobertura = existencia ÷ salidas promedio de 30 días, contra el mínimo de su clase. El quiebre se proyecta con la
        demanda del modelo{control?.modelo_entrenado_hasta ? ` entrenado hasta el ${formatoFechaCorta(control.modelo_entrenado_hasta)}` : " (promedio de 30 días: no hay un modelo entrenado hasta este corte)"} y
        una orden vencida no cuenta como suministro. Los casos con proveedor incumplido o críticos llegan a la Bandeja con
        opciones evaluadas por JEV.
      </p>
      {error && <p role="alert" className="mt-3 text-rechazo">{error}</p>}
      {control && control.filas.length === 0 && <p className="mt-3 text-tinta-2">Ningún producto está bajo su cobertura mínima ni tiene órdenes vencidas.</p>}
      {control && control.filas.length > 0 && (
        <div className="mt-3 overflow-x-auto border border-linea bg-papel">
          <table className="w-full text-sm">
            <caption className="sr-only">Productos bajo su cobertura mínima o con órdenes vencidas al corte.</caption>
            <thead><tr className="border-b border-linea text-left text-tinta-2">
              {["Producto", "Estado", "Cobertura", "Quiebre estimado", "Orden vencida", "Próxima entrega", "Ventas en riesgo", "Expediente"].map((c) =>
                <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
            </tr></thead>
            <tbody>{control.filas.map((f) => (
              <tr key={`${f.sku}:${f.bodega_id}`} className="border-b border-linea-suave align-top">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  <span className="font-mono">{f.sku}</span> · {BODEGA[f.bodega_id] ?? f.bodega_id}
                  <span className="block text-[12px] text-tinta-3">{f.linea} · clase {f.clase_abc} · {f.proveedor_id}</span>
                </th>
                <td className={`px-3 py-3 font-semibold ${f.estado === "critico" || f.estado === "en_peligro" ? "text-rechazo" : "text-tinta-2"}`}>
                  {ESTADO[f.estado]}
                </td>
                <td className="cifra px-3 py-3">{f.cobertura_dias == null ? "—" : `${formatoNumero(f.cobertura_dias)} días`}
                  <span className="block text-[12px] text-tinta-3">mínimo {f.cobertura_minima_dias}</span></td>
                <td className="cifra px-3 py-3">{f.fecha_quiebre_estimada ? formatoFechaCorta(f.fecha_quiebre_estimada) : "—"}
                  <span className="block text-[12px] text-tinta-3">{formatoNumero(f.demanda_diaria_proyectada)} u./día · {f.metodo_demanda === "lightgbm" ? "LightGBM" : "30 días"}</span></td>
                <td className="px-3 py-3">{f.oc_vencida
                  ? <>{f.oc_vencida} · {f.oc_vencida_proveedor}<span className="block text-[12px] text-tinta-3">venció el {formatoFechaCorta(f.oc_vencida_fecha_esperada!)} · {formatoNumero(f.oc_vencida_unidades)} u.</span></>
                  : "—"}</td>
                <td className="cifra px-3 py-3">{f.proxima_llegada ? formatoFechaCorta(f.proxima_llegada) : "Sin entrega programada"}</td>
                <td className="cifra px-3 py-3">{f.ventas_en_riesgo_cop ? formatoPesos(f.ventas_en_riesgo_cop) : "—"}</td>
                <td className="px-3 py-3">{f.alert_id
                  ? <Link className="font-mono underline" href={`/bandeja/${f.alert_id}`}>{f.alert_id}</Link>
                  : <span className="text-tinta-3">{f.estado === "bajo_minimo" && f.clase_abc === "C" ? "Sin acción (clase C)" : "Pendiente de barrido"}</span>}
                  {f.bandeja === "digest" && <span className="block text-[12px] text-tinta-3">aviso en el Digest</span>}</td>
              </tr>))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
