import Link from "next/link";

import { Severidad } from "@/componentes/etiquetas";
import { api, type EstadoSimulacion, type ListaAlertas } from "@/lib/api";
import { agruparDigest } from "@/lib/digest";
import { esDeCartera, formatoFechaLarga, formatoPesos, porDecidir } from "@/lib/formato";

/** Memorando del día: el dinero en riesgo y las tres decisiones clave, en lenguaje de negocio. */
export default async function MemorandoDelDia() {
  const [lista, digest, simulacion] = await Promise.all([
    api<ListaAlertas>("/alertas?bandeja=bandeja"),
    api<ListaAlertas>("/alertas?bandeja=digest"),
    api<EstadoSimulacion>("/simulacion"),
  ]);
  const rutinarios = agruparDigest(digest.alertas.filter((a) => porDecidir(a.estado) && !esDeCartera(a)));
  const vencidoRutinario = rutinarios.reduce((total, g) => total + (g.vencido ?? 0), 0);
  const pendientes = lista.alertas.filter((a) => porDecidir(a.estado) && !a.cerrada_por_recompra && a.estado_episodio !== "cerrado");
  // La cartera rutinaria solo vive en su pestaña: aquí el aviso, con el vencido contado una vez por cliente.
  const carteraRutinaria = agruparDigest(digest.alertas.filter((a) => porDecidir(a.estado) && esDeCartera(a)));
  const vencidoCartera = carteraRutinaria.reduce((total, g) => total + (g.vencido ?? 0), 0);
  const exposiciones = new Map<string, number>();
  pendientes.filter((a) => a.impacto.tipo_impacto !== "perdida_realizada").forEach((a) => {
    // Las alertas de cartera no traen exposicion_id: el vencido de un cliente se cuenta una sola vez.
    const clave = a.impacto.exposicion_id ?? (esDeCartera(a) ? `cartera:${a.entidad.entidad_id}` : a.alert_id);
    exposiciones.set(clave, Math.max(exposiciones.get(clave) ?? 0, a.impacto.monto_cop ?? 0));
  });
  const enRiesgo = [...exposiciones.values()].reduce((total, monto) => total + monto, 0);
  const perdidas = pendientes.filter((a) => a.impacto.tipo_impacto === "perdida_realizada")
    .reduce((total, a) => total + (a.impacto.monto_cop ?? 0), 0);
  const claves = pendientes.slice(0, 3);

  return (
    <article className="mx-auto max-w-[720px] rounded-doc bg-papel px-6 py-8 shadow-[0_1px_3px_rgba(26,26,26,0.08)] sm:px-10 sm:py-10">
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 font-mono text-[14px] text-tinta-2">
        <dt>Para</dt>
        <dd>Gerencia general y líderes de proceso</dd>
        <dt>Fecha</dt>
        <dd>{formatoFechaLarga(simulacion.fecha_simulada)}</dd>
        <dt>Asunto</dt>
        <dd>Decisiones pendientes del día</dd>
      </dl>
      <hr className="my-6 border-linea" />
      <h1 className="text-[28px] leading-tight font-semibold tracking-[-0.02em] text-balance">
        {pendientes.length === 0 ? (
          "No hay expedientes esperando decisión."
        ) : (
          <>
            {pendientes.length} expedientes esperan revisión{enRiesgo > 0 ? <>, con{" "}
              <span className="cifra whitespace-nowrap">{formatoPesos(enRiesgo)}</span> comprometidos.</> : "."}
          </>
        )}
      </h1>
      {perdidas > 0 && <p className="mt-3 text-[17px] text-rechazo">
        {formatoPesos(perdidas)} de pérdidas facturadas por ventas bajo costo esperan revisión del gerente.
      </p>}
      {carteraRutinaria.length > 0 && (
        <p className="mt-3 text-[16px] text-pretty">
          Cartera: además, {carteraRutinaria.length}{" "}
          {carteraRutinaria.length === 1 ? "cliente tiene" : "clientes tienen"} avisos rutinarios con{" "}
          <span className="cifra whitespace-nowrap">{formatoPesos(vencidoCartera)}</span> vencidos según el último aviso.{" "}
          <Link href="/cartera" className="text-marino underline underline-offset-2">
            Revisarlos en Cartera
          </Link>
        </p>
      )}
      {rutinarios.length > 0 && (
        <p className="mt-3 text-[16px] text-tinta-2 text-pretty">
          Además, {rutinarios.length} {rutinarios.length === 1 ? "cliente tiene" : "clientes tienen"} incumplimientos
          rutinarios sin decidir
          {vencidoRutinario > 0 && (
            <>
              , con <span className="cifra whitespace-nowrap">{formatoPesos(vencidoRutinario)}</span> vencidos según el
              último aviso de cada uno
            </>
          )}
          . Están en la lista de incumplimientos rutinarios.
        </p>
      )}
      {claves.length > 0 && (
        <>
          <h2 className="mt-8 text-[15px] font-semibold">Las tres decisiones de mayor valor</h2>
          <ol className="mt-3 divide-y divide-linea-suave border-y border-linea-suave">
            {claves.map((a) => (
              <li key={a.alert_id}>
                <Link
                  href={`/bandeja/${a.alert_id}`}
                  className="grid grid-cols-[auto_1fr] items-baseline gap-x-4 gap-y-1 py-4 text-tinta no-underline hover:bg-escritorio/60 sm:grid-cols-[auto_1fr_auto]"
                >
                  <span className="font-mono text-[14px] font-bold text-ambar-tinta">{a.alert_id}</span>
                  <span className="text-[16px] leading-snug">{a.titulo}</span>
                  <span className="col-start-2 flex items-baseline gap-3 sm:col-start-3 sm:row-start-1">
                    <span className="cifra text-[16px] font-semibold">{formatoPesos(a.impacto.monto_cop)}</span>
                    <Severidad nivel={a.severidad} />
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </>
      )}
      <p className="mt-8 text-[14px] text-tinta-3">
        Cada cifra de un expediente cita la consulta que la produjo. Abra un expediente para ver su evidencia y decidir.
      </p>
    </article>
  );
}
