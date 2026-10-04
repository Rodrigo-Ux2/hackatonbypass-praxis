"use client";

import { useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icono } from "@/componentes/icono";

export function ActualizarVista() {
  const router = useRouter();
  const [pendiente, iniciar] = useTransition();
  return <button type="button" disabled={pendiente} onClick={() => iniciar(() => router.refresh())} className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-linea bg-papel px-4 text-[13px] font-semibold text-tinta-2 hover:bg-escritorio disabled:opacity-50"><Icono nombre="reloj" size={16} />{pendiente ? "Actualizando…" : "Actualizar"}</button>;
}
