import Link from "next/link";

import { AvisoError, BOTON_PRIMARIO, CAMPO, CabeceraControl, Cifra, Indicadores, Lectura } from "@/componentes/control";
import { RiesgoQuiebre } from "@/componentes/riesgo-quiebre";
import { api, FalloApi, type ControlAbastecimiento, type EstadoSimulacion, type PlanInventario } from "@/lib/api";
import { contar, formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";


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
  let riesgo: ControlAbastecimiento | null = null;
  let errorRiesgo = "";
  try {
    riesgo = await api<ControlAbastecimiento>("/inventario/riesgo");
  } catch (fallo) {
    errorRiesgo = fallo instanceof FalloApi ? fallo.message : "No se pudo consultar el riesgo de quiebre.";
  }
  const filas = riesgo?.filas ?? [];
  const graves = filas.filter((f) => f.estado === "critico" || f.estado === "en_peligro");
  const ventasEnRiesgo = filas.reduce((s, f) => s + (f.ventas_en_riesgo_cop ?? 0), 0);
  const primerQuiebre = filas.map((f) => f.fecha_quiebre_estimada).filter((f): f is string => !!f).sort()[0];
  const ordenesVencidas = filas.filter((f) => f.oc_vencida).length;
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
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <CabeceraControl titulo="Inventario y abastecimiento" politicas={["OPE-POL-007 · Abastecimiento"]}>
        Riesgo de quiebre al día, demanda prevista por producto y bodega, cobertura de seguridad y cantidades que conviene
        ajustar. Las recomendaciones quedan pendientes de revisión; las órdenes existentes conservan sus cantidades.
      </CabeceraControl>

      {riesgo && (
        <>
          <Indicadores items={[
            { nombre: "Ventas en riesgo por quiebre", valor: formatoPesos(ventasEnRiesgo), destacado: ventasEnRiesgo > 0 },
            { nombre: "Productos críticos o en peligro", valor: formatoNumero(graves.length), detalle: `${formatoNumero(filas.length)} bajo cobertura o con orden vencida` },
            { nombre: "Órdenes de compra vencidas", valor: formatoNumero(ordenesVencidas), detalle: "no cuentan como suministro" },
            { nombre: "Primer quiebre estimado", valor: primerQuiebre ? formatoFechaCorta(primerQuiebre) : "Ninguno" },
          ]} />
          <Lectura
            situacion={filas.length === 0
              ? <p>Ningún producto está bajo su cobertura mínima ni tiene órdenes vencidas.</p>
              : <ul className="space-y-1.5">{graves.slice(0, 4).map((f) => (
                <li key={`${f.sku}:${f.bodega_id}`}><span className="font-semibold text-tinta">{f.sku} · {f.bodega_id}:</span>{" "}
                  {f.cobertura_dias == null ? "sin cobertura medible" : `${formatoNumero(f.cobertura_dias)} días de cobertura`} (mínimo {f.cobertura_minima_dias})</li>))}
                {graves.length === 0 && <li>{contar(filas.length, "producto")} bajo su mínimo, ninguno crítico.</li>}
              </ul>}
            sinActuar={<>
              {ventasEnRiesgo > 0 ? <>
                <Cifra tono="rechazo">{formatoPesos(ventasEnRiesgo)}</Cifra>
                <p>en ventas que no se podrían atender si se agota el inventario.</p>
              </> : <p>Sin ventas en riesgo cuantificadas al corte.</p>}
              {primerQuiebre && <p>El primer quiebre se estima para el <span className="font-semibold text-tinta">{formatoFechaCorta(primerQuiebre)}</span>.</p>}
              {ordenesVencidas > 0 && <p>{contar(ordenesVencidas, "orden vencida", "órdenes vencidas")} no {ordenesVencidas === 1 ? "llegó" : "llegaron"} y no se cuentan como suministro.</p>}
            </>}
            accion={<>
              {plan && <p>Comprar <span className="font-semibold text-tinta">{formatoNumero(compraAdicional)} unidades</span> adicionales y reajustar {formatoNumero(ajustes)} órdenes en el primer periodo, según el plan de abajo.</p>}
              {!plan && !filas.some((f) => f.alert_id) && <p>Revisar la cobertura de los productos de la tabla y adelantar entregas antes de la fecha de quiebre.</p>}
              {filas.some((f) => f.alert_id) && <p>Los casos críticos o con proveedor incumplido están en la Bandeja con opciones evaluadas por JEV.</p>}
            </>}
          />
        </>
      )}

      <RiesgoQuiebre control={riesgo} error={errorRiesgo} />

      <form action="/inventario" method="get" className="flex flex-wrap items-end gap-4 rounded-doc border border-linea bg-papel p-4">
        <label className="text-sm font-semibold">Fecha de corte
          <input className={CAMPO} type="date" name="corte" required defaultValue={corte} />
        </label>
        <label className="text-sm font-semibold">Meses
          <select className={CAMPO} name="meses" defaultValue={meses}>
            {[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <label className="text-sm font-semibold">SKU
          <input className={`${CAMPO} w-36`} name="sku" placeholder="Todos" defaultValue={sku} />
        </label>
        <label className="text-sm font-semibold">Bodega
          <input className={`${CAMPO} w-40`} name="bodega_id" placeholder="Todas" defaultValue={bodega} />
        </label>
        <button className={BOTON_PRIMARIO} type="submit">Consultar plan</button>
      </form>

      {error && <AvisoError>{error}</AvisoError>}
      {plan && <>
        <h2 className="font-display text-[22px] font-semibold">Plan de compras</h2>
        <Indicadores items={[
          { nombre: "Productos / bodegas", valor: formatoNumero(plan.resultados.length) },
          { nombre: "Unidades adicionales", valor: formatoNumero(compraAdicional), detalle: "primer periodo" },
          { nombre: "Órdenes a reajustar", valor: formatoNumero(ajustes), detalle: "primer periodo" },
        ]} />
        <div className="rounded-doc bg-marino-suave p-4 text-sm">
          <p>Validación temporal: error absoluto medio <strong>{metrica("mae")} unidades</strong>; WAPE <strong>{metrica("wape_pct")}%</strong>.
            Referencia de los últimos 30 días: {metrica("mae", "baseline_30d")} unidades de error y {metrica("wape_pct", "baseline_30d")}% WAPE.</p>
          <p className="mt-1 text-tinta-2">Modelo entrenado hasta {formatoFechaCorta(plan.modelo_entrenado_hasta)}.
            Cobertura: A 10 días, B 7 días y C 5 días. Los proveedores se evalúan en cada caso de riesgo de quiebre (arriba), no en este plan.</p>
          <p className="mt-1 text-tinta-2">Demanda objetivo: {plan.objetivo_demanda === "pedidos" ? "unidades solicitadas, incluidas cancelaciones sin fecha conocida" : "salidas de inventario atendidas"}.</p>
        </div>

        <p className="text-sm text-tinta-2">Las unidades adicionales se asignan a aumentar una orden existente o crear una nueva.
          El inventario inicial de cada mes incorpora el plan del mes anterior.</p>
        <div className="space-y-6">
          {visibles.map((serie) => (
            <article key={`${serie.sku}:${serie.bodega_id}`} className="rounded-doc border border-linea bg-papel p-4 sm:p-6">
              <h3 className="font-display text-[18px] font-semibold">{serie.sku} <span className="text-tinta-3">/</span> {serie.bodega_id}</h3>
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
        <nav aria-label="Páginas del plan" className="flex items-center justify-between text-sm">
          {pagina > 1 ? <Link href={enlacePagina(pagina - 1)}>← Anterior</Link> : <span />}
          <p>Página {pagina} de {totalPaginas} · {plan.resultados.length} combinaciones</p>
          {pagina < totalPaginas ? <Link href={enlacePagina(pagina + 1)}>Siguiente →</Link> : <span />}
        </nav>
        <details className="rounded-doc border border-linea bg-papel p-4 text-sm text-tinta-2">
          <summary className="cursor-pointer font-semibold">Supuestos y alcance del plan</summary>
          <ul className="mt-3 list-disc space-y-2 pl-5">{plan.advertencias.map((a) => <li key={a}>{a}</li>)}</ul>
        </details>
      </>}
    </main>
  );
}
