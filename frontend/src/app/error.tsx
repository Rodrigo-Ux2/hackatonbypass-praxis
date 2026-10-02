"use client";

import { useEffect } from "react";

export default function ErrorDePagina({ error, retry }: { error: Error & { digest?: string }; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="mx-auto max-w-[68ch] px-4 py-16">
      <h1 className="text-[24px] font-semibold">No pudimos cargar esta vista</h1>
      <p className="mt-2 text-[16px] text-tinta-2">
        La API de Centinela no respondió. Verifique que esté corriendo (por defecto en el puerto 8000) e intente de nuevo.
      </p>
      <button
        type="button"
        onClick={() => retry()}
        className="mt-6 min-h-11 rounded-doc border border-tinta px-5 text-[16px] font-semibold hover:bg-tinta hover:text-papel"
      >
        Reintentar
      </button>
    </main>
  );
}
