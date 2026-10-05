import Link from "next/link";

import { TABLE_HEADER, TABLE_FRAME } from "@/components/control";
import { Note } from "@/components/labels";
import type { ReplenishmentControl } from "@/lib/api";
import { shortDateFormat, numberFormat, currencyFormat } from "@/lib/format";

const STATUS: Record<string, string> = {
  critical: "Crítico", in_danger: "En peligro", delayed_po: "Orden retrasada", below_min: "Bajo el mínimo",
};
const WAREHOUSE: Record<string, string> = { "BOD-MDE": "Medellín", "BOD-BOG": "Bogotá" };

/** Daily OPE-POL-007 control: coverage, overdue orders and projected stockout at the cutoff date. */
export function StockoutRisk({ control, error }: { control: ReplenishmentControl | null; error: string }) {
  return (
    <section aria-labelledby="titulo-riesgo">
      <h2 id="titulo-riesgo" className="flex items-center gap-2 font-display text-[22px] font-semibold">
        Riesgo de quiebre al día
        <Note align="left" text={`Cobertura = existencia ÷ salidas promedio de 30 días, contra el mínimo de su clase. El quiebre se proyecta con la demanda del modelo${control?.trained_model_until ? ` entrenado hasta el ${shortDateFormat(control.trained_model_until)}` : " (promedio de 30 días: no hay modelo entrenado a este corte)"}; una orden vencida no cuenta como suministro.`} />
      </h2>
      {error && <p role="alert" className="mt-3 text-rejection">{error}</p>}
      {control && control.rows.length === 0 && <p className="mt-3 text-ink-2">Todo con cobertura.</p>}
      {control && control.rows.length > 0 && (
        <div className={`mt-3 ${TABLE_FRAME}`}>
          <table className="w-full text-sm">
            <caption className="sr-only">Productos bajo su cobertura mínima o con órdenes vencidas al corte.</caption>
            <thead><tr className={TABLE_HEADER}>
              {["Producto", "Estado", "Cobertura", "Quiebre estimado", "Orden vencida", "Próxima entrega", "Ventas en riesgo", "Expediente"].map((c) =>
                <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
            </tr></thead>
            <tbody>{control.rows.map((f) => (
              <tr key={`${f.sku}:${f.warehouse_id}`} className="border-b border-line-soft align-top">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  <span className="font-semibold">{f.sku}</span> · {WAREHOUSE[f.warehouse_id] ?? f.warehouse_id}
                  <span className="block text-[12px] text-ink-3">{f.line} · clase {f.abc_class} · {f.supplier_id}</span>
                </th>
                <td className={`px-3 py-3 font-semibold ${f.status === "critical" || f.status === "in_danger" ? "text-rejection" : "text-ink-2"}`}>
                  {STATUS[f.status]}
                </td>
                <td className="figure px-3 py-3">{f.coverage_days == null ? "—" : `${numberFormat(f.coverage_days)} días`}
                  <span className="block text-[12px] text-ink-3">mínimo {f.min_coverage_days}</span></td>
                <td className="figure px-3 py-3">{f.estimated_stockout_date ? shortDateFormat(f.estimated_stockout_date) : "—"}
                  <span className="block text-[12px] text-ink-3">{numberFormat(f.projected_daily_demand)} u./día · {f.demand_method === "lightgbm" ? "LightGBM" : "30 días"}</span></td>
                <td className="px-3 py-3">{f.overdue_po
                  ? <>{f.overdue_po} · {f.supplier_overdue_po}<span className="block text-[12px] text-ink-3">venció el {shortDateFormat(f.expected_date_overdue_po!)} · {numberFormat(f.overdue_po_units)} u.</span></>
                  : "—"}</td>
                <td className="figure px-3 py-3">{f.next_arrival ? shortDateFormat(f.next_arrival) : "Sin entrega programada"}</td>
                <td className="figure px-3 py-3">{f.sales_in_risk_cop ? currencyFormat(f.sales_in_risk_cop) : "—"}</td>
                <td className="px-3 py-3">{f.alert_id
                  ? <Link className="text-navy underline" href={`/bandeja/${f.alert_id}`}>{f.alert_id}</Link>
                  : <span className="text-ink-3">{f.status === "below_min" && f.abc_class === "C" ? "Sin acción (clase C)" : "Pendiente de barrido"}</span>}
                  {f.inbox === "digest" && <span className="block text-[12px] text-ink-3">aviso en el Digest</span>}</td>
              </tr>))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
