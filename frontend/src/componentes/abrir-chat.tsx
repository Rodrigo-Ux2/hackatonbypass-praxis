"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export function AbrirChat({ alertId }: { alertId: string }) {
  return <button type="button" onClick={() => window.dispatchEvent(new CustomEvent("centinela:abrir-chat", { detail: { alertId } }))} className="inline-flex min-h-11 items-center text-acento underline">Preguntar al chat</button>;
}

/** Compatibilidad con los enlaces antiguos: abrir el mismo asistente persistente. */
export function EnlaceChatAnterior({ alertId }: { alertId?: string }) {
  const router = useRouter();
  useEffect(() => {
    window.dispatchEvent(new CustomEvent("centinela:abrir-chat", { detail: { alertId } }));
    router.replace(alertId ? `/bandeja/${encodeURIComponent(alertId)}` : "/dashboard");
  }, [alertId, router]);
  return <p className="p-8 text-tinta-3" role="status">Abriendo el asistente…</p>;
}
