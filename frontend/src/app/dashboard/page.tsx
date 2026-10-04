import Link from "next/link";
import { Suspense } from "react";
import { Icono } from "@/componentes/icono";
import { AvisoError } from "@/componentes/control";
import { Atencion, CarteraPorAntiguedad, CifrasOperacion, ClientesEnFuga, DineroEnJuego, DineroPorArea, MargenPorLinea,
  TarjetaCargando } from "@/componentes/tablero";
import { api, type EstadoSimulacion, type ListaAlertas } from "@/lib/api";
import { formatoFechaLarga, formatoNumero } from "@/lib/formato";
import { MODULOS, pendiente } from "@/lib/secciones";

export default async function Dashboard() {
  let lista: ListaAlertas | null = null;
  try { lista = await api<ListaAlertas>("/alertas"); } catch { /* Se conserva la navegación sin representar un error como cero. */ }
  const corte = await api<EstadoSimulacion>("/simulacion").then((s) => s.fecha_simulada, () => null);
  const alertas = lista?.alertas ?? [];
  const activas = alertas.filter(pendiente);
  const urgentes = activas.filter((a) => ["critica", "alta"].includes(a.severidad));
  const propuestas = activas.filter((a) => a.estado === "propuesta");
  const seguimiento = alertas.filter((a) => a.estado === "ejecutada" && a.estado_episodio !== "cerrado");
  const valor = (n: number) => lista ? formatoNumero(n) : "—";
  const indicadores = [
    { nombre: "Alertas pendientes", valor: valor(activas.length), detalle: "En las seis áreas del negocio", icono: "campana", color: "azul" },
    { nombre: "Prioridad alta", valor: valor(urgentes.length), detalle: "Severidad alta o crítica", icono: "alerta", color: "rosa" },
    { nombre: "Propuestas listas", valor: valor(propuestas.length), detalle: "Esperando una decisión", icono: "check", color: "verde" },
    { nombre: "En seguimiento", valor: valor(seguimiento.length), detalle: "Planes aprobados en ejecución", icono: "reloj", color: "cian" },
  ];
  return <main className="mx-auto max-w-[1600px] space-y-7 px-4 py-7 lg:px-8 xl:px-10">
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><p className="eyebrow">Vista general</p><h1 className="mt-1.5 font-display text-3xl font-semibold tracking-[-0.04em] sm:text-[34px]">El pulso de tu negocio</h1><p className="mt-2 text-[15px] text-tinta-3">{corte ? `Datos al ${formatoFechaLarga(corte)}. ` : ""}Dónde está el dinero en juego y qué espera tu decisión.</p></div>
      <Link href="/bitacora" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-linea bg-papel px-4 text-[13px] font-semibold text-tinta-2 hover:border-tinta-3"><Icono nombre="reloj" size={16} />Ver actividad<Icono nombre="flecha" size={15} /></Link>
    </header>
    {!lista && <AvisoError>No se pudieron cargar las alertas. Comprueba la conexión con la API.</AvisoError>}
    {lista && <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <DineroEnJuego alertas={alertas} />
      <Atencion alertas={alertas} />
    </div>}
    <section aria-labelledby="problemas" className="space-y-4">
      <h2 id="problemas" className="font-display text-[19px] font-semibold tracking-tight">Los problemas encontrados</h2>
      <div className="grid gap-4 xl:grid-cols-2">
        {lista && <DineroPorArea alertas={alertas} />}
        <Suspense fallback={<TarjetaCargando titulo="Cartera vencida por antigüedad" />}><CarteraPorAntiguedad /></Suspense>
        <Suspense fallback={<TarjetaCargando titulo="Margen por línea frente al mínimo" />}><MargenPorLinea /></Suspense>
        {lista && <ClientesEnFuga alertas={alertas} />}
      </div>
      {lista && <Suspense fallback={<div className="grid gap-4 md:grid-cols-3">{["Descuentos", "Quiebre de stock", "Ventas bajo costo"].map((t) => <TarjetaCargando key={t} titulo={t} />)}</div>}>
        <CifrasOperacion alertas={alertas} />
      </Suspense>}
    </section>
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
  </main>;
}
