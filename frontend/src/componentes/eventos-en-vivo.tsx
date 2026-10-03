"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

const EVENTOS_QUE_REFRESCAN = [
  "alerta_creada", "alerta_estado", "alerta_fusionada", "resultado_verificado", "informe_actualizado", "notificacion_revisada",
];

type Notificacion = { alert_id: string; titulo: string; bandeja: string; gravedad: string };

/** Escucha /eventos (SSE), refresca la vista cuando cambia una alerta y avisa al gerente de una venta bajo costo. */
export function EventosEnVivo({ apiUrl }: { apiUrl: string }) {
  const router = useRouter();
  const [conectado, setConectado] = useState(false);
  const [avisos, setAvisos] = useState<Notificacion[]>([]);

  useEffect(() => {
    const fuente = new EventSource(`${apiUrl}/eventos`);
    const refrescar = () => router.refresh();
    fuente.onopen = () => { setConectado(true); router.refresh(); };
    fuente.onerror = () => setConectado(false);
    EVENTOS_QUE_REFRESCAN.forEach((evento) => fuente.addEventListener(evento, refrescar));
    fuente.addEventListener("notificacion", (evento) => {
      try {
        const datos = JSON.parse((evento as MessageEvent<string>).data) as Notificacion;
        if (typeof datos.alert_id !== "string" || typeof datos.titulo !== "string") return;
        setAvisos((actuales) => [datos, ...actuales.filter((a) => a.alert_id !== datos.alert_id)].slice(0, 3));
      } catch {
        return;
      }
      router.refresh();
    });
    return () => fuente.close();
  }, [apiUrl, router]);

  return (
    <>
      <p className="flex items-center gap-2 text-[14px] text-tinta-2" role="status">
        <span
          aria-hidden
          className={`inline-block size-2 rounded-full ${conectado ? "bg-exito" : "border border-tinta-3"}`}
        />
        {conectado ? "Agentes en vivo" : "Sin señal en vivo"}
      </p>
      {avisos.length > 0 && (
        <div aria-live="assertive" className="fixed right-4 bottom-4 z-30 flex w-[min(380px,calc(100vw-2rem))] flex-col gap-2">
          {avisos.map((a) => (
            <div key={a.alert_id} role="alert"
              className="aparecer rounded-doc border border-rechazo/40 bg-papel p-4 text-[14px] shadow-[0_8px_24px_-8px_rgba(15,35,65,0.25)]">
              <p className="font-semibold text-rechazo">Venta bajo costo · gravedad {a.gravedad}</p>
              <p className="mt-1 text-tinta">{a.titulo}</p>
              <div className="mt-2 flex gap-4">
                <Link className="font-semibold underline" href={`/bandeja/${encodeURIComponent(a.alert_id)}`}
                  onClick={() => setAvisos((actuales) => actuales.filter((x) => x.alert_id !== a.alert_id))}>
                  Ver el informe
                </Link>
                <button type="button" className="text-tinta-2 underline"
                  onClick={() => setAvisos((actuales) => actuales.filter((x) => x.alert_id !== a.alert_id))}>
                  Cerrar
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
