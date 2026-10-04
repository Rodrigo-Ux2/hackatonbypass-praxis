import { AvisoError, Indicadores } from "@/componentes/control";
import { Icono } from "@/componentes/icono";
import { ListadoArea } from "@/componentes/listado-area";
import { api, type ListaAlertas } from "@/lib/api";
import { formatoNumero, formatoPesos } from "@/lib/formato";
import { MODULOS, pendiente } from "@/lib/secciones";
import { resumenBandeja } from "@/lib/digest";

export async function PaginaArea({ tipo }: { tipo: "cliente_en_fuga" | "venta_bajo_costo" }) {
  const m = MODULOS.find((m) => m.tipo === tipo)!;
  const bajoCosto = tipo === "venta_bajo_costo";
  let lista: ListaAlertas | null = null;
  try { lista = await api<ListaAlertas>(`/alertas?tipo=${tipo}`); } catch { /* Error visible abajo. */ }
  const alertas = (lista?.alertas ?? []).filter((a) => a.tipo === tipo);
  const activas = alertas.filter(pendiente);
  const resumen = resumenBandeja(alertas);
  const montoConocido = activas.some((a) => a.impacto.monto_cop != null);
  const monto = !activas.length ? 0 : montoConocido ? bajoCosto ? resumen.perdidas : resumen.enRiesgo : null;
  return <main className="mx-auto max-w-[1500px] space-y-7 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex items-start gap-4"><span className={`grid size-12 shrink-0 place-items-center rounded-2xl color-${m.color}`}><Icono nombre={m.icono} size={25} /></span><div><p className="eyebrow">{m.etiqueta}</p><h1 className="mt-1 font-display text-3xl font-semibold tracking-[-0.04em]">{m.nombre}</h1><p className="mt-2 max-w-2xl text-[15px] text-tinta-3">{bajoCosto ? "Cada venta con pérdida, visible. Consulta el informe y registra la revisión de gerencia." : "Identifica clientes que se alejan, revisa la evidencia y prepara una acción de retención."}</p></div></header>
    {!lista ? <AvisoError>No se pudieron cargar los expedientes. Comprueba la conexión con la API.</AvisoError> : <>
      <Indicadores items={[
        { nombre: bajoCosto ? "Informes por revisar" : "Clientes por atender", valor: formatoNumero(bajoCosto ? activas.length : new Set(activas.map((a) => a.entidad.entidad_id)).size), detalle: "En el corte actual" },
        { nombre: bajoCosto ? "Pérdida facturada por revisar" : "Exposición estimada", valor: formatoPesos(monto), detalle: `${activas.filter((a) => a.impacto.monto_cop == null).length ? "Hay casos sin cuantificar · " : ""}COP${bajoCosto ? " · pérdida realizada" : " · no equivale a pérdida"}` },
        { nombre: "Prioridad alta", valor: formatoNumero(activas.filter((a) => ["alta", "critica"].includes(a.severidad)).length), detalle: "Alertas altas o críticas" },
        { nombre: bajoCosto ? "Informes revisados" : "Propuestas listas", valor: formatoNumero(bajoCosto ? alertas.filter((a) => a.estado_episodio === "cerrado").length : activas.filter((a) => a.estado === "propuesta").length), detalle: bajoCosto ? "Con acuse de revisión" : "Para decidir con evidencia" },
      ]} />
      <div className="flex items-start gap-3 rounded-xl border border-linea bg-papel px-4 py-3 text-[13px] text-tinta-2"><Icono nombre={bajoCosto ? "escudo" : "chispa"} size={18} className="mt-0.5 text-acento" /><p>{bajoCosto ? "Abre un informe para revisar la pérdida, el contexto del vendedor y las medidas sugeridas. El acuse deja constancia en la bitácora." : "Cada expediente reúne el cambio de compra, la evidencia, las alternativas comerciales y el seguimiento del cliente."}</p></div>
      <ListadoArea alertas={alertas} bajoCosto={bajoCosto} />
    </>}
  </main>;
}
