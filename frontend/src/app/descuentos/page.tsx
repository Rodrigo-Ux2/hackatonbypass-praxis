import Link from "next/link";
import Form from "next/form";

import { ErrorNotice, PRIMARY_BUTTON, TABLE_HEADER, FIELD, ControlHeader, Figure, Data, Indicators, Read, TABLE_FRAME, Rules } from "@/components/control";
import { api, ApiFailure, type WeeklyControl, type SimulationStatus } from "@/lib/api";
import { shortDateFormat, numberFormat, currencyFormat } from "@/lib/format";

const columns = ["Vendedor", "Región", "Resultado", "Líneas", "Fuera de política", "Aprobables", "Bajo costo",
  "Precio fuera de lista", "Exceso sobre el tope", "Semanas seguidas", "Expediente"];

export default async function Discounts({ searchParams }: PageProps<"/descuentos">) {
  const parameters = await searchParams;
  const week = typeof parameters.end_week === "string" ? parameters.end_week : "";
  let control: WeeklyControl | null = null;
  let error = "";
  const cutoff = await api<SimulationStatus>("/simulation").then((s) => s.simulated_date, () => undefined);
  try {
    const query = week ? `?${new URLSearchParams({ end_week: week })}` : "";
    control = await api<WeeklyControl>(`/discounts/control${query}`);
  } catch (failure) {
    error = failure instanceof ApiFailure ? failure.message : "No se pudo conectar con el control de descuentos.";
  }
  const salespeople = [...(control?.salespeople ?? [])].sort((a, b) =>
    Number(a.result === "PASA") - Number(b.result === "PASA") || a.salesperson_id.localeCompare(b.salesperson_id));
  const belowCostWithinCap = salespeople.reduce((s, v) => s + v.lines_below_cost_within_cap, 0);

  const notPass = salespeople.filter((v) => v.result !== "PASA");
  const excess = salespeople.reduce((s, v) => s + (v.discount_excess_cop ?? 0), 0);
  const lose = salespeople.filter((v) => v.loses_quote_authority).length;
  const atBorder = salespeople.filter((v) => !v.loses_quote_authority && (v.consecutive_weeks_not_passing ?? 0) > 0).length;
  const approvable = salespeople.reduce((s, v) => s + v.approvable_lines, 0);
  const withDossier = notPass.filter((v) => v.alert_id).length;

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <ControlHeader area="/descuentos" title="Descuentos fuera de política" policies={["COM-POL-002"]}
        note="Cada semana se compara cada línea vendida con el tope de su segmento. Quien lo supera sin aprobación no pasa y llega a la Bandeja; el Analista evalúa si hubo beneficio, sin cambiar el resultado ni las medidas." />

      <Form action="/descuentos" scroll={false} className="surface flex flex-wrap items-end gap-4 p-4">
        <label className="text-sm font-semibold">Semana que termina el
          <input className={FIELD} type="date" name="end_week" required max={cutoff} defaultValue={control?.end_week ?? week} />
        </label>
        <button className={PRIMARY_BUTTON} type="submit">Consultar semana</button>
      </Form>

      {error && <ErrorNotice>{error}</ErrorNotice>}
      {control && <>
        <Indicators items={[
          { name: "Exceso sobre el tope", value: currencyFormat(excess), highlighted: excess > 0,
            detail: `${shortDateFormat(control.start_week)} — ${shortDateFormat(control.end_week)}` },
          { name: "Vendedores que pasan", value: numberFormat(control.pass_) },
          { name: "Vendedores que no pasan", value: numberFormat(control.not_pass) },
        ]} />

        <Read
          situation={<>
            <Data value={`${numberFormat(control.not_pass)} de ${numberFormat(control.pass_ + control.not_pass)}`} tone="rejection">Sobre el tope</Data>
            <div className="flex h-3 overflow-hidden bg-line-soft" role="img" aria-label={`${control.pass_} pasan y ${control.not_pass} no pasan`}>
              <span className="bg-success" style={{ width: `${(control.pass_ / Math.max(1, control.pass_ + control.not_pass)) * 100}%` }} />
              <span className="bg-rejection" style={{ width: `${(control.not_pass / Math.max(1, control.pass_ + control.not_pass)) * 100}%` }} />
            </div>
          </>}
          unactioned={<>
            {excess === 0
              ? <p>Nada sobre el tope esta semana.</p>
              : <>
                <Figure tone="rejection">{currencyFormat(excess)}</Figure>
                <p className="text-[14px]">por semana, mientras nadie lo revise</p>
              </>}
            {atBorder > 0 && <Data value={numberFormat(atBorder)}>{`Camino a perder cotización (${numberFormat(control.consecutive_weeks_threshold)} sem.)`}</Data>}
            {lose > 0 && <Data value={numberFormat(lose)} tone="rejection">Ya cotizan con revisión</Data>}
          </>}
          action={<>
            {withDossier > 0 && <Data value={numberFormat(withDossier)} tone="success">Expedientes por decidir</Data>}
            {approvable > 0 && <Data value={numberFormat(approvable)} tone="success">Líneas: pedir aprobación antes</Data>}
            {notPass.length === 0 && <p>Nada que corregir.</p>}
          </>}
        />

        <div className={TABLE_FRAME}>
          <table className="w-full text-sm">
            <caption className="sr-only">Resultado del control de descuentos por vendedor en la semana revisada.</caption>
            <thead><tr className={TABLE_HEADER}>
              {columns.map((c) => <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
            </tr></thead>
            <tbody>{salespeople.map((v) => <tr key={v.salesperson_id} className="border-b border-line-soft">
              <th scope="row" className="px-3 py-3 text-left font-semibold">{v.salesperson_id}</th>
              <td className="px-3 py-3">{v.region ?? "—"}</td>
              <td className={`px-3 py-3 font-semibold ${v.result === "PASA" ? "text-ink-2" : "text-rejection"}`}>{v.result}</td>
              {[v.lines, v.lines_outside_policy, v.approvable_lines, v.lines_below_cost, v.price_lines_outside_list].map((n, i) =>
                <td key={i} className="figure px-3 py-3">{numberFormat(n)}</td>)}
              <td className="figure px-3 py-3">{v.discount_excess_cop ? currencyFormat(v.discount_excess_cop) : "—"}</td>
              <td className="figure px-3 py-3">
                {v.consecutive_weeks_not_passing ? numberFormat(v.consecutive_weeks_not_passing) : "—"}
                {v.loses_quote_authority && <span className="block text-[12px] text-rejection">cotiza con revisión previa</span>}
              </td>
              <td className="px-3 py-3">{v.alert_id
                ? <Link className="text-navy underline" href={`/bandeja/${v.alert_id}`}>{v.alert_id}</Link>
                : v.result === "NO PASA" ? <span className="text-ink-3">Pendiente de barrido</span> : "—"}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <Rules items={[
          "Aprobables: líneas fuera de política que no superaban el tope especial; la aprobación se pide antes de cotizar y no es retroactiva.",
          `Con ${numberFormat(control.consecutive_weeks_threshold)} semanas seguidas fuera de política el vendedor pierde la facultad de cotizar sin revisión previa.`,
          ...(belowCostWithinCap > 0 ? [`${numberFormat(belowCostWithinCap)} líneas se vendieron bajo costo con un descuento permitido: es un problema de precio o costo, no del vendedor, y no cambia su resultado.`] : []),
        ]} />
      </>}
    </main>
  );
}
