"use client";

import { useDeferredValue, useState } from "react";
import { Icono } from "@/componentes/icono";
import { TarjetaCaso } from "@/componentes/tarjeta-caso";
import type { Alerta } from "@/lib/api";
import { pendiente } from "@/lib/secciones";

export function ListadoArea({ alertas, bajoCosto = false }: { alertas: Alerta[]; bajoCosto?: boolean }) {
  const [busqueda, setBusqueda] = useState("");
  const filtro = useDeferredValue(busqueda.trim().toLocaleLowerCase("es"));
  const [estado, setEstado] = useState("activos");
  const [orden, setOrden] = useState("urgencia");
  const gravedad = ["critica", "alta", "media", "baja"];
  const grupos = { activos: alertas.filter(pendiente), historial: alertas.filter((a) => !pendiente(a)), todos: alertas };
  const visibles = grupos[estado as keyof typeof grupos].filter((a) => `${a.titulo} ${a.entidad.etiqueta} ${a.entidad.entidad_id} ${a.alert_id}`.toLocaleLowerCase("es").includes(filtro)).sort((a, b) => orden === "monto" ? (b.impacto.monto_cop ?? -1) - (a.impacto.monto_cop ?? -1) : orden === "recientes" ? b.fecha_simulada.localeCompare(a.fecha_simulada) : gravedad.indexOf(a.severidad) - gravedad.indexOf(b.severidad));
  return <section className="space-y-5" aria-label={bajoCosto ? "Informes de ventas bajo costo" : "Expedientes de fuga de clientes"}>
    <div className="superficie flex flex-wrap items-center gap-3 p-3">
      <div className="flex rounded-lg bg-escritorio p-1" aria-label="Filtrar por estado">{(["activos", "historial", "todos"] as const).map((s) => <button key={s} type="button" aria-pressed={estado === s} onClick={() => setEstado(s)} className={`min-h-9 rounded-md px-3 text-[12px] ${estado === s ? "bg-papel font-semibold shadow-sm" : "text-tinta-3 hover:text-tinta"}`}>{s === "activos" ? bajoCosto ? "Por revisar" : "Activos" : s === "historial" ? "Historial" : "Todos"}<span className="cifra ml-2 text-tinta-3">{grupos[s].length}</span></button>)}</div>
      <label className="relative min-w-44 flex-1 sm:ml-auto sm:max-w-72"><span className="sr-only">Buscar expediente</span><Icono nombre="buscar" size={16} className="absolute top-3 left-3 text-tinta-3" /><input type="search" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder={bajoCosto ? "Buscar vendedor o informe…" : "Buscar cliente o expediente…"} className="h-10 w-full rounded-lg border border-linea py-2 pr-3 pl-9 text-[13px]" /></label>
      <label><span className="sr-only">Ordenar expedientes</span><select value={orden} onChange={(e) => setOrden(e.target.value)} className="h-10 rounded-lg border border-linea bg-papel px-3 text-[13px]"><option value="urgencia">Más urgentes</option><option value="recientes">Más recientes</option><option value="monto">Mayor monto</option></select></label>
    </div>
    <p className="text-[13px] text-tinta-3" role="status">{visibles.length} {visibles.length === 1 ? "expediente" : "expedientes"}{filtro && ` para “${busqueda.trim()}”`}</p>
    {visibles.length ? <ul className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">{visibles.map((a) => <TarjetaCaso key={a.alert_id} alerta={a} />)}</ul> : <div className="superficie flex flex-col items-center px-6 py-14 text-center"><span className="grid size-14 place-items-center rounded-2xl bg-acento-suave text-acento"><Icono nombre={filtro ? "buscar" : "check"} size={26} /></span><h2 className="mt-4 font-display text-lg font-semibold">{filtro ? "No encontramos coincidencias" : "Sin expedientes en esta vista"}</h2><p className="mt-2 max-w-sm text-[14px] text-tinta-3">{filtro ? "Prueba con otro nombre o identificador." : "Cambia el filtro para consultar el historial. Los nuevos casos aparecerán al detectarse en la simulación."}</p>{(filtro || estado !== "todos") && <button type="button" onClick={() => { setBusqueda(""); setEstado("todos"); }} className="mt-5 rounded-lg border border-linea px-4 py-2 text-[13px] font-semibold hover:bg-escritorio">Mostrar todos</button>}</div>}
  </section>;
}
