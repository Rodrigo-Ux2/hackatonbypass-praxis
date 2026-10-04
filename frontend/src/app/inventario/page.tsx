import Link from "next/link";
import Form from "next/form";

import { AvisoError, BOTON_PRIMARIO, CAMPO, CabeceraControl, Cifra, Dato, Indicadores, Lectura } from "@/componentes/control";
import { Nota } from "@/componentes/etiquetas";
import { RiesgoQuiebre } from "@/componentes/riesgo-quiebre";
import { api, FalloApi, type ControlAbastecimiento, type EstadoSimulacion, type PlanInventario } from "@/lib/api";
import { formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";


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
      <CabeceraControl area="/inventario" titulo="Quiebre de stock" politicas={["OPE-POL-007"]}
        nota="Riesgo de quiebre al día y plan de compras por producto y bodega. Las recomendaciones quedan pendientes de revisión; las órdenes existentes conservan sus cantidades." />

      {riesgo && (
        <>
          <Indicadores items={[
            { nombre: "Ventas en riesgo", valor: formatoPesos(ventasEnRiesgo), destacado: ventasEnRiesgo > 0 },
            { nombre: "Críticos", valor: formatoNumero(graves.length), detalle: `${formatoNumero(filas.length)} bajo mínimo` },
            { nombre: "Órdenes vencidas", valor: formatoNumero(ordenesVencidas), nota: "Una orden vencida no cuenta como suministro." },
            { nombre: "Primer quiebre", valor: primerQuiebre ? formatoFechaCorta(primerQuiebre) : "Ninguno" },
          ]} />
          <Lectura
            situacion={filas.length === 0
              ? <p>Todo con cobertura.</p>
              : <>{(graves.length > 0 ? graves : filas).slice(0, 4).map((f) => (
                <Dato key={`${f.sku}:${f.bodega_id}`} tono={graves.length > 0 ? "rechazo" : "tinta"}
                  valor={f.cobertura_dias == null ? "—" : `${formatoNumero(f.cobertura_dias)} / ${f.cobertura_minima_dias} días`}>{f.sku} · {f.bodega_id}</Dato>))}
              </>}
            sinActuar={<>
              {ventasEnRiesgo > 0 ? <>
                <Cifra tono="rechazo">{formatoPesos(ventasEnRiesgo)}</Cifra>
                <p className="text-[14px]">en ventas sin atender</p>
              </> : <p>Sin ventas en riesgo cuantificadas.</p>}
              {primerQuiebre && <Dato valor={formatoFechaCorta(primerQuiebre)} tono="rechazo">Primer quiebre</Dato>}
              {ordenesVencidas > 0 && <Dato valor={formatoNumero(ordenesVencidas)}>Órdenes que no llegaron</Dato>}
            </>}
            accion={<>
              {plan && <>
                <Dato tono="exito" valor={`${formatoNumero(compraAdicional)} u.`}>Comprar adicional</Dato>
                <Dato tono="exito" valor={formatoNumero(ajustes)}>Órdenes a reajustar</Dato>
              </>}
              {!plan && filas.length > 0 && <p>Adelantar entregas antes del quiebre.</p>}
              {filas.some((f) => f.alert_id) && <Dato tono="exito" valor={formatoNumero(filas.filter((f) => f.alert_id).length)}>Casos con opciones JEV</Dato>}
            </>}
          />
        </>
      )}

      <RiesgoQuiebre control={riesgo} error={errorRiesgo} />

      <Form action="/inventario" scroll={false} className="superficie flex flex-wrap items-end gap-4 p-4">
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
      </Form>

      {error && <AvisoError>{error}</AvisoError>}
      {plan && <>
        <h2 className="font-display text-[22px] font-semibold">Plan de compras</h2>
        <Indicadores items={[
          { nombre: "Productos / bodegas", valor: formatoNumero(plan.resultados.length) },
          { nombre: "Unidades adicionales", valor: formatoNumero(compraAdicional), detalle: "primer periodo" },
          { nombre: "Órdenes a reajustar", valor: formatoNumero(ajustes), detalle: "primer periodo" },
        ]} />
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-doc bg-marino-suave px-4 py-3 text-sm">
          <span>Error del modelo <strong className="cifra">{metrica("mae")} u.</strong> · WAPE <strong className="cifra">{metrica("wape_pct")}%</strong></span>
          <span className="text-tinta-2">referencia 30 días: {metrica("mae", "baseline_30d")} u. · {metrica("wape_pct", "baseline_30d")}%</span>
          <Nota alinear="derecha" className="ml-auto" texto={`Validación temporal. Modelo entrenado hasta ${formatoFechaCorta(plan.modelo_entrenado_hasta)}. Cobertura: A 10 días, B 7 y C 5. Demanda objetivo: ${plan.objetivo_demanda === "pedidos" ? "unidades solicitadas, incluidas cancelaciones sin fecha conocida" : "salidas de inventario atendidas"}. Las unidades adicionales aumentan una orden existente o crean una nueva; cada mes parte del plan del anterior.`} />
        </p>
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
