"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** Evidencia plegable que se abre sola cuando una marca de anexo apunta adentro. */
export function Evidencia({ numero, resumen, children }: { numero: number; resumen: ReactNode; children: ReactNode }) {
  const detalles = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const abrir = () => {
      if (!location.hash.startsWith("#anexo-") || !detalles.current) return;
      detalles.current.open = true;
      document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "start" });
    };
    abrir();
    window.addEventListener("hashchange", abrir);
    return () => window.removeEventListener("hashchange", abrir);
  }, []);

  return (
    <details id="evidencia" ref={detalles} className="group scroll-mt-6 border-t border-linea-suave">
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 px-5 py-4 hover:bg-escritorio/60 sm:px-8">
        <span aria-hidden className="cifra grid size-7 place-items-center rounded-doc bg-marino-suave text-[14px] text-marino">{numero}</span>
        <span className="text-[18px] font-semibold text-tinta">Evidencia y trazabilidad</span>
        <span className="hidden text-[14px] text-tinta-3 sm:inline">{resumen}</span>
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" className="ml-auto text-tinta-2 transition-transform duration-200 ease-[var(--ease-salida)] group-open:rotate-180">
          <path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
        </svg>
      </summary>
      <div className="px-5 pb-8 sm:px-8">{children}</div>
    </details>
  );
}
