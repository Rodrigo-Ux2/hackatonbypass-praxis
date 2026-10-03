"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";

const trazo = { fill: "none", stroke: "currentColor", strokeWidth: 1.5, strokeLinecap: "round", strokeLinejoin: "round" } as const;

const SECCIONES: { href: string; nombre: string; icono: ReactNode }[] = [
  { href: "/bandeja", nombre: "Bandeja", icono: <><path d="M3 11.5 5.2 4.6A1 1 0 0 1 6.2 4h7.6a1 1 0 0 1 1 .6L17 11.5V15a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z" {...trazo} /><path d="M3 11.5h4l1 2h4l1-2h4" {...trazo} /></> },
  { href: "/bitacora", nombre: "Bitácora", icono: <><circle cx="10" cy="10" r="7" {...trazo} /><path d="M10 6v4l2.5 2" {...trazo} /></> },
  { href: "/chat", nombre: "Chat", icono: <path d="M4 4.5h12a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H8l-4 3v-11a1 1 0 0 1 1-1z" {...trazo} /> },
  { href: "/cartera", nombre: "Cartera", icono: <><circle cx="7.5" cy="7" r="2.5" {...trazo} /><path d="M3 16c.6-2.6 2.3-4 4.5-4s3.9 1.4 4.5 4" {...trazo} /><path d="M13 4.6a2.5 2.5 0 0 1 0 4.8M14.5 12.3c1.3.5 2.2 1.8 2.5 3.7" {...trazo} /></> },
  { href: "/inventario", nombre: "Inventario", icono: <><path d="m10 3 6 3v8l-6 3-6-3V6z" {...trazo} /><path d="m4 6 6 3 6-3M10 9v8" {...trazo} /></> },
  { href: "/margen", nombre: "Margen", icono: <path d="M3 5.5 8 11l3-3 6 6.5M13 14.5h4v-4" {...trazo} /> },
  { href: "/descuentos", nombre: "Descuentos", icono: <><path d="M10.6 3.4H16a.6.6 0 0 1 .6.6v5.4L9.4 16.6a1 1 0 0 1-1.4 0l-4.6-4.6a1 1 0 0 1 0-1.4z" {...trazo} /><circle cx="13" cy="7" r="1" {...trazo} /></> },
  { href: "/config", nombre: "Configuración", icono: <><path d="M4 6h7M15 6h1M4 14h1M9 14h7" {...trazo} /><circle cx="13" cy="6" r="2" {...trazo} /><circle cx="7" cy="14" r="2" {...trazo} /></> },
];

const activa = (pathname: string, href: string) => pathname === href || pathname.startsWith(`${href}/`);

/** Barra lateral en escritorio; en celular, barra superior con menú desplegable. */
export function Navegacion() {
  const pathname = usePathname();
  const [abierta, setAbierta] = useState(false);

  return (
    <aside className="bg-marino text-papel lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
      <div className="flex items-center justify-between gap-4 px-4 py-3 lg:px-5 lg:pt-6 lg:pb-8">
        <Link href="/bandeja" className="flex items-center gap-3 no-underline">
          <span aria-hidden className="grid size-8 place-items-center rounded-doc bg-ambar font-display text-[16px] font-bold text-marino">C</span>
          <span className="font-display text-[18px] font-bold tracking-[0.02em]">CENTINELA</span>
        </Link>
        <button
          type="button"
          aria-expanded={abierta}
          aria-controls="menu-secciones"
          onClick={() => setAbierta((a) => !a)}
          className="grid size-11 place-items-center rounded-doc text-papel hover:bg-marino-2 lg:hidden"
        >
          <span className="sr-only">{abierta ? "Cerrar menú" : "Abrir menú"}</span>
          <svg aria-hidden width="20" height="20" viewBox="0 0 20 20">
            {abierta ? <path d="m5 5 10 10M15 5 5 15" {...trazo} /> : <path d="M3 6h14M3 10h14M3 14h14" {...trazo} />}
          </svg>
        </button>
      </div>
      <nav id="menu-secciones" aria-label="Secciones" className={`${abierta ? "block" : "hidden"} px-3 pb-4 lg:block lg:flex-1 lg:pb-0`}>
        <ul className="space-y-1">
          {SECCIONES.map((s) => {
            const actual = activa(pathname, s.href);
            return (
              <li key={s.href}>
                <Link
                  href={s.href}
                  aria-current={actual ? "page" : undefined}
                  onClick={() => setAbierta(false)}
                  className={`flex min-h-11 items-center gap-3 rounded-doc px-3 text-[15px] no-underline transition-colors duration-150 ease-[var(--ease-salida)] ${
                    actual ? "bg-papel font-semibold text-marino" : "text-marino-tinta hover:bg-marino-2 hover:text-papel"
                  }`}
                >
                  <svg aria-hidden width="20" height="20" viewBox="0 0 20 20" className="shrink-0">{s.icono}</svg>
                  {s.nombre}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <p className={`${abierta ? "flex" : "hidden"} mx-3 mb-4 items-center gap-2 rounded-doc border border-marino-2 px-3 py-2.5 text-[13px] text-marino-tinta lg:mb-5 lg:flex`}>
        <svg aria-hidden width="16" height="16" viewBox="0 0 20 20" className="shrink-0 text-ambar">
          <path d="M10 3 4 5.5v4.2c0 3.4 2.5 6 6 7.3 3.5-1.3 6-3.9 6-7.3V5.5z" {...trazo} />
        </svg>
        Datos sintéticos · Distribuidora Andina
      </p>
    </aside>
  );
}

/** Nombre de la sección actual para la barra superior. */
export function TituloSeccion() {
  const pathname = usePathname();
  const seccion = SECCIONES.find((s) => activa(pathname, s.href));
  return <p className="font-display text-[20px] font-semibold tracking-[-0.01em] text-tinta">{seccion?.nombre ?? "Centinela"}</p>;
}
