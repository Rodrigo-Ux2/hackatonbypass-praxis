import type { components } from "./api-tipos";
import { porDecidir } from "./formato";

type Alerta = components["schemas"]["Alerta"];

export const MODULOS = [
  { href: "/churn", nombre: "Fuga de clientes", etiqueta: "Retención comercial", icono: "clientes", tipo: "cliente_en_fuga", tipos: ["cliente_en_fuga"], descripcion: "Detecta cambios en la compra y prepara la próxima acción comercial.", color: "azul" },
  { href: "/cartera", nombre: "Mora y cartera", etiqueta: "Salud financiera", icono: "cartera", tipo: "mora_creciente", tipos: ["mora_creciente", "cartera_vencida", "sobrecupo", "concentracion_cartera"], descripcion: "Revisa pagos vencidos, cupos y clientes que necesitan seguimiento.", color: "ambar" },
  { href: "/descuentos", nombre: "Descuentos", etiqueta: "Control comercial", icono: "descuento", tipo: "descuento_fuera_politica", tipos: ["descuento_fuera_politica"], descripcion: "Identifica descuentos fuera de política y revisa cada excepción.", color: "violeta" },
  { href: "/ventas-bajo-costo", nombre: "Ventas bajo costo", etiqueta: "Pérdidas facturadas", icono: "perdida", tipo: "venta_bajo_costo", tipos: ["venta_bajo_costo"], descripcion: "Revisa las ventas con pérdida y sus informes para gerencia.", color: "rosa" },
  { href: "/margen", nombre: "Erosión del margen", etiqueta: "Rentabilidad", icono: "margen", tipo: "margen_erosion", tipos: ["margen_erosion", "alza_costo_sin_ajuste", "precio_fuera_lista"], descripcion: "Entiende qué afecta la rentabilidad y simula ajustes de precio.", color: "verde" },
  { href: "/inventario", nombre: "Quiebre de stock", etiqueta: "Abastecimiento", icono: "stock", tipo: "quiebre_stock", tipos: ["quiebre_stock", "oc_retrasada"], descripcion: "Anticipa faltantes y revisa cobertura, compras y entregas.", color: "cian" },
] as const;

export const SECCIONES = [
  { href: "/dashboard", nombre: "Dashboard", icono: "dashboard" },
  ...MODULOS,
  { href: "/consumo-ia", nombre: "Consumo de IA", icono: "ia" },
];

export function moduloDe(tipo: string) {
  return MODULOS.find((m) => (m.tipos as readonly string[]).includes(tipo));
}

export function pendiente(alerta: Alerta) {
  return porDecidir(alerta.estado) && !alerta.cerrada_por_recompra && alerta.estado_episodio !== "cerrado";
}
