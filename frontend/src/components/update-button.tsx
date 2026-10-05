"use client";

import { useState, useTransition } from "react";

import { updateCutoff } from "@/app/actions";

/** Reviews the database again at the last day with data: detects, verifies results and analyzes new alerts. */
export function UpdateButton() {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <button
        type="button"
        disabled={pending}
        title="Busca novedades en la base de datos y prepara los expedientes nuevos"
        onClick={() =>
          start(async () => {
            const result = await updateCutoff();
            setError(result.ok ? null : result.message);
          })
        }
        className="min-h-10 rounded-doc bg-accent px-3 text-[12px] whitespace-nowrap font-semibold text-paper transition-[background-color,transform] duration-150 ease-[var(--ease-exit)] hover:bg-accent/90 active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-desk disabled:text-ink-3"
      >
        {pending ? "Revisando…" : "Revisar datos"}
      </button>
      {error && (
        <p role="alert" className="text-[14px] text-rejection">
          {error}
        </p>
      )}
    </div>
  );
}
