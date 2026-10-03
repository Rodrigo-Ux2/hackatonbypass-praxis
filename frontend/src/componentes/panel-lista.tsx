"use client";

import { useSelectedLayoutSegment } from "next/navigation";
import type { ReactNode } from "react";

/** En celular la lista se oculta cuando hay un expediente abierto; en escritorio siempre está a la vista. */
export function PanelLista({ children }: { children: ReactNode }) {
  const expedienteAbierto = useSelectedLayoutSegment() !== null;
  return (
    <aside
      aria-label="Expedientes"
      className={`${expedienteAbierto ? "hidden lg:block" : "block"} lg:sticky lg:top-6 lg:max-h-[calc(100dvh-3rem)] lg:self-start lg:overflow-y-auto lg:rounded-doc lg:border lg:border-linea lg:bg-escritorio`}
    >
      {children}
    </aside>
  );
}

/** Los indicadores de la Bandeja se ocultan en celular mientras hay un expediente abierto. */
export function SoloConLista({ children }: { children: ReactNode }) {
  const expedienteAbierto = useSelectedLayoutSegment() !== null;
  return <div className={expedienteAbierto ? "hidden lg:block" : undefined}>{children}</div>;
}
