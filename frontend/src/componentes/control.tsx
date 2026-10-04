import type { ReactNode } from "react";

import { Nota } from "@/componentes/etiquetas";
import { Icono } from "@/componentes/icono";
import { MODULOS } from "@/lib/secciones";

/** Contenedor de tabla: desplaza en horizontal dentro de sí mismo, nunca la página. */
export const MARCO_TABLA = "overflow-x-auto rounded-doc border border-linea bg-papel";
export const CABECERA_TABLA = "border-b border-linea bg-escritorio/70 text-left text-tinta-2";
export const CAMPO = "mt-1 block min-h-11 rounded-doc border border-linea bg-papel px-3 py-2 text-tinta";
export const BOTON_PRIMARIO =
  "min-h-11 rounded-doc bg-marino px-5 font-semibold text-papel transition-[background-color,transform] duration-150 ease-[var(--ease-salida)] hover:bg-marino-2 active:scale-[0.98]";

export function CabeceraControl({ titulo, politicas, nota, area }: { titulo: string; politicas: string[]; nota?: string; area?: string }) {
  const modulo = MODULOS.find((m) => m.href === area);
  return (
    <header className="flex flex-wrap items-start gap-x-4 gap-y-3">
      {modulo && <span className={`grid size-12 shrink-0 place-items-center rounded-2xl color-${modulo.color}`}><Icono nombre={modulo.icono} size={25} /></span>}
      <div className="min-w-0 flex-1 basis-56"><p className="eyebrow">{modulo?.etiqueta ?? "Espacio de trabajo"}</p><h1 className="mt-1.5 font-display text-[30px] leading-tight font-semibold tracking-[-0.04em] sm:text-[34px]">{titulo}</h1>
      {nota && <p className="mt-2 max-w-3xl text-[14px] leading-relaxed text-tinta-3">{nota}</p>}</div>
      <p className="flex flex-wrap gap-2 sm:ml-auto">
        {politicas.map((p) => (
          <span key={p} className="rounded-doc border border-linea bg-papel px-2 py-0.5 text-[13px] text-tinta-2">{p}</span>
        ))}
      </p>
    </header>
  );
}

export type Indicador = { nombre: string; valor: string; detalle?: string; destacado?: boolean; nota?: string };

/** Franja de indicadores; el destacado (dinero en juego) va en ámbar y ocupa todo el ancho en celular. */
export function Indicadores({ items }: { items: Indicador[] }) {
  const columnas = items.length >= 4 ? "lg:grid-cols-4" : items.length === 3 ? "lg:grid-cols-3" : "lg:grid-cols-2";
  return (
    <dl className={`grid grid-cols-1 gap-4 sm:grid-cols-2 ${columnas}`}>
      {items.map((i) => (
        <div key={i.nombre} className={`superficie min-w-0 px-4 py-5 sm:px-5 ${i.destacado ? "border-ambar/30" : ""}`}>
          <dt className="flex items-center gap-1 text-[14px] text-tinta-2">{i.nombre}{i.nota && <Nota texto={i.nota} alinear="izquierda" />}</dt>
          <dd className="cifra mt-1 font-display text-[24px] leading-tight font-semibold tracking-[-0.02em] text-tinta sm:text-[30px]">
            {i.destacado ? <span className="text-ambar-tinta">{i.valor}</span> : i.valor}
          </dd>
          {i.detalle && <dd className="mt-1 text-[13px] text-tinta-3">{i.detalle}</dd>}
        </div>
      ))}
    </dl>
  );
}

const TONOS = {
  situacion: { caja: "border-linea bg-papel", titulo: "text-tinta", nombre: "Qué está pasando",
    icono: <><circle cx="10" cy="10" r="7" /><path d="M10 9v4.5M10 6.5v.1" strokeLinecap="round" /></> },
  sinActuar: { caja: "border-rechazo/25 bg-rechazo-suave", titulo: "text-rechazo", nombre: "Si no se actúa",
    icono: <path d="M3 5.5 8 11l3-3 6 6.5M13 14.5h4v-4" strokeLinecap="round" strokeLinejoin="round" /> },
  accion: { caja: "border-exito/25 bg-exito-suave", titulo: "text-exito", nombre: "Qué hacer",
    icono: <path d="m5 10.5 3.2 3L15 6.5" strokeLinecap="round" strokeLinejoin="round" /> },
};

function Panel({ tono, nota, children }: { tono: keyof typeof TONOS; nota?: string; children: ReactNode }) {
  const t = TONOS[tono];
  return (
    <section aria-label={t.nombre} className={`rounded-doc border p-5 ${t.caja}`}>
      <h2 className={`flex items-center gap-2 text-[15px] font-semibold ${t.titulo}`}>
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">{t.icono}</svg>
        {t.nombre}
        {nota && <Nota texto={nota} className="ml-auto" alinear="derecha" />}
      </h2>
      <div className="mt-3 space-y-2 text-[15px] text-tinta-2">{children}</div>
    </section>
  );
}

/** Lectura de la pantalla en tres partes: situación, consecuencia de no actuar y acciones que manda la política. */
export function Lectura({ situacion, sinActuar, accion, notaSinActuar }: {
  situacion: ReactNode; sinActuar: ReactNode; accion: ReactNode; notaSinActuar?: string;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Panel tono="situacion">{situacion}</Panel>
      <Panel tono="sinActuar" nota={notaSinActuar}>{sinActuar}</Panel>
      <Panel tono="accion">{accion}</Panel>
    </div>
  );
}

/** Cifra destacada dentro de un panel de lectura. */
export function Cifra({ children, tono = "tinta" }: { children: ReactNode; tono?: "tinta" | "rechazo" | "exito" }) {
  const color = { tinta: "text-tinta", rechazo: "text-rechazo", exito: "text-exito" }[tono];
  return <span className={`cifra block font-display text-[26px] leading-tight font-semibold tracking-[-0.02em] ${color}`}>{children}</span>;
}

export function AvisoError({ children }: { children: ReactNode }) {
  return <p role="alert" className="rounded-doc border border-rechazo/40 bg-rechazo-suave p-5 text-rechazo">{children}</p>;
}

/** Reglas de cálculo plegadas: disponibles, pero fuera del camino. */
export function Reglas({ items }: { items: ReactNode[] }) {
  return (
    <details className="group rounded-doc border border-linea bg-papel px-4 py-3 text-[14px] text-tinta-2">
      <summary className="cursor-pointer list-none font-semibold text-tinta">
        Reglas de cálculo
        <svg aria-hidden width="14" height="14" viewBox="0 0 20 20" className="ml-1 inline transition-transform duration-150 group-open:rotate-180">
          <path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
        </svg>
      </summary>
      <ul className="mt-2 list-disc space-y-1 pl-5">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
    </details>
  );
}

/** Un dato de panel: cifra a la izquierda, etiqueta corta a la derecha. */
export function Dato({ valor, children, tono = "tinta" }: { valor: ReactNode; children: ReactNode; tono?: "tinta" | "rechazo" | "exito" }) {
  const color = { tinta: "text-tinta", rechazo: "text-rechazo", exito: "text-exito" }[tono];
  return (
    <p className="flex items-baseline justify-between gap-3 border-t border-current/10 pt-2 first:border-0 first:pt-0">
      <span className="text-[14px]">{children}</span>
      <span className={`cifra shrink-0 font-semibold ${color}`}>{valor}</span>
    </p>
  );
}
