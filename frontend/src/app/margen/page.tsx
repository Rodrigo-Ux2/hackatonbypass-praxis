import Link from "next/link";

import { GraficoMargen } from "@/componentes/grafico-margen";
import { SimuladorPrecio } from "@/componentes/simulador-precio";
import { api, FalloApi, type ControlMargen, type EstadoSimulacion } from "@/lib/api";
import { formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";

type Linea = ControlMargen["lineas"][number];

const ESTADO_LINEA: Record<Linea["estado"], string> = {
  normal: "Normal", caida: "Caída sobre el umbral", bajo_minimo: "Bajo el mínimo", sin_datos: "Sin historia suficiente",
};
const ESTADO_REVISION: Record<string, string> = { en_plazo: "En plazo", vencida: "Plazo vencido", revisada: "Lista revisada" };
const pct = (v: number | null | undefined, decimales = 1) =>
  v == null ? "—" : `${v.toLocaleString("es-CO", { maximumFractionDigits: decimales })}%`;

function Expediente({ id, pendiente = "Pendiente de barrido" }: { id: string | null | undefined; pendiente?: string }) {
  return id ? <Link className="font-mono underline" href={`/bandeja/${id}`}>{id}</Link> : <span className="text-tinta-3">{pendiente}</span>;
}

function Explicacion({ linea }: { linea: Linea }) {
  if (linea.estado === "caida" && linea.explicada_por !== null) {
    const principal = linea.causas_explicacion[0];
    return <p className="mt-2 text-sm text-tinta-2">
      Explicada por causas ya detectadas ({pct((linea.parte_explicada ?? 0)*100, 0)} de la caída):{" "}
      {principal?.alert_id ? <Expediente id={principal.alert_id} /> : principal?.episodio === "descuentos:fuera_politica"
        ? "descuentos sobre el tope (control de descuentos)" : principal?.episodio}. No se abre otro expediente.
    </p>;
  }
  if (linea.estado === "caida") {
    return <p className="mt-2 text-sm text-rechazo">Sin una causa única detectada: <Expediente id={linea.alert_id} /></p>;
  }
  if (linea.estado === "bajo_minimo") {
    return <p className="mt-2 text-sm text-tinta-2">Margen de 28 días bajo el mínimo sin una caída reciente: revisión mensual en el Digest.</p>;
  }
  return null;
}

export default async function Margen({ searchParams }: PageProps<"/margen">) {
  const parametros = await searchParams;
  const skuInicial = typeof parametros.sku === "string" ? parametros.sku : "";
  const costoInicial = typeof parametros.costo === "string" ? Number(parametros.costo) || undefined : undefined;
  let control: ControlMargen | null = null;
  let simulacion: EstadoSimulacion | null = null;
  let error = "";
  try {
    [control, simulacion] = await Promise.all([api<ControlMargen>("/margen/control"), api<EstadoSimulacion>("/simulacion")]);
  } catch (fallo) {
    error = fallo instanceof FalloApi ? fallo.message : "No se pudo conectar con el control de margen.";
  }
  const pendientes = control?.revisiones.filter((r) => r.estado !== "revisada") ?? [];
  const enRiesgo = pendientes.reduce((s, r) => s + r.margen_perdido_mes_cop, 0);
  const lineas = [...(control?.lineas ?? [])].sort((a, b) =>
    Number(a.estado === "normal") - Number(b.estado === "normal") || a.linea.localeCompare(b.linea));

  return (
    <main className="mx-auto max-w-[1440px] px-4 py-8 lg:px-8">
      <p className="font-mono text-sm text-marino">CONTROL DE MARGEN · OPE-POL-007 · COM-POL-002</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">Margen y precios</h1>
      <p className="mt-3 max-w-3xl text-tinta-2">
        Cada día se comparan los costos y las listas con la política: un alza de costo de más de{" "}
        {control ? pct(control.umbral_alza_pct, 0) : "5%"} exige revisar el precio en{" "}
        {control?.plazo_dias_habiles ?? 10} días hábiles, ninguna línea debe quedar bajo su margen mínimo y no se vende bajo
        costo sin aprobación escrita. La caída del margen de una línea se reparte entre costo, lista, precio fuera de lista,
        descuento y mezcla; si una causa ya detectada la explica, no se abre otro expediente.
      </p>

      {error && <p role="alert" className="mt-6 border border-rechazo bg-papel p-5 text-rechazo">{error}</p>}
      {control && <>
        <dl className="my-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[["Fecha de corte", formatoFechaCorta(control.fecha_corte)],
            ["Revisiones de precio pendientes", `${formatoNumero(pendientes.length)}${pendientes.some((r) => r.estado === "vencida") ? " · con plazo vencido" : ""}`],
            ["Margen mensual en riesgo por alzas", formatoPesos(enRiesgo)],
            ["Precios bajo la lista en 7 días", formatoNumero(control.precios_fuera_lista.length)]].map(([titulo, valor]) => (
            <div key={titulo} className="border border-linea bg-papel p-5">
              <dt className="text-sm text-tinta-2">{titulo}</dt>
              <dd className="cifra mt-2 text-2xl font-semibold">{valor}</dd>
            </div>
          ))}
        </dl>

        <section aria-labelledby="titulo-lineas">
          <h2 id="titulo-lineas" className="text-xl font-semibold">Margen por línea, ventanas de 7 días</h2>
          <p className="mt-1 text-sm text-tinta-2">
            Regla de metricas.yaml: caída de más de {formatoNumero(control.umbral_caida_pp)} puntos frente al promedio de las 8
            ventanas previas. La línea discontinua es el mínimo de la línea en OPE-POL-007.
          </p>
          <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {lineas.map((l) => (
              <article key={l.linea} className="border border-linea bg-papel p-4">
                <header className="flex flex-wrap items-baseline justify-between gap-2">
                  <h3 className="font-semibold">{l.linea}</h3>
                  <span className={`text-sm font-semibold ${l.estado === "caida" ? "text-rechazo" : l.estado === "bajo_minimo" ? "text-ambar-tinta" : "text-tinta-2"}`}>
                    {ESTADO_LINEA[l.estado]}
                  </span>
                </header>
                <p className="cifra mt-1 text-sm text-tinta-2">
                  7 días {pct(l.margen_7d_pct, 2)} · base {pct(l.base_8_ventanas_pct, 2)}
                  {l.caida_pp != null && l.caida_pp > 0 && <> · caída {formatoNumero(l.caida_pp)} pts</>}
                  {" "}· proyectado {pct(l.margen_proyectado_pct, 2)}
                </p>
                <GraficoMargen linea={l.linea} serie={l.serie} minimo={l.margen_minimo_pct} />
                <Explicacion linea={l} />
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-tinta-2">Ver valores</summary>
                  <table className="mt-2 w-full">
                    <caption className="sr-only">Margen de {l.linea} por ventana de 7 días.</caption>
                    <thead><tr className="text-left text-tinta-3"><th scope="col">Hasta</th><th scope="col">Margen</th><th scope="col">Ventas</th></tr></thead>
                    <tbody>{l.serie.map((p) => <tr key={p.fecha}>
                      <td>{formatoFechaCorta(p.fecha)}</td><td className="cifra">{pct(p.margen_pct, 2)}</td><td className="cifra">{formatoPesos(p.ventas_cop)}</td>
                    </tr>)}</tbody>
                  </table>
                </details>
              </article>
            ))}
          </div>
        </section>

        <section aria-labelledby="titulo-revisiones" className="mt-10">
          <h2 id="titulo-revisiones" className="text-xl font-semibold">Revisiones de precio por alza de costo</h2>
          {control.revisiones.length === 0
            ? <p className="mt-2 text-tinta-2">No hay alzas de costo sobre el umbral de la política al corte.</p>
            : <div className="mt-3 overflow-x-auto border border-linea bg-papel">
              <table className="w-full text-sm">
                <caption className="sr-only">Alzas de costo sobre el umbral de OPE-POL-007 y el estado de su revisión de precio.</caption>
                <thead><tr className="border-b border-linea text-left text-tinta-2">
                  {["Proveedor", "Alza", "SKU", "Plazo", "Estado", "Margen en riesgo al mes", "Ventas bajo costo", "Expediente"].map((c) =>
                    <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                </tr></thead>
                <tbody>{control.revisiones.map((r) => (
                  <tr key={`${r.proveedor_id}-${r.fecha_alza}`} className="border-b border-linea-suave align-top">
                    <th scope="row" className="px-3 py-3 text-left font-mono font-medium">{r.proveedor_id}</th>
                    <td className="cifra px-3 py-3">{pct(r.alza_max_pct)} el {formatoFechaCorta(r.fecha_alza)}</td>
                    <td className="px-3 py-3">
                      <ul className="space-y-1">{r.skus.map((s) => <li key={s.sku}>
                        <span className="font-mono">{s.sku}</span> · margen {pct(s.margen_neto_antes_pct)} → {pct(s.margen_neto_ahora_pct)}
                        {" "}(mín. {pct(s.margen_minimo_pct, 0)}){" "}
                        <Link className="underline" href={`/margen?sku=${s.sku}&costo=${s.costo_nuevo_cop}#simulador`}>simular</Link>
                      </li>)}</ul>
                    </td>
                    <td className="cifra px-3 py-3">{formatoFechaCorta(r.fecha_limite)}
                      {r.estado === "en_plazo" && <span className="block text-tinta-3">{r.dias_habiles_restantes} días hábiles</span>}</td>
                    <td className={`px-3 py-3 font-semibold ${r.estado === "vencida" ? "text-rechazo" : "text-tinta-2"}`}>{ESTADO_REVISION[r.estado]}</td>
                    <td className="cifra px-3 py-3">{formatoPesos(r.margen_perdido_mes_cop)}</td>
                    <td className="cifra px-3 py-3">{formatoNumero(r.ventas_bajo_costo)}</td>
                    <td className="px-3 py-3"><Expediente id={r.alert_id} pendiente={r.estado === "revisada" ? "—" : "Pendiente de barrido"} /></td>
                  </tr>))}</tbody>
              </table>
            </div>}
        </section>

        <section aria-labelledby="titulo-precios" className="mt-10">
          <h2 id="titulo-precios" className="text-xl font-semibold">Ventas bajo la lista sin descuento registrado</h2>
          {control.precios_fuera_lista.length === 0
            ? <p className="mt-2 text-tinta-2">En los últimos 7 días no hubo ventas a un precio menor que la lista vigente.</p>
            : <div className="mt-3 overflow-x-auto border border-linea bg-papel">
              <table className="w-full text-sm">
                <caption className="sr-only">Precios facturados por debajo de la lista vigente en los últimos 7 días.</caption>
                <thead><tr className="border-b border-linea text-left text-tinta-2">
                  {["SKU", "Precio facturado", "Lista vigente", "Costo", "Líneas", "Vendedores", "Bajo costo", "Fuga al mes", "Expediente"].map((c) =>
                    <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                </tr></thead>
                <tbody>{control.precios_fuera_lista.map((p) => (
                  <tr key={`${p.sku}-${p.precio_unitario_cop}`} className="border-b border-linea-suave">
                    <th scope="row" className="px-3 py-3 text-left font-mono font-medium">{p.sku}</th>
                    {[p.precio_unitario_cop, p.lista_vigente_cop, p.costo_unitario_cop].map((v, i) =>
                      <td key={i} className="cifra px-3 py-3">{formatoPesos(v)}</td>)}
                    <td className="cifra px-3 py-3">{formatoNumero(p.lineas)}</td>
                    <td className="px-3 py-3">{p.vendedores}{p.numero_vendedores >= 2 && <span className="block text-[12px] text-tinta-3">posible precio mal cargado</span>}</td>
                    <td className="cifra px-3 py-3">{formatoNumero(p.lineas_bajo_costo)}</td>
                    <td className="cifra px-3 py-3">{formatoPesos(p.fuga_mensual_cop)}</td>
                    <td className="px-3 py-3"><Expediente id={p.alert_id} /></td>
                  </tr>))}</tbody>
              </table>
            </div>}
        </section>

        <details className="mt-10 border-t border-linea pt-6">
          <summary className="cursor-pointer text-xl font-semibold">
            Costos con alza acumulada desde la última lista ({formatoNumero(control.deriva.length)} SKU)
          </summary>
          <p className="mt-2 max-w-3xl text-sm text-tinta-2">
            Lectura acumulada de la misma regla: costo vigente frente al costo del día de la última lista. Va al Digest como
            revisión mensual por línea; las alzas puntuales ya están arriba.
          </p>
          {control.deriva.length > 0 && <div className="mt-3 overflow-x-auto border border-linea bg-papel">
            <table className="w-full text-sm">
              <caption className="sr-only">SKU cuyo costo acumula más del umbral desde la última lista.</caption>
              <thead><tr className="border-b border-linea text-left text-tinta-2">
                {["SKU", "Línea", "Proveedor", "Última lista", "Costo de referencia → vigente", "Alza acumulada", "Margen de lista", "Margen en riesgo al mes"].map((c) =>
                  <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
              </tr></thead>
              <tbody>{control.deriva.map((d) => (
                <tr key={d.sku} className="border-b border-linea-suave">
                  <th scope="row" className="px-3 py-2 text-left font-mono font-medium">{d.sku}</th>
                  <td className="px-3 py-2">{d.linea}</td>
                  <td className="px-3 py-2 font-mono">{d.proveedor_id ?? "—"}</td>
                  <td className="px-3 py-2">{formatoFechaCorta(d.fecha_lista)}</td>
                  <td className="cifra px-3 py-2">{formatoPesos(d.costo_referencia_cop)} → {formatoPesos(d.costo_vigente_cop)}</td>
                  <td className="cifra px-3 py-2">{pct(d.alza_acumulada_pct)}</td>
                  <td className={`cifra px-3 py-2 ${d.margen_lista_pct != null && d.margen_lista_pct < d.margen_minimo_pct ? "font-semibold text-rechazo" : ""}`}>
                    {pct(d.margen_lista_pct)} (mín. {pct(d.margen_minimo_pct, 0)})</td>
                  <td className="cifra px-3 py-2">{formatoPesos(d.margen_perdido_mes_cop)}</td>
                </tr>))}</tbody>
            </table>
          </div>}
        </details>
      </>}

      {simulacion && <SimuladorPrecio key={`${skuInicial}-${costoInicial ?? ""}`} fechaCorte={simulacion.fecha_simulada}
        skuInicial={skuInicial} costoInicial={costoInicial} />}
    </main>
  );
}
