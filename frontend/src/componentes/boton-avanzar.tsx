"use client";

import { useState, useTransition } from "react";

import { avanzarDia, evaluarDia } from "@/app/acciones";

export function BotonAvanzar({ deshabilitado }: { deshabilitado: boolean }) {
  const [pendiente, iniciar] = useTransition();
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <button
        type="button"
        disabled={deshabilitado || pendiente}
        onClick={() =>
          iniciar(async () => {
            const resultado = await avanzarDia();
            setError(resultado.ok ? null : resultado.mensaje);
          })
        }
        className="min-h-10 rounded-doc bg-acento px-3 text-[12px] whitespace-nowrap font-semibold text-papel transition-[background-color,transform] duration-150 ease-[var(--ease-salida)] hover:bg-acento/90 active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-escritorio disabled:text-tinta-3"
      >
        {pendiente ? "Avanzando…" : deshabilitado ? "Último día del dataset" : "Avanzar un día"}
      </button>
      <button type="button" disabled={pendiente} className="min-h-10 rounded-doc px-2 text-[12px] whitespace-nowrap text-tinta-2 transition-colors duration-150 ease-[var(--ease-salida)] hover:bg-escritorio hover:text-tinta disabled:opacity-60"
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
