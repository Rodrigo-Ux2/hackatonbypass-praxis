"use client";

import { useSelectedLayoutSegment } from "next/navigation";
import type { ReactNode } from "react";

/** En celular la lista se oculta cuando hay un expediente abierto; en escritorio siempre está a la vista. */
export function PanelLista({ children }: { children: ReactNode }) {
  const expedienteAbierto = useSelectedLayoutSegment() !== null;
  return (
    <aside
      aria-label="Expedientes"
      className={`${expedienteAbierto ? "hidden lg:block" : "block"} border-linea lg:sticky lg:top-0 lg:max-h-dvh lg:overflow-y-auto lg:border-r`}
    >
      {children}
    </aside>
  );
}
