"use client";

import { useState, useTransition } from "react";

import { actualizarCorte } from "@/app/acciones";

/** Vuelve a revisar la base al último día con datos: detecta, verifica resultados y analiza las alertas nuevas. */
export function BotonActualizar() {
  const [pendiente, iniciar] = useTransition();
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <button
        type="button"
        disabled={pendiente}
        title="Busca novedades en la base de datos y prepara los expedientes nuevos"
        onClick={() =>
          iniciar(async () => {
            const resultado = await actualizarCorte();
            setError(resultado.ok ? null : resultado.mensaje);
          })
        }
        className="min-h-10 rounded-doc bg-acento px-3 text-[12px] whitespace-nowrap font-semibold text-papel transition-[background-color,transform] duration-150 ease-[var(--ease-salida)] hover:bg-acento/90 active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-escritorio disabled:text-tinta-3"
      >
        {pendiente ? "Revisando…" : "Revisar datos"}
      </button>
      {error && (
        <p role="alert" className="text-[14px] text-rechazo">
          {error}
        </p>
      )}
    </div>
  );
}
