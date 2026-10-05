// Local, deterministic API: these tests use no credentials and consume no AI.
import { createServer } from "node:http";
import { readFileSync } from "node:fs";

const example = JSON.parse(readFileSync(new URL("../../../backend/core/example_data.json", import.meta.url), "utf8"));
const date = "2026-09-30";
const canales = new Set();
let alerts;
let mode;
function reset() { alerts = structuredClone(example.alerts); mode = "normal"; }
reset();

function usage() {
  const suppliers = ["claude", "jev"].map((supplier) => {
    const calls = mode === "empty" ? 0 : 2;
    const group = {
      supplier, calls, input_tokens: calls * 1250, output_tokens: calls * 250,
      cost_usd: !calls || mode === "sin-tarifa" ? 0 : supplier === "claude" ? 0.015 : 0.000105,
      calls_without_rate: mode === "sin-tarifa" ? calls : 0,
    };
    return { ...group, models: calls ? [{ ...group, model: supplier === "claude" ? "claude-sonnet-4-6" : "jev-1.13.0" }] : [] };
  });
  return {
    suppliers, calls: suppliers.reduce((s, p) => s + p.calls, 0),
    tokens: suppliers.reduce((s, p) => s + p.input_tokens + p.output_tokens, 0),
    cost_usd: suppliers.reduce((s, p) => s + p.cost_usd, 0),
    calls_without_rate: suppliers.reduce((s, p) => s + p.calls_without_rate, 0),
    since: mode === "empty" ? null : "2026-10-03T12:00:00Z",
    until: mode === "empty" ? null : "2026-10-03T13:00:00Z",
    persistent: false, scope: "Datos sintéticos de prueba. Importes estimados con las tarifas configuradas.",
  };
}

createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1:8011");
  const json = (data, status = 200) => { res.writeHead(status, { "content-type": "application/json" }); res.end(JSON.stringify(data)); };
  if (url.pathname === "/health") return json({ ok: true });
  if (url.pathname === "/__reset" && req.method === "POST") { reset(); return json({ ok: true }); }
  if (url.pathname === "/__modo" && req.method === "POST") { mode = url.searchParams.get("value"); return json({ ok: true }); }
  if (url.pathname === "/__evento" && req.method === "POST") {
    alerts.push({ ...alerts[0], alert_id: "A-NUEVA", title: "Nueva alerta en tiempo real", status: "new" });
    canales.forEach((channel) => channel.write('event: created_alert\ndata: {"alert_id":"A-NUEVA"}\n\n'));
    return json({ ok: true });
  }
  if (url.pathname === "/events") {
    res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache" });
    res.write(": conectado\n\n");
    canales.add(res);
    const latido = setInterval(() => res.write(": latido\n\n"), 5000);
    res.on("close", () => { clearInterval(latido); canales.delete(res); });
    return;
  }
  if (mode === "error" && ["/alerts", "/ai-usage"].includes(url.pathname)) return json({ message: "API no disponible", code: "no_disponible" }, 503);
  if (url.pathname === "/simulation") return json({ simulated_date: date, start_date: "2025-10-01", end_date: date });
  if (url.pathname === "/ai-usage") return json(usage());
  if (url.pathname === "/alerts") return json({ alerts: alerts.filter((a) => !url.searchParams.has("type") || a.type === url.searchParams.get("type")) });
  if (/^\/alerts\/[^/]+$/.test(url.pathname)) {
    const alert = alerts.find((a) => a.alert_id === decodeURIComponent(url.pathname.split("/")[2]));
    return alert ? json({ alert, package: null, queries: [], verifications: [], executions: [] }) : json({ message: "No existe" }, 404);
  }
  if (url.pathname.endsWith("/follow_ups")) return json({ follow_ups: [], offers: [], plans: [] });
  if (url.pathname === "/receivables/control") return json({ cutoff_date: date, total_overdue_cop: 0, customers_over_15: 0, customers_over_credit_limit: 0, customers_over_concentration: 0, trend_customers: 0, buckets: [], customers: [] });
  if (url.pathname === "/discounts/control") return json({ start_week: "2026-09-24", end_week: url.searchParams.get("end_week") || date, policy: [], consecutive_weeks_threshold: 4, pass_: 0, not_pass: 0, salespeople: [] });
  if (url.pathname === "/margin/control") return json({ cutoff_date: date, policy: [], drop_threshold_pp: 5, rise_threshold_pct: 5, business_days_term: 10, lines: [], reviews: [], drift: [], prices_outside_list: [] });
  if (url.pathname === "/inventory/risk") return json({ cutoff_date: date, policy: [], coverages: {}, horizon_days: 30, trained_model_until: null, rows: [] });
  return json({ code: "no_disponible", message: "Sin datos para este control en la prueba" }, 503);
}).listen(8011, "127.0.0.1");
