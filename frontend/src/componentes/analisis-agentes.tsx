"use client";

import { useEffect, useState, useTransition } from "react";

import { analizar } from "@/app/acciones";

type Paso = { nodo: string; estado: "inicio" | "fin" | "error"; duracion_ms?: number; detalle?: string };

const NOMBRE_PASO: Record<string, string> = {
  evidencia: "Consultando la evidencia",
  analista: "Analista: causa y hallazgos",
  verificar_analisis: "Verificando las cifras del análisis",
  estratega: "Estratega: acción recomendada",
  verificar_estrategia: "Verificando las cifras de la propuesta",
  decisor: "Decisor: revisión de la propuesta",
  empaquetar: "Armando el expediente",
  insuficiente: "Evidencia insuficiente",
  ejecutar: "Ejecutando en borrador",
};

function lectura(paso: Paso): string {
  if (paso.estado === "inicio") return "en curso";
  if (paso.estado === "error") return "error";
  return `${((paso.duracion_ms ?? 0) / 1000).toFixed(1).replace(".", ",")} s`;
}

/** Dispara el análisis de los agentes y muestra cada paso a medida que ocurre. */
export function AnalisisAgentes({ alertId, estado, apiUrl }: { alertId: string; estado: string; apiUrl: string }) {
  const [pasos, setPasos] = useState<Paso[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pendiente, iniciar] = useTransition();

  useEffect(() => {
    const fuente = new EventSource(`${apiUrl}/eventos`);
    fuente.addEventListener("paso_agente", (evento) => {
      const datos = JSON.parse((evento as MessageEvent<string>).data) as Paso & { alert_id: string };
      if (datos.alert_id !== alertId) return;
      setPasos((previos) => {
        if (datos.estado === "inicio") return [...previos, datos];
        const i = previos.findLastIndex((p) => p.nodo === datos.nodo && p.estado === "inicio");
        return i < 0 ? [...previos, datos] : previos.map((p, j) => (j === i ? datos : p));
      });
    });
    return () => fuente.close();
  }, [alertId, apiUrl]);

  const puedeAnalizar = estado === "nueva" || estado === "error";

  return (
    <section aria-labelledby="agentes-titulo" className="mt-8">
      <h2 id="agentes-titulo" className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">
        Análisis de los agentes
      </h2>
      {puedeAnalizar && (
        <button
          type="button"
          disabled={pendiente}
          onClick={() =>
            iniciar(async () => {
              setPasos([]);
              const resultado = await analizar(alertId);
              setError(resultado.ok ? null : resultado.mensaje);
            })
          }
          className="mt-3 min-h-11 rounded-doc bg-marino px-6 text-[16px] font-semibold text-papel transition-transform duration-150 ease-[var(--ease-salida)] hover:bg-[#4a2270] active:scale-[0.98] disabled:opacity-60"
        >
          {pendiente ? "Iniciando…" : estado === "error" ? "Reintentar el análisis" : "Analizar con agentes"}
        </button>
      )}
      {error && (
        <p role="alert" className="mt-3 text-[15px] text-rechazo">
          {error}
        </p>
      )}
      {pasos.length > 0 && (
        <ol aria-live="polite" className="mt-4 divide-y divide-linea-suave border-y border-linea-suave">
          {pasos.map((paso, i) => (
            <li key={i} className="flex items-baseline gap-4 py-2 text-[15px]">
              <span className="cifra w-20 shrink-0 font-mono text-[13px] text-tinta-3">{lectura(paso)}</span>
              <span className={paso.estado === "error" ? "text-rechazo" : "text-tinta"}>
                {NOMBRE_PASO[paso.nodo] ?? paso.nodo}
                {paso.detalle && <span className="block text-[14px] text-tinta-3">{paso.detalle}</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
