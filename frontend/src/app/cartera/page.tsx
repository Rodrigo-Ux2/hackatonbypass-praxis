import Link from "next/link";

import { ErrorNotice, TABLE_HEADER, ControlHeader, Figure, Data, Indicators, Read, TABLE_FRAME, Rules } from "@/components/control";
import { CaseCard } from "@/components/case-card";
import { api, ApiFailure, type Alert, type ReceivablesControl, type AlertsList } from "@/lib/api";
import {
  TYPE_LABEL,
  receivablesIs,
  shortDateFormat,
  numberFormat,
  currencyFormat,
  count,
  byDecide,
} from "@/lib/format";

type Customer = ReceivablesControl["customers"][number];

/** Buckets and action of FIN-POL-004 section 4 (follow-up and escalation), with the policy's wording. */
const BUCKETS: Record<string, { name: string; action: string; short: string }> = {
  on_time: { name: "Al día", action: "Aún no vence.", short: "—" },
  "1_15": { name: "1 a 15 días", action: "Recordatorio de pago. Analista de cartera.", short: "Recordar pago" },
  "16_30": { name: "16 a 30 días", action: "Llamada y acuerdo de pago; alertar al vendedor.", short: "Llamar y pactar pago" },
  "31_60": { name: "31 a 60 días", action: "Pedidos nuevos solo de contado. Jefe de cartera.", short: "Solo de contado" },
  over_60: { name: "Más de 60 días", action: "Bloquear despachos y escalar a Dirección Financiera.", short: "Bloquear y escalar" },
};
/** From the healthiest bucket to the most severe; the color only reinforces the bucket's name. */
const BUCKET_COLOR: Record<string, string> = {
  on_time: "bg-line", "1_15": "bg-rejection/25", "16_30": "bg-rejection/50", "31_60": "bg-rejection/75", over_60: "bg-rejection",
};
const columns = ["Cliente", "Vencido", "Peor tramo", "Saldo y cupo", "Del vencido total", "Días de pago", "Expedientes"];
const pct = (v: number | null | undefined) =>
  v == null ? "—" : `${v.toLocaleString("es-CO", { maximumFractionDigits: 1 })}%`;

function Dossiers({ ids, alerts }: { ids: string[]; alerts: Map<string, Alert> }) {
  if (ids.length === 0) return <span className="text-ink-3">Sin expediente</span>;
  return (
    <ul className="space-y-1">
      {ids.map((id) => {
        const alert = alerts.get(id);
        return (
          <li key={id}>
            <Link className="text-navy underline" href={`/bandeja/${id}`}>{id}</Link>
            {alert && <span className="text-ink-3"> · {TYPE_LABEL[alert.type] ?? alert.type}</span>}
          </li>
        );
      })}
    </ul>
  );
}

function PaymentDays({ customer }: { customer: Customer }) {
  const { median_historical_payment_days: before, median_recent_payment_days: now } = customer;
  if (before == null || now == null) return <span className="text-ink-3">Sin historia suficiente</span>;
  return (
    <>
      <span className="figure">{numberFormat(before)} → {numberFormat(now)}</span>
      {customer.trend && <span className="block text-[12px] font-semibold text-rejection">paga cada vez más tarde</span>}
    </>
  );
}

