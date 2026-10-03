import Link from "next/link";

import { api, type Bitacora } from "@/lib/api";
import { formatoFechaHora } from "@/lib/formato";

const TIPO_EVENTO: Record<string, string> = {
  cambio_estado: "Cambio de estado",
  decision_humana: "Decisión humana",
  reloj_avanzado: "Reloj avanzado",
  simulacion_reiniciada: "Simulación reiniciada",
  paquete_generado: "Propuesta de los agentes",
  evidencia_insuficiente: "Evidencia insuficiente",
  error_agente: "Error de los agentes",
  decisor_no_disponible: "Decisor sin respuesta",
  accion_ejecutada: "Acción ejecutada en borrador",
  accion_bloqueada: "Acción bloqueada por guardrails",
  rechazo_memorizado: "Motivo de rechazo guardado",
};

function resumen(datos: Record<string, unknown>): string {
  if ("hacia" in datos) return `${datos.desde} → ${datos.hacia}${datos.actor ? ` por ${datos.actor}` : ""}`;
  if ("decision" in datos) {
    const motivo = datos.motivo ? `: «${datos.motivo}»` : "";
    return `${datos.decision} ${datos.accion_id ?? ""} (${datos.usuario})${motivo}`;
  }
  if ("fecha_simulada" in datos) return `fecha simulada ${datos.fecha_simulada}`;
  return JSON.stringify(datos);
}

export default async function PaginaBitacora() {
  const { integra, eventos } = await api<Bitacora>("/bitacora");
  const recientes = [...eventos].reverse();

  return (
    <main className="mx-auto max-w-[1080px] px-4 py-8 lg:px-8 lg:py-10">
      <header className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
        <h1 className="text-[28px] font-semibold tracking-[-0.02em]">Bitácora</h1>
        <p role="status" className={`font-mono text-[14px] ${integra ? "text-tinta-2" : "font-bold text-rechazo"}`}>
          {integra
            ? `Cadena íntegra · ${eventos.length} eventos`
            : "La cadena de huellas no coincide: la bitácora fue alterada"}
        </p>
      </header>
      <p className="mt-2 max-w-[68ch] text-[15px] text-tinta-2">
        Cada evento guarda la huella del anterior, así que cualquier cambio posterior rompe la cadena.
      </p>
      {recientes.length === 0 ? (
        <p className="mt-10 text-[16px] text-tinta-2">
          Todavía no hay eventos. Aparecen al avanzar el reloj o al decidir un expediente.
        </p>
      ) : (
        <div className="mt-8 overflow-x-auto rounded-doc bg-papel shadow-[0_1px_3px_rgba(26,26,26,0.08)]">
          <table className="w-full min-w-[760px] border-collapse text-[14px]">
            <thead>
              <tr className="border-b border-linea text-left text-tinta-2">
                <th scope="col" className="px-4 py-3 font-semibold">N.º</th>
                <th scope="col" className="px-4 py-3 font-semibold">Momento</th>
                <th scope="col" className="px-4 py-3 font-semibold">Evento</th>
                <th scope="col" className="px-4 py-3 font-semibold">Expediente</th>
                <th scope="col" className="px-4 py-3 font-semibold">Detalle</th>
                <th scope="col" className="px-4 py-3 font-semibold">Huella</th>
              </tr>
            </thead>
            <tbody>
              {recientes.map((e) => (
                <tr key={e.secuencia} className="border-b border-linea-suave align-top">
                  <td className="cifra px-4 py-2.5 font-mono">{e.secuencia}</td>
                  <td className="px-4 py-2.5 whitespace-nowrap">{formatoFechaHora(e.en)}</td>
                  <td className="px-4 py-2.5">{TIPO_EVENTO[e.tipo] ?? e.tipo}</td>
                  <td className="px-4 py-2.5 font-mono">
                    {e.alert_id ? <Link href={`/bandeja/${e.alert_id}`}>{e.alert_id}</Link> : "—"}
                  </td>
                  <td className="px-4 py-2.5">{resumen(e.datos)}</td>
                  <td className="px-4 py-2.5 font-mono text-[13px] text-tinta-3" title={e.huella}>
                    {e.huella.slice(0, 10)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
