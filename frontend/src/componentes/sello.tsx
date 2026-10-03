"use client";

import { useEffect, useRef } from "react";

import { formatoFechaHora } from "@/lib/formato";

const RECIENTE_MS = 5000;

/** Constancia de la decisión. Solo entra con animación si la decisión acaba de tomarse. */
export function Sello({ aprobado, actor, en }: { aprobado: boolean; actor: string; en: string }) {
  const constancia = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (Date.now() - new Date(en).getTime() < RECIENTE_MS) constancia.current?.classList.add("aparecer");
  }, [en]);

  const tono = aprobado ? "border-exito/30 bg-exito-suave text-exito" : "border-rechazo/30 bg-rechazo-suave text-rechazo";
  return (
    <div ref={constancia} role="status" className={`flex items-center gap-3 rounded-doc border px-4 py-3 ${tono}`}>
      <svg aria-hidden width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">
        {aprobado
          ? <path d="m5 10.5 3.2 3L15 6.5" strokeLinecap="round" strokeLinejoin="round" />
          : <path d="m6 6 8 8M14 6l-8 8" strokeLinecap="round" />}
      </svg>
      <p className="text-[15px]">
        <span className="font-semibold">{aprobado ? "Aprobado" : "Rechazado"}</span>
        <span className="text-tinta-2"> por {actor} · {formatoFechaHora(en)}</span>
      </p>
    </div>
  );
}
