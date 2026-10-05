"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useRef, useState } from "react";
import { Icon } from "@/components/icon";
import { SECTIONS, moduleOf } from "@/lib/sections";

type Reference = { alert_id: string; type: string };

function currentSection(pathname: string, alerts: Reference[]) {
  const id = pathname.startsWith("/bandeja/") ? decodeURIComponent(pathname.split("/")[2]) : null;
  const alert = alerts.find((a) => a.alert_id === id);
  return alert ? moduleOf(alert.type)?.href : pathname;
}

export function Navigation({ alerts = [], counts = {} }: { alerts?: Reference[]; counts?: Record<string, number> }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const current = currentSection(pathname, alerts);
  return <aside className="sidebar text-white lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col" onKeyDown={(event) => {
    if (event.key === "Escape" && open) { event.preventDefault(); setOpen(false); menuButton.current?.focus(); }
  }}>
    <div className="flex items-center justify-between px-5 py-4 lg:px-6 lg:pt-8 lg:pb-9">
      <Link href="/dashboard" className="flex items-center gap-3 no-underline" aria-label="Centinela, ir al dashboard">
        <span className="grid size-10 place-items-center rounded-xl bg-secondary text-dark shadow-lg shadow-black/10"><Icon name="shield" size={24} /></span>
        <span><span className="block font-display text-[21px] font-semibold tracking-[-0.04em]">centinela<span className="text-secondary">.</span></span><span className="block text-[10px] font-semibold tracking-[0.16em] text-navy-ink uppercase">Inteligencia de negocio</span></span>
      </Link>
      <button ref={menuButton} type="button" aria-expanded={open} aria-controls="menu-secciones" aria-label={open ? "Cerrar menú" : "Abrir menú"} onClick={() => setOpen(!open)} className="grid size-11 place-items-center rounded-xl hover:bg-white/10 lg:hidden"><Icon name={open ? "close" : "menu"} /></button>
    </div>
    <nav id="menu-secciones" aria-label="Secciones principales" className={`${open ? "block" : "hidden"} min-h-0 flex-1 overflow-y-auto px-3 pb-5 lg:block`}>
      <p className="px-4 pb-3 text-[10px] font-semibold tracking-[0.15em] text-navy-ink uppercase">Espacio de trabajo</p>
      <ul className="space-y-1">
        {SECTIONS.map((s, i) => <li key={s.href}>
          {i === 1 && <p className="px-4 pt-7 pb-3 text-[10px] font-semibold tracking-[0.15em] text-navy-ink uppercase">Monitoreo del negocio</p>}
          {i === 7 && <div className="mx-4 my-5 border-t border-white/10" />}
          <Link href={s.href} aria-current={current === s.href ? "page" : undefined} onClick={() => setOpen(false)} className={`section-link ${current === s.href ? "selected" : ""}`}>
            <Icon name={s.icon} size={19} /><span className="flex-1">{s.name}</span>
            {!!counts[s.href] && <span className="figure rounded-md bg-white/10 px-1.5 py-0.5 text-[11px] font-semibold">{counts[s.href]}</span>}
            {current === s.href && !counts[s.href] && <span className="size-1.5 rounded-full bg-secondary" />}
          </Link>
        </li>)}
      </ul>
    </nav>
    <div className={`${open ? "block" : "hidden"} px-5 pb-5 lg:block`}>
      <div className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
        <p className="flex items-center gap-2 text-[12px] font-medium text-paper"><span className="size-1.5 rounded-full bg-secondary" />Distribuidora Andina</p>
        <p className="mt-1.5 text-[11px] leading-relaxed text-navy-ink">Base comercial y financiera<br />Cifras en pesos (COP)</p>
      </div>
    </div>
  </aside>;
}

export function SectionTitle({ alerts = [] }: { alerts?: Reference[] }) {
  const pathname = usePathname();
  const current = currentSection(pathname, alerts);
  const section = SECTIONS.find((s) => s.href === current);
  const name = section?.name ?? ({ "/bitacora": "Bitácora", "/config": "Configuración", "/bandeja": "Expedientes" }[pathname] ?? "Expediente");
  return <div className="flex items-center gap-2 text-[13px]"><span className="hidden text-ink-3 sm:inline">Mi espacio</span><span aria-hidden className="hidden text-line sm:inline">/</span><span className="font-semibold text-ink">{name}</span>{pathname.startsWith("/bandeja/") && <span className="text-ink-3">/ Detalle</span>}</div>;
}
