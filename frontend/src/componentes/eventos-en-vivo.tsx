"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

const EVENTOS_QUE_REFRESCAN = ["alerta_creada", "alerta_estado", "alerta_fusionada", "resultado_verificado"];

/** Escucha /eventos (SSE) y refresca la vista cuando cambia una alerta. */
export function EventosEnVivo({ apiUrl }: { apiUrl: string }) {
  const router = useRouter();
  const [conectado, setConectado] = useState(false);

  useEffect(() => {
    const fuente = new EventSource(`${apiUrl}/eventos`);
    const refrescar = () => router.refresh();
    fuente.onopen = () => setConectado(true);
    fuente.onerror = () => setConectado(false);
    EVENTOS_QUE_REFRESCAN.forEach((evento) => fuente.addEventListener(evento, refrescar));
    return () => fuente.close();
  }, [apiUrl, router]);

  return (
    <p className="flex items-center gap-2 text-[14px] text-tinta-3" role="status">
      <span
        aria-hidden
        className={`inline-block size-2 rounded-full ${conectado ? "bg-sello" : "border border-tinta-3"}`}
      />
      {conectado ? "En vivo" : "Sin señal en vivo"}
    </p>
  );
}
