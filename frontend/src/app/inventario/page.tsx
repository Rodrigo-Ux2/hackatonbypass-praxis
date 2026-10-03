import Link from "next/link";

import { RiesgoQuiebre } from "@/componentes/riesgo-quiebre";
import { api, FalloApi, type EstadoSimulacion, type PlanInventario } from "@/lib/api";
import { formatoFechaCorta, formatoNumero } from "@/lib/formato";

const campo = "mt-1 block rounded-doc border border-linea bg-papel px-3 py-2 text-tinta";
const etiquetas = { mantener: "Mantener", aumentar: "Aumentar", reducir: "Reducir", cancelar: "Cancelar" };
const TAMANO = 20;

export default async function Inventario({ searchParams }: PageProps<"/inventario">) {
  const parametros = await searchParams;
  const valor = (clave: string) => typeof parametros[clave] === "string" ? parametros[clave] as string : "";
  let corte = valor("corte");
  let error = "";
  let plan: PlanInventario | null = null;
  const meses = valor("meses") || "3";
  const sku = valor("sku").trim();
  const bodega = valor("bodega_id").trim();
  try {
    if (!corte) corte = (await api<EstadoSimulacion>("/simulacion")).fecha_simulada;
    const consulta = new URLSearchParams({ corte, meses });
    if (sku) consulta.set("sku", sku);
    if (bodega) consulta.set("bodega_id", bodega);
    plan = await api<PlanInventario>(`/inventario/plan?${consulta}`);
  } catch (fallo) {
    error = fallo instanceof FalloApi ? fallo.message : "No se pudo conectar con el servicio de inventario.";
  }
  const totalPaginas = Math.max(1, Math.ceil((plan?.resultados.length ?? 0) / TAMANO));
  const pagina = Math.min(totalPaginas, Math.max(1, Number.parseInt(valor("pagina"), 10) || 1));
  const visibles = plan?.resultados.slice((pagina - 1) * TAMANO, pagina * TAMANO) ?? [];
  const enlacePagina = (p: number) => `/inventario?${new URLSearchParams({ corte, meses, sku, bodega_id: bodega, pagina: String(p) })}`;
  const primeros = plan?.resultados.flatMap((r) => r.meses.slice(0, 1)) ?? [];
  const compraAdicional = primeros.reduce((s, m) => s + m.cantidad_recomendada_a_comprar, 0);
  const ajustes = primeros.reduce((s, m) => s + m.reajustes_ordenes.filter((a) => a.accion !== "mantener").length, 0);
  const metrica = (nombre: string, grupo = "global") => {
    const metricas = plan?.validacion_modelo[grupo] as Record<string, number | null> | undefined;
    const v = metricas?.[nombre];
    return typeof v === "number" ? formatoNumero(v) : "—";
  };

  return (
    <main className="mx-auto max-w-[1440px] px-4 py-8 lg:px-8">
      <p className="font-mono text-sm text-marino">PLANIFICACIÓN DE COMPRAS</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">Inventario para los próximos meses</h1>
      <p className="mt-3 max-w-3xl text-tinta-2">
        Demanda prevista por producto y bodega, cobertura de seguridad y cantidades que conviene ajustar.
        Las recomendaciones quedan pendientes de revisión; las órdenes existentes conservan sus cantidades.
      </p>

      <RiesgoQuiebre />

      <form action="/inventario" method="get" className="my-6 flex flex-wrap items-end gap-4 border-y border-linea py-5">
        <label className="text-sm font-semibold">Fecha de corte
          <input className={campo} type="date" name="corte" required defaultValue={corte} />
        </label>
        <label className="text-sm font-semibold">Meses
          <select className={campo} name="meses" defaultValue={meses}>
            {[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold">SKU
          <input className={`${campo} w-36`} name="sku" placeholder="Todos" defaultValue={sku} />
        </label>
        <label className="text-sm font-semibold">Bodega
          <input className={`${campo} w-40`} name="bodega_id" placeholder="Todas" defaultValue={bodega} />
        </label>
        <button className="rounded-doc bg-marino px-5 py-2 font-semibold text-white" type="submit">Consultar plan</button>
      </form>

      {error && <p role="alert" className="border border-rechazo bg-papel p-5 text-rechazo">{error}</p>}
      {plan && <>
        <dl className="mb-6 grid gap-4 sm:grid-cols-3">
          {[["Productos / bodegas", plan.resultados.length], ["Unidades adicionales · primer periodo", compraAdicional],
            ["Órdenes a reajustar · primer periodo", ajustes]].map(([titulo, numero]) => (
            <div key={titulo} className="border border-linea bg-papel p-5">
              <dt className="text-sm text-tinta-2">{titulo}</dt>
              <dd className="cifra mt-2 text-3xl font-semibold">{formatoNumero(Number(numero))}</dd>
            </div>
          ))}
        </dl>
        <div className="mb-6 border-l-4 border-marino bg-papel p-4 text-sm">
          <p>Validación temporal: error absoluto medio <strong>{metrica("mae")} unidades</strong>; WAPE <strong>{metrica("wape_pct")}%</strong>.
            Referencia de los últimos 30 días: {metrica("mae", "baseline_30d")} unidades de error y {metrica("wape_pct", "baseline_30d")}% WAPE.</p>
          <p className="mt-1 text-tinta-2">Modelo entrenado hasta {formatoFechaCorta(plan.modelo_entrenado_hasta)}.
            Cobertura: A 10 días, B 7 días y C 5 días. Los proveedores se evalúan en cada caso de riesgo de quiebre (arriba), no en este plan.</p>
          <p className="mt-1 text-tinta-2">Demanda objetivo: {plan.objetivo_demanda === "pedidos" ? "unidades solicitadas, incluidas cancelaciones sin fecha conocida" : "salidas de inventario atendidas"}.</p>
        </div>

        <p className="mb-4 text-sm text-tinta-2">Las unidades adicionales se asignan a aumentar una orden existente o crear una nueva.
          El inventario inicial de cada mes incorpora el plan del mes anterior.</p>
        <div className="space-y-6">
          {visibles.map((serie) => (
            <article key={`${serie.sku}:${serie.bodega_id}`} className="border border-linea bg-papel p-4 sm:p-6">
              <h2 className="text-lg font-semibold">{serie.sku} <span className="text-tinta-3">/</span> {serie.bodega_id}</h2>
              <p className="mt-1 text-sm text-tinta-2">Clase {serie.clase_abc} · {serie.fuente_clase_abc === "catalogo_vigente" ? "catálogo vigente" : "calculada al corte"}
                {" · "}Inventario actual: <strong>{formatoNumero(serie.inventario_actual)}</strong>
                {" · "}Pendiente total: {formatoNumero(serie.ordenes_pendientes_total)}
                {" · "}Retrasado: {formatoNumero(serie.ordenes_retrasadas_unidades)}</p>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-sm">
                  <caption className="sr-only">Plan mensual de {serie.sku} en {serie.bodega_id}; cifras en unidades.</caption>
                  <thead><tr className="border-b border-linea text-left text-tinta-2">
                    {["Mes", "Demanda prevista", "Stock inicial", "OC del mes", "Seguridad", "Compra adicional", "Orden nueva", "Stock final"].map((c) =>
                      <th scope="col" key={c} className="px-3 py-2 font-semibold first:pl-0">{c}</th>)}
                  </tr></thead>
                  <tbody>{serie.meses.map((m) => <tr key={m.mes} className="border-b border-linea-suave">
                    <th scope="row" className="whitespace-nowrap py-3 pr-3 text-left font-medium">{m.mes}{m.periodo_parcial ? " (parcial)" : ""}</th>
                    {[m.demanda_pronosticada, m.inventario_inicial_proyectado, m.ordenes_pendientes, m.stock_seguridad,
                      m.cantidad_recomendada_a_comprar, m.cantidad_orden_nueva, m.inventario_final_proyectado].map((n, i) =>
                      <td key={i} className={`cifra px-3 py-3 ${i === 4 ? "font-semibold text-marino" : ""}`}>{formatoNumero(n)}</td>)}
                  </tr>)}</tbody>
                </table>
              </div>
              <details className="mt-4">
                <summary className="cursor-pointer font-semibold text-marino">Ver reajustes exactos y condiciones de entrega</summary>
                {serie.meses.map((m) => <div key={m.mes} className="mt-4 border-t border-linea-suave pt-3 text-sm">
                  <h3 className="font-semibold">{m.mes} · {formatoFechaCorta(m.inicio)} — {formatoFechaCorta(m.fin)}</h3>
                  {m.reajustes_ordenes.length > 0 && <ul className="mt-2 space-y-2">{m.reajustes_ordenes.map((a) => <li key={a.oc_id}>
                    <strong>{etiquetas[a.accion]} {a.oc_id}</strong> · {a.proveedor_id} · llegada {formatoFechaCorta(a.fecha_esperada)}:
                    {" "}{formatoNumero(a.cantidad_actual)} → {formatoNumero(a.cantidad_recomendada)} unidades
                    {" "}({a.diferencia_unidades > 0 ? "+" : ""}{formatoNumero(a.diferencia_unidades)}).
                  </li>)}</ul>}
                  {m.cantidad_orden_nueva > 0 && <p className="mt-2">Crear una orden por <strong>{formatoNumero(m.cantidad_orden_nueva)} unidades</strong>.</p>}
                  {m.reajustes_ordenes.length === 0 && m.cantidad_orden_nueva === 0 && <p className="mt-2">El stock proyectado cubre este periodo.</p>}
                  {m.metodo === "baseline_historia_corta" && <p className="mt-2">Historia corta: se utilizó el promedio observado.</p>}
                  {m.advertencias.map((a) => <p key={a} className="mt-2 text-tinta-2">{a}</p>)}
                </div>)}
                {serie.ordenes_fuera_plan.map((a) => <p key={a.oc_id} className="mt-3 text-sm">
                  <strong>Mantener {a.oc_id}: {formatoNumero(a.cantidad_recomendada)} unidades</strong> (diferencia: 0). {a.motivo}
                </p>)}
              </details>
            </article>
          ))}
        </div>
        <nav aria-label="Páginas del plan" className="my-6 flex items-center justify-between text-sm">
          {pagina > 1 ? <Link href={enlacePagina(pagina - 1)}>← Anterior</Link> : <span />}
          <p>Página {pagina} de {totalPaginas} · {plan.resultados.length} combinaciones</p>
          {pagina < totalPaginas ? <Link href={enlacePagina(pagina + 1)}>Siguiente →</Link> : <span />}
        </nav>
        <details className="border-t border-linea pt-4 text-sm text-tinta-2">
          <summary className="cursor-pointer font-semibold">Supuestos y alcance del plan</summary>
          <ul className="mt-3 list-disc space-y-2 pl-5">{plan.advertencias.map((a) => <li key={a}>{a}</li>)}</ul>
        </details>
      </>}
    </main>
  );
}
