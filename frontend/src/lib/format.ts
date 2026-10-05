const weights = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const number = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
const longDate = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const shortDate = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const dateTime = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Bogota" });

export const currencyFormat = (value: number | null | undefined) => value == null ? "No cuantificado" : weights.format(value);
export const numberFormat = (value: number) => number.format(value);
/** Abbreviated pesos for chart labels: $ 346,2 M or $ 820 mil. The full figure goes in the detail. */
export const shortCurrencyFormat = (value: number) =>
  Math.abs(value) >= 1_000_000 ? `$ ${number.format(value / 1_000_000)} M`
    : Math.abs(value) >= 1_000 ? `$ ${number.format(Math.round(value / 1_000))} mil` : weights.format(value);
export const longDateFormat = (iso: string) => longDate.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
export const shortDateFormat = (iso: string) => shortDate.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
export const dateTimeFormat = (iso: string) => dateTime.format(new Date(iso));

export function valueFormat(value: unknown): string {
  if (typeof value === "number") return numberFormat(value);
  if (value === null || value === undefined) return "—";
  return String(value);
}

export const STATUS_LABEL: Record<string, string> = {
  new: "Nueva",
  in_analysis: "En análisis",
  proposal: "Propuesta lista",
  insufficient_evidence: "Evidencia insuficiente",
  approved: "Aprobada",
  rejected: "Rechazada",
  executed: "Ejecutada",
  resolved: "Resuelta",
  unresolved: "Sin resolver",
  error: "Error",
};

export const TYPE_LABEL: Record<string, string> = {
  erosion_margin: "Margen",
  growing_arrears: "Mora creciente",
  stockout_stock: "Inventario",
  discount_outside_policy: "Descuentos",
  churning_customer: "Clientes",
  price_outside_list: "Precios",
  sale_below_cost: "Bajo costo",
  cost_rise_without_adjustment: "Costos",
  delayed_po: "Compras",
  receivables_concentration: "Concentración de cartera",
  overdue_receivables: "Cartera vencida",
  over_credit_limit: "Sobre cupo",
  statistical_anomaly: "Anomalía",
};

/** FIN-POL-004 alerts: they live in the Receivables tab, not in the Inbox. */
export const RECEIVABLES_TYPES = new Set(["growing_arrears", "overdue_receivables", "over_credit_limit", "receivables_concentration"]);
export const receivablesIs = (alert: { type: string }) => RECEIVABLES_TYPES.has(alert.type);

export const IMPACT_LABEL: Record<string, string> = {
  at_risk: "en riesgo",
  recoverable: "recuperables",
  tied_up_capital: "inmovilizados",
  realized_loss: "de pérdida facturada",
};

const DECIDED_STATUSES = new Set(["approved", "rejected", "executed", "resolved", "unresolved"]);

/** An alert remains undecided until it has a human verdict. */
export const byDecide = (status: string) => !DECIDED_STATUSES.has(status);

/** A, B, C… to cite each recorded query as an annex of the case. */
export function annexLetters(queryIds: string[]): Map<string, string> {
  return new Map([...queryIds].sort().map((id, i) => [id, String.fromCharCode(65 + i)]));
}

/** "1 cliente", "3 clientes": number with the word in singular or plural. */
export const count = (n: number, singular: string, plural = `${singular}s`) => `${numberFormat(n)} ${n === 1 ? singular : plural}`;

/** Classifying the rejection lets the agents learn management's criterion in similar cases. */
export const REJECTION_REASONS = {
  incorrect_data: "Los datos o el análisis son incorrectos",
  disproportionate_action: "La acción es desproporcionada",
  already_handled: "El caso ya está gestionado",
  policy_not_applicable: "La política no aplica a este caso",
  prefers_other_action: "Prefiero otra acción",
  other: "Otro motivo",
} as const;
