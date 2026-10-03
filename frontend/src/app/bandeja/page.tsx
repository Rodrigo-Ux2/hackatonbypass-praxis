import Link from "next/link";

import { Severidad } from "@/componentes/etiquetas";
import { IconoTipo } from "@/componentes/iconos";
import { api, type EstadoSimulacion, type ListaAlertas } from "@/lib/api";
import { agruparDigest, resumenBandeja } from "@/lib/digest";
import { ETIQUETA_IMPACTO, ETIQUETA_TIPO, esDeCartera, formatoFechaLarga, formatoPesos, porDecidir } from "@/lib/formato";

/** Resumen del día: el dinero en juego y las tres decisiones de mayor valor, en lenguaje de negocio. */
export default async function ResumenDelDia() {
  const [lista, digest, simulacion] = await Promise.all([
    api<ListaAlertas>("/alertas?bandeja=bandeja"),
    api<ListaAlertas>("/alertas?bandeja=digest"),
    api<EstadoSimulacion>("/simulacion"),
  ]);
  const { pendientes, enRiesgo, perdidas } = resumenBandeja(lista.alertas);
  const rutinarios = agruparDigest(digest.alertas.filter((a) => porDecidir(a.estado) && !esDeCartera(a)));
  const vencidoRutinario = rutinarios.reduce((total, g) => total + (g.vencido ?? 0), 0);
  // La cartera rutinaria solo vive en su pestaña: aquí el aviso, con el vencido contado una vez por cliente.
  const carteraRutinaria = agruparDigest(digest.alertas.filter((a) => porDecidir(a.estado) && esDeCartera(a)));
  const vencidoCartera = carteraRutinaria.reduce((total, g) => total + (g.vencido ?? 0), 0);
  const claves = [...pendientes].sort((a, b) => (b.impacto.monto_cop ?? 0) - (a.impacto.monto_cop ?? 0)).slice(0, 3);

  return (
    <article className="rounded-doc border border-linea bg-papel">
      <header className="border-b border-linea-suave px-5 py-6 sm:px-8 sm:py-8">
        <p className="text-[14px] text-tinta-2">Resumen del {formatoFechaLarga(simulacion.fecha_simulada)}</p>
        <h1 className="mt-2 max-w-[24ch] font-display text-[30px] leading-[1.15] font-semibold tracking-[-0.02em] text-balance sm:text-[40px]">
          {pendientes.length === 0
            ? "No hay expedientes esperando decisión."
            : `${pendientes.length} ${pendientes.length === 1 ? "expediente espera" : "expedientes esperan"} su revisión`}
        </h1>
        {enRiesgo > 0 && (
          <p className="mt-4 inline-flex items-center rounded-doc bg-ambar px-3 py-2 font-display text-[18px] font-semibold text-marino">
            <span className="cifra">{formatoPesos(enRiesgo)}</span>&nbsp;comprometidos si no se actúa
          </p>
        )}
        {perdidas > 0 && (
          <p className="mt-3 text-[16px] text-rechazo">
            {formatoPesos(perdidas)} de pérdidas facturadas por ventas bajo costo esperan revisión del gerente.
          </p>
        )}
      </header>

      {claves.length > 0 && (
        <section aria-labelledby="claves" className="px-5 py-6 sm:px-8">
          <h2 id="claves" className="text-[16px] font-semibold text-tinta">Las decisiones de mayor valor</h2>
          <ol className="mt-4 space-y-2.5">
            {claves.map((a) => (
              <li key={a.alert_id}>
                <Link
                  href={`/bandeja/${a.alert_id}`}
                  className="group grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-2 rounded-doc border border-linea p-4 no-underline transition-[border-color] duration-150 ease-[var(--ease-salida)] hover:border-tinta-3 sm:grid-cols-[auto_minmax(0,1fr)_auto]"
                >
                  <IconoTipo tipo={a.tipo} className="mt-0.5 text-tinta-2" />
                  <span>
                    <span className="block text-[15px] font-semibold text-tinta">{ETIQUETA_TIPO[a.tipo] ?? a.tipo} · {a.entidad.etiqueta}</span>
                    <span className="mt-1 block text-[15px] leading-snug text-tinta-2">{a.titulo}</span>
                  </span>
                  <span className="col-start-2 flex items-center gap-3 sm:col-start-3 sm:row-start-1 sm:flex-col sm:items-end sm:gap-1">
                    <span className="cifra font-display text-[18px] font-semibold text-tinta">{formatoPesos(a.impacto.monto_cop)}</span>
                    <span className="text-[13px] text-tinta-3">{a.impacto.monto_cop != null && ETIQUETA_IMPACTO[a.impacto.tipo_impacto]}</span>
                    <Severidad nivel={a.severidad} />
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        </section>
      )}

      {(carteraRutinaria.length > 0 || rutinarios.length > 0) && (
        <section aria-labelledby="ademas" className="border-t border-linea-suave px-5 py-6 sm:px-8">
          <h2 id="ademas" className="text-[16px] font-semibold text-tinta">Además, sin decisión inmediata</h2>
          <ul className="mt-3 space-y-2 text-[15px] text-tinta-2">
            {carteraRutinaria.length > 0 && (
              <li>
                Cartera: {carteraRutinaria.length} {carteraRutinaria.length === 1 ? "cliente tiene" : "clientes tienen"} avisos rutinarios con{" "}
                <span className="cifra font-semibold text-tinta">{formatoPesos(vencidoCartera)}</span> vencidos según el último aviso.{" "}
                <Link href="/cartera" className="text-marino underline">Revisarlos en Cartera</Link>
              </li>
            )}
            {rutinarios.length > 0 && (
              <li>
                {rutinarios.length} {rutinarios.length === 1 ? "cliente tiene" : "clientes tienen"} incumplimientos rutinarios sin decidir
                {vencidoRutinario > 0 && <>, con <span className="cifra font-semibold text-tinta">{formatoPesos(vencidoRutinario)}</span> vencidos</>}.
                Están en la pestaña Rutinarios.
              </li>
            )}
          </ul>
        </section>
      )}

      <p className="border-t border-linea-suave px-5 py-4 text-[14px] text-tinta-3 sm:px-8">
        Cada cifra de un expediente cita la consulta que la produjo. Abra un expediente para ver qué pasa si no se actúa y qué cambia con cada opción.
      </p>
    </article>
  );
}
