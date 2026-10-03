"use server";

import { refresh } from "next/cache";

import { api, FalloApi, type DecisionHumana } from "@/lib/api";
import type { components } from "@/lib/api-tipos";

export type ResultadoAccion = { ok: true } | { ok: false; mensaje: string };

async function ejecutar(accion: () => Promise<unknown>): Promise<ResultadoAccion> {
  try {
    await accion();
  } catch (error) {
    const mensaje =
      error instanceof FalloApi ? error.message : "No se pudo conectar con la API de Centinela. Intente de nuevo.";
    return { ok: false, mensaje };
  }
  refresh();
  return { ok: true };
}

export async function avanzarDia(): Promise<ResultadoAccion> {
  return ejecutar(() => api("/simulacion/avanzar?dias=1", { method: "POST" }));
}

export async function decidir(alertId: string, decision: DecisionHumana): Promise<ResultadoAccion> {
  return ejecutar(() =>
    api(`/alertas/${encodeURIComponent(alertId)}/decision`, { method: "POST", body: JSON.stringify(decision) }),
  );
}

export async function analizar(alertId: string): Promise<ResultadoAccion> {
  return ejecutar(() => api(`/alertas/${encodeURIComponent(alertId)}/analizar`, { method: "POST" }));
}

export async function evaluarDia(): Promise<ResultadoAccion> {
  return ejecutar(() => api('/simulacion/evaluar', { method: 'POST' }));
}

export async function registrarSeguimiento(alertId: string, fecha: string, nota: string): Promise<ResultadoAccion> {
  return ejecutar(() => api(`/alertas/${encodeURIComponent(alertId)}/seguimientos`, {
    method: 'POST', body: JSON.stringify({ fecha, nota, tipo: 'contacto', usuario: 'cfo.demo' }),
  }));
}

export async function actualizarTarea(alertId: string, pasoId: string, entrada: components["schemas"]["ActualizacionTarea"]): Promise<ResultadoAccion> {
  return ejecutar(() => api(`/alertas/${encodeURIComponent(alertId)}/tareas/${encodeURIComponent(pasoId)}`, {
    method: "POST", body: JSON.stringify(entrada),
  }));
}

export async function cerrarEpisodio(alertId: string, entrada: components["schemas"]["CierreEpisodio"]): Promise<ResultadoAccion> {
  return ejecutar(() => api(`/alertas/${encodeURIComponent(alertId)}/cierre`, { method: "POST", body: JSON.stringify(entrada) }));
}

export async function prepararOferta(alertId: string, entrada: components["schemas"]["SolicitudOferta"]): Promise<ResultadoAccion> {
  return ejecutar(() => api(`/alertas/${encodeURIComponent(alertId)}/oferta`, { method: "POST", body: JSON.stringify(entrada) }));
}

export type ResultadoSimulacion =
  | { ok: true; resultado: components["schemas"]["ResultadoPricing"] }
  | { ok: false; mensaje: string };

/** Simulación de precio ante un nuevo costo; la API la registra en la bitácora y no cambia ningún precio. */
export async function simularPrecio(solicitud: components["schemas"]["SolicitudPricing"]): Promise<ResultadoSimulacion> {
  try {
    const resultado = await api<components["schemas"]["ResultadoPricing"]>("/pricing/simular", {
      method: "POST", body: JSON.stringify(solicitud),
    });
    return { ok: true, resultado };
  } catch (error) {
    const mensaje = error instanceof FalloApi ? error.message : "No se pudo conectar con la API de Centinela. Intente de nuevo.";
    return { ok: false, mensaje };
  }
}

export async function marcarRevisada(alertId: string, nota: string, informeGeneradoEn: string): Promise<ResultadoAccion> {
  return ejecutar(() => api(`/alertas/${encodeURIComponent(alertId)}/revisada`, {
    method: "POST", body: JSON.stringify({ usuario: "cfo.demo", rol: "gerencia", nota: nota || null,
      informe_generado_en: informeGeneradoEn }),
  }));
}
