const pesos = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
const numero = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
const fechaLarga = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const fechaCorta = new Intl.DateTimeFormat("es-CO", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const fechaHora = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeStyle: "short", timeZone: "America/Bogota" });

export const formatoPesos = (valor: number | null | undefined) => valor == null ? "No cuantificado" : pesos.format(valor);
export const formatoNumero = (valor: number) => numero.format(valor);
/** Pesos abreviados para etiquetas de gráficos: $ 346,2 M o $ 820 mil. La cifra completa va en el detalle. */
export const formatoPesosCorto = (valor: number) =>
  Math.abs(valor) >= 1_000_000 ? `$ ${numero.format(valor / 1_000_000)} M`
    : Math.abs(valor) >= 1_000 ? `$ ${numero.format(Math.round(valor / 1_000))} mil` : pesos.format(valor);
export const formatoFechaLarga = (iso: string) => fechaLarga.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
export const formatoFechaCorta = (iso: string) => fechaCorta.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
export const formatoFechaHora = (iso: string) => fechaHora.format(new Date(iso));

export function formatoValor(valor: unknown): string {
  if (typeof valor === "number") return formatoNumero(valor);
  if (valor === null || valor === undefined) return "—";
  return String(valor);
}

export const ETIQUETA_ESTADO: Record<string, string> = {
  nueva: "Nueva",
  en_analisis: "En análisis",
  propuesta: "Propuesta lista",
  evidencia_insuficiente: "Evidencia insuficiente",
  aprobada: "Aprobada",
  rechazada: "Rechazada",
  ejecutada: "Ejecutada",
  resuelta: "Resuelta",
  sin_resolver: "Sin resolver",
  error: "Error",
};

export const ETIQUETA_TIPO: Record<string, string> = {
  margen_erosion: "Margen",
  mora_creciente: "Mora creciente",
  quiebre_stock: "Inventario",
  descuento_fuera_politica: "Descuentos",
  cliente_en_fuga: "Clientes",
  precio_fuera_lista: "Precios",
  venta_bajo_costo: "Bajo costo",
  alza_costo_sin_ajuste: "Costos",
  oc_retrasada: "Compras",
  concentracion_cartera: "Concentración de cartera",
  cartera_vencida: "Cartera vencida",
  sobrecupo: "Sobre cupo",
  anomalia_estadistica: "Anomalía",
};

/** Alertas de FIN-POL-004: viven en la pestaña Cartera, no en la Bandeja. */
export const TIPOS_CARTERA = new Set(["mora_creciente", "cartera_vencida", "sobrecupo", "concentracion_cartera"]);
export const esDeCartera = (alerta: { tipo: string }) => TIPOS_CARTERA.has(alerta.tipo);

export const ETIQUETA_IMPACTO: Record<string, string> = {
  en_riesgo: "en riesgo",
  recuperable: "recuperables",
  capital_inmovilizado: "inmovilizados",
  perdida_realizada: "de pérdida facturada",
};

const ESTADOS_DECIDIDOS = new Set(["aprobada", "rechazada", "ejecutada", "resuelta", "sin_resolver"]);

/** Una alerta sigue por decidir mientras no tenga dictamen humano. */
export const porDecidir = (estado: string) => !ESTADOS_DECIDIDOS.has(estado);

/** A, B, C… para citar cada consulta registrada como anexo del expediente. */
export function letrasAnexo(queryIds: string[]): Map<string, string> {
  return new Map([...queryIds].sort().map((id, i) => [id, String.fromCharCode(65 + i)]));
}

/** "1 cliente", "3 clientes": número con la palabra en singular o plural. */
export const contar = (n: number, singular: string, plural = `${singular}s`) => `${formatoNumero(n)} ${n === 1 ? singular : plural}`;

/** Clasificar el rechazo permite a los agentes aprender el criterio de la gerencia en casos parecidos. */
export const MOTIVOS_RECHAZO = {
  dato_incorrecto: "Los datos o el análisis son incorrectos",
  accion_desproporcionada: "La acción es desproporcionada",
  ya_gestionado: "El caso ya está gestionado",
  politica_no_aplica: "La política no aplica a este caso",
  prefiere_otra_accion: "Prefiero otra acción",
  otro: "Otro motivo",
} as const;
