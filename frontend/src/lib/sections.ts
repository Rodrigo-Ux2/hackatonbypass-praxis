import type { components } from "./api-types";
import { byDecide } from "./format";

type Alert = components["schemas"]["Alert"];

export const MODULES = [
  { href: "/churn", name: "Fuga de clientes", label: "Retención comercial", icon: "customers", type: "churning_customer", types: ["churning_customer"], description: "Detecta cambios en la compra y prepara la próxima acción comercial.", color: "blue" },
  { href: "/cartera", name: "Mora y cartera", label: "Salud financiera", icon: "receivables", type: "growing_arrears", types: ["growing_arrears", "overdue_receivables", "over_credit_limit", "receivables_concentration"], description: "Revisa pagos vencidos, cupos y clientes que necesitan seguimiento.", color: "cyan" },
  { href: "/descuentos", name: "Descuentos", label: "Control comercial", icon: "discount", type: "discount_outside_policy", types: ["discount_outside_policy"], description: "Identifica descuentos fuera de política y revisa cada excepción.", color: "blue" },
  { href: "/ventas-bajo-costo", name: "Ventas bajo costo", label: "Pérdidas facturadas", icon: "loss", type: "sale_below_cost", types: ["sale_below_cost"], description: "Revisa las ventas con pérdida y sus informes para gerencia.", color: "pink" },
  { href: "/margen", name: "Erosión del margen", label: "Rentabilidad", icon: "margin", type: "erosion_margin", types: ["erosion_margin", "cost_rise_without_adjustment", "price_outside_list"], description: "Entiende qué afecta la rentabilidad y evalúa ajustes de precio.", color: "blue" },
  { href: "/inventario", name: "Quiebre de stock", label: "Abastecimiento", icon: "stock", type: "stockout_stock", types: ["stockout_stock", "delayed_po"], description: "Anticipa faltantes y revisa cobertura, compras y entregas.", color: "cyan" },
] as const;

export const SECTIONS = [
  { href: "/dashboard", name: "Dashboard", icon: "dashboard" },
  ...MODULES,
  { href: "/consumo-ia", name: "Consumo de IA", icon: "ai" },
];

export function moduleOf(type: string) {
  return MODULES.find((m) => (m.types as readonly string[]).includes(type));
}

export function pending(alert: Alert) {
  return byDecide(alert.status) && !alert.closed_by_repurchase && alert.episode_status !== "closed";
}
