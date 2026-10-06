import "server-only";

import type { components } from "./api-types";

export type Alert = components["schemas"]["Alert"];
export type AlertDetail = components["schemas"]["AlertDetail"];
export type AlertsList = components["schemas"]["AlertsList"];
export type SimulationStatus = components["schemas"]["SimulationStatus"];
export type Log = components["schemas"]["Log"];
export type RecordedQuery = components["schemas"]["RecordedQuery"];
export type HumanDecision = components["schemas"]["HumanDecision"];
export type ErrorApi = components["schemas"]["Error"];
export type ResultVerification = components["schemas"]["ResultVerification"];
export type InventoryPlan = components["schemas"]["InventoryPlan"];
export type WeeklyControl = components["schemas"]["WeeklyControl"];
export type MarginControl = components["schemas"]["MarginControl"];
export type ReceivablesControl = components["schemas"]["ReceivablesControl"];
export type ReplenishmentControl = components["schemas"]["ReplenishmentControl"];
export type DashboardOverview = components["schemas"]["DashboardOverview"];

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export class ApiFailure extends Error {
  constructor(
    readonly status: number,
    readonly body: ErrorApi | null,
  ) {
    super(body?.message ?? `La API respondió ${status}`);
  }
}

export async function api<T>(route: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${route}`, {
    cache: "no-store",
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ErrorApi | null;
    throw new ApiFailure(response.status, body);
  }
  return response.json() as Promise<T>;
}
