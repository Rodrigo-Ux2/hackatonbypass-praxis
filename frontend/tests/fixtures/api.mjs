// API local y determinista: estas pruebas no usan credenciales ni consumen IA.
import { createServer } from "node:http";
import { readFileSync } from "node:fs";

const ejemplo = JSON.parse(readFileSync(new URL("../../../backend/plataforma/datos_ejemplo.json", import.meta.url), "utf8"));
const fecha = "2026-09-30";
const canales = new Set();
let alertas;
let modo;
function reset() { alertas = structuredClone(ejemplo.alertas); modo = "normal"; }
reset();

function consumo() {
  const proveedores = ["claude", "jev"].map((proveedor) => {
    const llamadas = modo === "vacio" ? 0 : 2;
    const grupo = {
      proveedor, llamadas, tokens_entrada: llamadas * 1250, tokens_salida: llamadas * 250,
      costo_usd: !llamadas || modo === "sin-tarifa" ? 0 : proveedor === "claude" ? 0.015 : 0.000105,
      llamadas_sin_tarifa: modo === "sin-tarifa" ? llamadas : 0,
    };
    return { ...grupo, modelos: llamadas ? [{ ...grupo, modelo: proveedor === "claude" ? "claude-sonnet-4-6" : "jev-1.13.0" }] : [] };
  });
  return {
    proveedores, llamadas: proveedores.reduce((s, p) => s + p.llamadas, 0),
    tokens: proveedores.reduce((s, p) => s + p.tokens_entrada + p.tokens_salida, 0),
    costo_usd: proveedores.reduce((s, p) => s + p.costo_usd, 0),
    llamadas_sin_tarifa: proveedores.reduce((s, p) => s + p.llamadas_sin_tarifa, 0),
    desde: modo === "vacio" ? null : "2026-10-03T12:00:00Z",
    hasta: modo === "vacio" ? null : "2026-10-03T13:00:00Z",
    persistente: false, alcance: "Datos sintéticos de prueba. Importes estimados con las tarifas configuradas.",
  };
}

createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1:8011");
  const json = (datos, status = 200) => { res.writeHead(status, { "content-type": "application/json" }); res.end(JSON.stringify(datos)); };
  if (url.pathname === "/health") return json({ ok: true });
  if (url.pathname === "/__reset" && req.method === "POST") { reset(); return json({ ok: true }); }
  if (url.pathname === "/__modo" && req.method === "POST") { modo = url.searchParams.get("valor"); return json({ ok: true }); }
  if (url.pathname === "/__evento" && req.method === "POST") {
    alertas.push({ ...alertas[0], alert_id: "A-NUEVA", titulo: "Nueva alerta en tiempo real", estado: "nueva" });
    canales.forEach((canal) => canal.write('event: alerta_creada\ndata: {"alert_id":"A-NUEVA"}\n\n'));
    return json({ ok: true });
  }
  if (url.pathname === "/eventos") {
    res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache" });
    res.write(": conectado\n\n");
    canales.add(res);
    const latido = setInterval(() => res.write(": latido\n\n"), 5000);
    res.on("close", () => { clearInterval(latido); canales.delete(res); });
    return;
  }
  if (modo === "error" && ["/alertas", "/consumo-ia"].includes(url.pathname)) return json({ mensaje: "API no disponible", codigo: "no_disponible" }, 503);
  if (url.pathname === "/simulacion") return json({ fecha_simulada: fecha, fecha_inicio: "2025-10-01", fecha_fin: fecha });
  if (url.pathname === "/consumo-ia") return json(consumo());
  if (url.pathname === "/alertas") return json({ alertas: alertas.filter((a) => !url.searchParams.has("tipo") || a.tipo === url.searchParams.get("tipo")) });
  if (/^\/alertas\/[^/]+$/.test(url.pathname)) {
    const alerta = alertas.find((a) => a.alert_id === decodeURIComponent(url.pathname.split("/")[2]));
    return alerta ? json({ alerta, paquete: null, consultas: [], verificaciones: [], ejecuciones: [] }) : json({ mensaje: "No existe" }, 404);
  }
  if (url.pathname.endsWith("/seguimientos")) return json({ seguimientos: [], ofertas: [], planes: [] });
  if (url.pathname === "/cartera/control") return json({ fecha_corte: fecha, vencido_total_cop: 0, clientes_mas_15: 0, clientes_sobre_cupo: 0, clientes_concentracion: 0, clientes_tendencia: 0, tramos: [], clientes: [] });
  if (url.pathname === "/descuentos/control") return json({ semana_inicio: "2026-09-24", semana_fin: url.searchParams.get("semana_fin") || fecha, politica: [], umbral_semanas_consecutivas: 4, pasan: 0, no_pasan: 0, vendedores: [] });
  if (url.pathname === "/margen/control") return json({ fecha_corte: fecha, politica: [], umbral_caida_pp: 5, umbral_alza_pct: 5, plazo_dias_habiles: 10, lineas: [], revisiones: [], deriva: [], precios_fuera_lista: [] });
  if (url.pathname === "/inventario/riesgo") return json({ fecha_corte: fecha, politica: [], coberturas: {}, horizonte_dias: 30, modelo_entrenado_hasta: null, filas: [] });
  return json({ codigo: "no_disponible", mensaje: "Sin datos para este control en la prueba" }, 503);
}).listen(8011, "127.0.0.1");
