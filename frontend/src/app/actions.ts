"use server";

import { refresh } from "next/cache";

import { api, ApiFailure, type HumanDecision } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type ActionResult = { ok: true } | { ok: false; message: string };

async function execute(action: () => Promise<unknown>): Promise<ActionResult> {
  try {
    await action();
  } catch (error) {
    const message =
      error instanceof ApiFailure ? error.message : "No se pudo conectar con la API de Centinela. Intente de nuevo.";
    return { ok: false, message };
  }
  refresh();
  return { ok: true };
}

export async function updateCutoff(): Promise<ActionResult> {
  return execute(() => api("/cutoff/update", { method: "POST" }));
}

export async function decide(alertId: string, decision: HumanDecision): Promise<ActionResult> {
  return execute(() =>
    api(`/alerts/${encodeURIComponent(alertId)}/decision`, { method: "POST", body: JSON.stringify(decision) }),
  );
}

export async function analyze(alertId: string): Promise<ActionResult> {
  return execute(() => api(`/alerts/${encodeURIComponent(alertId)}/analyze`, { method: "POST" }));
}

export async function recordFollowUp(alertId: string, date: string, note: string): Promise<ActionResult> {
  return execute(() => api(`/alerts/${encodeURIComponent(alertId)}/follow_ups`, {
    method: 'POST', body: JSON.stringify({ date, note, type: 'contact', user: 'cfo' }),
  }));
}

export async function updateTask(alertId: string, stepId: string, input: components["schemas"]["TaskUpdate"]): Promise<ActionResult> {
  return execute(() => api(`/alerts/${encodeURIComponent(alertId)}/tasks/${encodeURIComponent(stepId)}`, {
    method: "POST", body: JSON.stringify(input),
  }));
}

export async function closeEpisode(alertId: string, input: components["schemas"]["EpisodeClosure"]): Promise<ActionResult> {
  return execute(() => api(`/alerts/${encodeURIComponent(alertId)}/closure`, { method: "POST", body: JSON.stringify(input) }));
}

export async function prepareOffer(alertId: string, input: components["schemas"]["OfferRequest"]): Promise<ActionResult> {
  return execute(() => api(`/alerts/${encodeURIComponent(alertId)}/offer`, { method: "POST", body: JSON.stringify(input) }));
}

export type SimulationResult =
  | { ok: true; result: components["schemas"]["PricingResult"] }
  | { ok: false; message: string };

/** Price simulation for a new cost; the API records it in the log and does not change any price. */
export async function simulatePrice(request: components["schemas"]["PricingRequest"]): Promise<SimulationResult> {
  try {
    const result = await api<components["schemas"]["PricingResult"]>("/pricing/simulate", {
      method: "POST", body: JSON.stringify(request),
    });
    return { ok: true, result };
  } catch (error) {
    const message = error instanceof ApiFailure ? error.message : "No se pudo conectar con la API de Centinela. Intente de nuevo.";
    return { ok: false, message };
  }
}

export async function markReviewed(alertId: string, note: string, generatedReportAt: string): Promise<ActionResult> {
  return execute(() => api(`/alerts/${encodeURIComponent(alertId)}/reviewed`, {
    method: "POST", body: JSON.stringify({ user: "cfo", role: "management", note: note || null,
      generated_report_at: generatedReportAt }),
  }));
}
