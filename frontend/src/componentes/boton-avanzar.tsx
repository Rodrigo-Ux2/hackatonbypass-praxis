"use client";

import { useState, useTransition } from "react";

import { avanzarDia, evaluarDia } from "@/app/acciones";

export function BotonAvanzar({ deshabilitado }: { deshabilitado: boolean }) {
  const [pendiente, iniciar] = useTransition();
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        disabled={deshabilitado || pendiente}
        onClick={() =>
          iniciar(async () => {
            const resultado = await avanzarDia();
            setError(resultado.ok ? null : resultado.mensaje);
          })
        }
        className="min-h-11 rounded-doc border border-tinta px-4 text-[15px] font-semibold text-tinta transition-colors duration-150 ease-[var(--ease-salida)] hover:bg-tinta hover:text-papel disabled:cursor-not-allowed disabled:border-linea disabled:text-tinta-3 disabled:hover:bg-transparent"
      >
        {pendiente ? "Avanzando…" : deshabilitado ? "Último día del dataset" : "Avanzar un día"}
      </button>
      <button type="button" disabled={pendiente} className="min-h-11 px-3 text-[15px] underline"
        onClick={() => iniciar(async () => {
          const resultado = await evaluarDia();
          setError(resultado.ok ? null : resultado.mensaje);
        })}>Revisar este día</button>
      {error && (
        <p role="alert" className="text-[14px] text-rechazo">
          {error}
        </p>
      )}
    </div>
  );
}
