"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, useState } from "react";
import { Icono } from "@/componentes/icono";
import { SECCIONES, moduloDe } from "@/lib/secciones";

type Referencia = { alert_id: string; tipo: string };

function seccionActual(pathname: string, alertas: Referencia[]) {
  const id = pathname.startsWith("/bandeja/") ? decodeURIComponent(pathname.split("/")[2]) : null;
  const alerta = alertas.find((a) => a.alert_id === id);
  return alerta ? moduloDe(alerta.tipo)?.href : pathname;
}

export function Navegacion({ alertas = [], conteos = {} }: { alertas?: Referencia[]; conteos?: Record<string, number> }) {
  const pathname = usePathname();
  const [abierta, setAbierta] = useState(false);
  const menuBoton = useRef<HTMLButtonElement>(null);
  const actual = seccionActual(pathname, alertas);
  return <aside className="barra-lateral text-white lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col" onKeyDown={(event) => {
    if (event.key === "Escape" && abierta) { event.preventDefault(); setAbierta(false); menuBoton.current?.focus(); }
  }}>
    <div className="flex items-center justify-between px-5 py-4 lg:px-6 lg:pt-8 lg:pb-9">
      <Link href="/dashboard" className="flex items-center gap-3 no-underline" aria-label="Centinela, ir al dashboard">
        <span className="grid size-10 place-items-center rounded-xl bg-secondary text-dark shadow-lg shadow-black/10"><Icono nombre="escudo" size={24} /></span>
        <span><span className="block font-display text-[21px] font-semibold tracking-[-0.04em]">centinela<span className="text-secondary">.</span></span><span className="block text-[10px] font-semibold tracking-[0.16em] text-marino-tinta uppercase">Inteligencia de negocio</span></span>
      </Link>
      <button ref={menuBoton} type="button" aria-expanded={abierta} aria-controls="menu-secciones" aria-label={abierta ? "Cerrar menú" : "Abrir menú"} onClick={() => setAbierta(!abierta)} className="grid size-11 place-items-center rounded-xl hover:bg-white/10 lg:hidden"><Icono nombre={abierta ? "cerrar" : "menu"} /></button>
    </div>
    <nav id="menu-secciones" aria-label="Secciones principales" className={`${abierta ? "block" : "hidden"} min-h-0 flex-1 overflow-y-auto px-3 pb-5 lg:block`}>
      <p className="px-4 pb-3 text-[10px] font-semibold tracking-[0.15em] text-marino-tinta uppercase">Espacio de trabajo</p>
      <ul className="space-y-1">
        {SECCIONES.map((s, i) => <li key={s.href}>
          {i === 1 && <p className="px-4 pt-7 pb-3 text-[10px] font-semibold tracking-[0.15em] text-marino-tinta uppercase">Monitoreo del negocio</p>}
          {i === 7 && <div className="mx-4 my-5 border-t border-white/10" />}
          <Link href={s.href} aria-current={actual === s.href ? "page" : undefined} onClick={() => setAbierta(false)} className={`enlace-seccion ${actual === s.href ? "seleccionada" : ""}`}>
            <Icono nombre={s.icono} size={19} /><span className="flex-1">{s.nombre}</span>
            {!!conteos[s.href] && <span className="cifra rounded-md bg-white/10 px-1.5 py-0.5 text-[11px] font-semibold">{conteos[s.href]}</span>}
            {actual === s.href && !conteos[s.href] && <span className="size-1.5 rounded-full bg-secondary" />}
          </Link>
        </li>)}
      </ul>
    </nav>
    <div className={`${abierta ? "block" : "hidden"} px-5 pb-5 lg:block`}>
      <div className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
        <p className="flex items-center gap-2 text-[12px] font-medium text-papel"><span className="size-1.5 rounded-full bg-secondary" />Distribuidora Andina</p>
        <p className="mt-1.5 text-[11px] leading-relaxed text-marino-tinta">Base comercial y financiera<br />Cifras en pesos (COP)</p>
      </div>
    </div>
  </aside>;
}

export function TituloSeccion({ alertas = [] }: { alertas?: Referencia[] }) {
  const pathname = usePathname();
  const actual = seccionActual(pathname, alertas);
  const seccion = SECCIONES.find((s) => s.href === actual);
  const nombre = seccion?.nombre ?? ({ "/bitacora": "Bitácora", "/config": "Configuración", "/bandeja": "Expedientes" }[pathname] ?? "Expediente");
  return <div className="flex items-center gap-2 text-[13px]"><span className="hidden text-tinta-3 sm:inline">Mi espacio</span><span aria-hidden className="hidden text-linea sm:inline">/</span><span className="font-semibold text-tinta">{nombre}</span>{pathname.startsWith("/bandeja/") && <span className="text-tinta-3">/ Detalle</span>}</div>;
}
