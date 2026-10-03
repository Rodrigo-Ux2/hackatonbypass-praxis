import "server-only";

import type { components } from "./api-tipos";

export type Alerta = components["schemas"]["Alerta"];
export type DetalleAlerta = components["schemas"]["DetalleAlerta"];
export type ListaAlertas = components["schemas"]["ListaAlertas"];
export type EstadoSimulacion = components["schemas"]["EstadoSimulacion"];
export type Bitacora = components["schemas"]["Bitacora"];
export type ConsultaRegistrada = components["schemas"]["ConsultaRegistrada"];
export type DecisionHumana = components["schemas"]["DecisionHumana"];
export type ErrorApi = components["schemas"]["Error"];
export type VerificacionResultado = components["schemas"]["VerificacionResultado"];
export type PlanInventario = components["schemas"]["PlanInventario"];
export type ControlSemanal = components["schemas"]["ControlSemanal"];
export type ControlMargen = components["schemas"]["ControlMargen"];
export type ControlCartera = components["schemas"]["ControlCartera"];
export type ControlAbastecimiento = components["schemas"]["ControlAbastecimiento"];

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export class FalloApi extends Error {
  constructor(
    readonly status: number,
    readonly cuerpo: ErrorApi | null,
  ) {
    super(cuerpo?.mensaje ?? `La API respondió ${status}`);
  }
}

export async function api<T>(ruta: string, init?: RequestInit): Promise<T> {
  const respuesta = await fetch(`${API_URL}${ruta}`, {
    cache: "no-store",
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => null)) as ErrorApi | null;
    throw new FalloApi(respuesta.status, cuerpo);
  }
  return respuesta.json() as Promise<T>;
}
