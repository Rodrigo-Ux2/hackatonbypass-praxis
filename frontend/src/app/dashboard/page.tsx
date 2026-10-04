import Link from "next/link";
import { Icono } from "@/componentes/icono";
import { Severidad } from "@/componentes/etiquetas";
import { AvisoError } from "@/componentes/control";
import { api, type ListaAlertas } from "@/lib/api";
import { formatoNumero, formatoPesos } from "@/lib/formato";
import { MODULOS, moduloDe, pendiente } from "@/lib/secciones";

export default async function Dashboard() {
  let lista: ListaAlertas | null = null;
  try { lista = await api<ListaAlertas>("/alertas"); } catch { /* Se conserva la navegación sin representar un error como cero. */ }
  const alertas = lista?.alertas ?? [];
  const activas = alertas.filter(pendiente);
  const urgentes = activas.filter((a) => ["critica", "alta"].includes(a.severidad));
  const propuestas = activas.filter((a) => a.estado === "propuesta");
  const seguimiento = alertas.filter((a) => a.estado === "ejecutada" && a.estado_episodio !== "cerrado");
  const prioridades = [...activas].sort((a, b) => ["critica", "alta", "media", "baja"].indexOf(a.severidad) - ["critica", "alta", "media", "baja"].indexOf(b.severidad) || b.fecha_simulada.localeCompare(a.fecha_simulada)).slice(0, 5);
  const valor = (n: number) => lista ? formatoNumero(n) : "—";
  const indicadores = [
    { nombre: "Alertas pendientes", valor: valor(activas.length), detalle: "En las seis áreas del negocio", icono: "campana", color: "azul" },
    { nombre: "Prioridad alta", valor: valor(urgentes.length), detalle: "Severidad alta o crítica", icono: "alerta", color: "rosa" },
    { nombre: "Propuestas listas", valor: valor(propuestas.length), detalle: "Esperando una decisión", icono: "check", color: "verde" },
    { nombre: "En seguimiento", valor: valor(seguimiento.length), detalle: "Acciones ejecutadas en sandbox", icono: "reloj", color: "violeta" },
  ];
  return <main className="mx-auto max-w-[1600px] space-y-7 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Vista general</p><h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.04em] sm:text-[34px]">El pulso de tu negocio</h1><p className="mt-2 text-[15px] text-tinta-3">Seis áreas bajo observación. Tus próximas decisiones, en un solo lugar.</p></div>
      <Link href="/bitacora" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-linea bg-papel px-4 text-[13px] font-semibold text-tinta-2 hover:border-tinta-3"><Icono nombre="reloj" size={16} />Ver actividad<Icono nombre="flecha" size={15} /></Link>
    </header>
    {!lista && <AvisoError>No se pudieron cargar las alertas. Comprueba la conexión con la API.</AvisoError>}
    <dl className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {indicadores.map((i) => <div key={i.nombre} className="superficie p-5"><div className="flex items-center justify-between"><dt className="text-[13px] font-medium text-tinta-2">{i.nombre}</dt><span className={`grid size-9 place-items-center rounded-xl color-${i.color}`}><Icono nombre={i.icono} size={18} /></span></div><dd className="cifra mt-3 font-display text-[36px] leading-none font-semibold tracking-[-0.05em]">{i.valor}</dd><dd className="mt-3 text-[12px] text-tinta-3">{i.detalle}</dd></div>)}
    </dl>
    <section aria-labelledby="areas">
      <div className="mb-4 flex items-center justify-between"><h2 id="areas" className="font-display text-[19px] font-semibold tracking-tight">Monitoreo por área</h2><span className="text-[12px] text-tinta-3">6 módulos</span></div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {MODULOS.map((m) => {
          const n = activas.filter((a) => (m.tipos as readonly string[]).includes(a.tipo)).length;
          return <Link key={m.href} href={m.href} className="superficie group p-5 no-underline transition-[border-color,transform,box-shadow] duration-200 hover:-translate-y-0.5 hover:border-acento/40 hover:shadow-md hover:shadow-acento/5">
            <div className="flex items-center justify-between"><span className={`grid size-11 place-items-center rounded-xl color-${m.color}`}><Icono nombre={m.icono} size={22} /></span><span className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${n ? "bg-escritorio text-tinta-2" : "bg-acento-suave text-acento"}`}>{lista ? n ? `${n} pendiente${n === 1 ? "" : "s"}` : "Sin pendientes" : "Sin conexión"}</span></div>
            <h3 className="mt-4 font-display text-[17px] font-semibold tracking-tight">{m.nombre}</h3><p className="mt-1.5 min-h-10 text-[13px] leading-relaxed text-tinta-3">{m.descripcion}</p>
            <div className="mt-5 flex items-center justify-between border-t border-linea-suave pt-3 text-[12px]"><span className="text-tinta-3">{m.etiqueta}</span><span className="flex items-center gap-1.5 font-semibold text-acento">Abrir módulo<Icono nombre="flecha" size={14} className="transition-transform group-hover:translate-x-1" /></span></div>
          </Link>;
        })}
      </div>
    </section>
    <section className="superficie overflow-hidden" aria-labelledby="prioridades">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-linea-suave px-5 py-5"><div><h2 id="prioridades" className="font-display text-[19px] font-semibold tracking-tight">Necesitan tu atención</h2><p className="mt-1 text-[12px] text-tinta-3">Los casos más urgentes del corte actual</p></div><Link href="/bandeja" className="text-[12px] font-semibold text-acento hover:underline">Ver todos los expedientes →</Link></div>
      {prioridades.length ? <ul className="divide-y divide-linea-suave">{prioridades.map((a) => <li key={a.alert_id}><Link href={`/bandeja/${a.alert_id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-escritorio/60"><span className={`hidden size-9 shrink-0 items-center justify-center rounded-xl sm:flex color-${moduloDe(a.tipo)?.color ?? "azul"}`}><Icono nombre={moduloDe(a.tipo)?.icono ?? "alerta"} size={18} /></span><span className="min-w-0 flex-1"><span className="block truncate text-[14px] font-semibold">{a.titulo}</span><span className="mt-1 block text-[12px] text-tinta-3">{moduloDe(a.tipo)?.nombre ?? "Otros avisos"} · {a.entidad.etiqueta}</span></span><span className="hidden text-right sm:block"><span className="cifra block text-[14px] font-semibold">{formatoPesos(a.impacto.monto_cop)}</span><span className="text-[11px] text-tinta-3">{a.impacto.tipo_impacto === "perdida_realizada" ? "Pérdida facturada" : "Impacto estimado"}</span></span><Severidad nivel={a.severidad} /><Icono nombre="flecha" size={16} className="hidden text-tinta-3 md:block" /></Link></li>)}</ul> : <div className="px-5 py-10 text-center"><span className="mx-auto grid size-11 place-items-center rounded-full bg-acento-suave text-acento"><Icono nombre="check" /></span><p className="mt-3 text-[14px] font-semibold">{lista ? "Todo al día en este corte" : "Esperando los datos del negocio"}</p><p className="mt-1 text-[13px] text-tinta-3">{lista ? "Las próximas alertas aparecerán aquí al avanzar la simulación." : "Las prioridades aparecerán cuando se restablezca la conexión."}</p></div>}
    </section>
  </main>;
}