export default async function Receivables() {
  let control: ReceivablesControl | null = null;
  let alerts: Alert[] = [];
  let error = "";
  try {
    const [response, list_price] = await Promise.all([api<ReceivablesControl>("/receivables/control"), api<AlertsList>("/alerts")]);
    control = response;
    alerts = list_price.alerts.filter(receivablesIs);
  } catch (failure) {
    error = failure instanceof ApiFailure ? failure.message : "No se pudo conectar con el control de cartera.";
  }
  const byId = new Map(alerts.map((a) => [a.alert_id, a]));
  const byDecideToday = alerts.filter((a) => a.inbox === "inbox" && byDecide(a.status));

  const balance = (bucket: string) => control?.buckets.find((t) => t.bucket === bucket)?.balance_cop ?? 0;
  const bucketCustomers = (bucket: string) => control?.buckets.find((t) => t.bucket === bucket)?.customers ?? 0;
  const openTotal = control?.buckets.reduce((s, t) => s + t.balance_cop, 0) ?? 0;

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <ControlHeader area="/cartera" title="Mora y deterioro de cartera" policies={["FIN-POL-004"]}
        note="Revisión diaria de antigüedad, saldo frente al cupo, peso en el vencido total y tendencia de pago. Un saldo vencido es exposición, no una pérdida." />

      {error && <ErrorNotice>{error}</ErrorNotice>}
      {control && (
        <>
          <Indicators items={[
            { name: "Vencido total", value: currencyFormat(control.total_overdue_cop), highlighted: control.total_overdue_cop > 0,
              detail: `al ${shortDateFormat(control.cutoff_date)}` },
            { name: "Más de 15 días", value: numberFormat(control.customers_over_15) },
            { name: "Sobre su cupo", value: numberFormat(control.customers_over_credit_limit) },
            { name: "Pagan más tarde", value: numberFormat(control.trend_customers), note: "Mediana reciente de días de pago mayor a 1,5 veces su histórico." },
          ]} />

          <Read
            situation={<>
              <div className="flex h-3 overflow-hidden bg-line-soft" role="img"
                aria-label={control.buckets.map((t) => `${BUCKETS[t.bucket].name}: ${currencyFormat(t.balance_cop)}`).join("; ")}>
                {control.buckets.map((t) => (
                  <span key={t.bucket} className={BUCKET_COLOR[t.bucket]} style={{ width: `${openTotal ? (t.balance_cop / openTotal) * 100 : 0}%` }} />
                ))}
              </div>
              <ul className="space-y-1 text-[14px]">
                {control.buckets.map((t) => (
                  <li key={t.bucket} className="flex items-center gap-2">
                    <span aria-hidden className={`size-2.5 shrink-0 ${BUCKET_COLOR[t.bucket]}`} />
                    <span>{BUCKETS[t.bucket].name}</span>
                    <span className="figure ml-auto text-[13px] text-ink-3">{count(t.customers, "cliente")}</span>
                    <span className="figure w-32 text-right font-semibold text-ink">{currencyFormat(t.balance_cop)}</span>
                  </li>
                ))}
              </ul>
            </>}
            unactionedNote="Lo vencido entre 16 y 30 días pasa a 31-60 en menos de dos semanas si no se cobra; ahí la política exige vender solo de contado. Es exposición, no pérdida."
            unactioned={<>
              <Figure tone="rejection">{currencyFormat(balance("16_30"))}</Figure>
              <p className="text-[14px]">pasa a 31–60 días en ≤ 2 semanas</p>
              <Data value={currencyFormat(balance("over_60"))} tone="rejection">Ya en más de 60 días</Data>
              {control.customers_over_credit_limit > 0 && <Data value={numberFormat(control.customers_over_credit_limit)}>Clientes sobre cupo</Data>}
            </>}
            action={<>
              {["16_30", "31_60", "over_60"].filter((t) => bucketCustomers(t) > 0).map((t) => (
                <Data key={t} value={count(bucketCustomers(t), "cliente")}>{BUCKETS[t].short}</Data>
              ))}
              {byDecideToday.length > 0 && <Data value={numberFormat(byDecideToday.length)} tone="success">Expedientes por decidir</Data>}
            </>}
          />

          <section aria-labelledby="titulo-decidir">
            <h2 id="titulo-decidir" className="font-display text-[22px] font-semibold">
              Por decidir · {numberFormat(byDecideToday.length)}
            </h2>
            {byDecideToday.length === 0 ? (
              <p className="mt-2 text-ink-2">Nada por decidir.</p>
            ) : (
              <ul className="mt-3 grid gap-2.5 md:grid-cols-2 xl:grid-cols-3">
                {byDecideToday.map((a) => <CaseCard key={a.alert_id} alert={a} />)}
              </ul>
            )}
          </section>
          <section aria-labelledby="titulo-clientes">
            <h2 id="titulo-clientes" className="font-display text-[22px] font-semibold">
              Clientes en seguimiento · {numberFormat(control.customers.length)}
            </h2>
            <div className={`mt-3 ${TABLE_FRAME}`}>
              <table className="w-full text-sm">
                <caption className="sr-only">
                  Clientes con facturas de más de 15 días, saldo sobre el cupo, más del 10% del vencido total, pago cada vez
                  más tarde o un expediente de cartera, de mayor a menor vencido.
                </caption>
                <thead>
                  <tr className={TABLE_HEADER}>
                    {columns.map((c) => <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {control.customers.map((c) => (
                    <tr key={c.customer_id} className="border-b border-line-soft align-top">
                      <th scope="row" className="px-3 py-3 text-left font-normal">
                        <span className="font-semibold">{c.customer_id}</span>
                        <span className="block text-[12px] text-ink-3">{c.segment}</span>
                      </th>
                      <td className="figure px-3 py-3">{currencyFormat(c.overdue_balance_cop)}</td>
                      <td className="px-3 py-3">
                        {BUCKETS[c.bucket].name}
                        {c.max_overdue_days != null && c.max_overdue_days > 0 && (
                          <span className="block text-[12px] text-ink-3">factura más atrasada: {c.max_overdue_days} días</span>
                        )}
                      </td>
                      <td className="px-3 py-3">
                        <span className="figure">{currencyFormat(c.open_balance_cop)}</span>
                        <span className="block text-[12px] text-ink-3">cupo {currencyFormat(c.credit_limit_cop)}</span>
                        {c.over_credit_limit && <span className="block text-[12px] font-semibold text-rejection">sobre el cupo</span>}
                      </td>
                      <td className="figure px-3 py-3">{pct(c.pct_total_overdue)}</td>
                      <td className="px-3 py-3"><PaymentDays customer={c} /></td>
                      <td className="px-3 py-3"><Dossiers ids={c.alert_ids} alerts={byId} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <Rules items={[
            "Días de pago: mediana del histórico del cliente frente a sus facturas recientes. Paga cada vez más tarde cuando la reciente supera 1,5 veces la histórica.",
            "Un saldo sobre el cupo abre expediente solo si además tiene facturas con más de 15 días vencidas.",
            "Concentración (más del 10% del vencido total) y el tramo de más de 60 días piden decisión cuando el vencido llega a 5 millones; con menos, quedan como seguimiento rutinario.",
            ...Object.values(BUCKETS).filter((t) => t.short !== "—").map((t) => `${t.name}: ${t.action}`),
          ]} />
        </>
      )}
    </main>
  );
}
