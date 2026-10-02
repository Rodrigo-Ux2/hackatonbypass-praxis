"use client";

import { useEffect, useRef } from "react";

import { formatoFechaHora } from "@/lib/formato";

const RECIENTE_MS = 5000;

/** Sello de la decisión. Solo se "imprime" con animación si la decisión acaba de tomarse. */
export function Sello({ aprobado, actor, en }: { aprobado: boolean; actor: string; en: string }) {
  const sello = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (Date.now() - new Date(en).getTime() < RECIENTE_MS) sello.current?.classList.add("sello-press");
  }, [en]);

  const color = aprobado ? "border-sello text-sello" : "border-rechazo text-rechazo";
  return (
    <div
      ref={sello}
      role="status"
      className={`sello inline-block max-w-[92%] rounded-doc border-[3px] px-5 py-2 ${color}`}
    >
      <p className="font-mono text-[22px] font-bold tracking-[0.12em] uppercase">{aprobado ? "Aprobado" : "Rechazado"}</p>
      <p className="font-mono text-[13px]">
        {actor} · {formatoFechaHora(en)}
      </p>
    </div>
  );
}
