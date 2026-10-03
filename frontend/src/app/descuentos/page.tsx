import Link from "next/link";

import { api, FalloApi, type ControlSemanal } from "@/lib/api";
import { formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";

const campo = "mt-1 block rounded-doc border border-linea bg-papel px-3 py-2 text-tinta";
const columnas = ["Vendedor", "Región", "Resultado", "Líneas", "Fuera de política", "Aprobables", "Bajo costo",
  "Precio fuera de lista", "Exceso sobre el tope", "Semanas seguidas", "Expediente"];

export default async function Descuentos({ searchParams }: PageProps<"/descuentos">) {
  const parametros = await searchParams;
  const semana = typeof parametros.semana_fin === "string" ? parametros.semana_fin : "";
  let control: ControlSemanal | null = null;
  let error = "";
  try {
    const consulta = semana ? `?${new URLSearchParams({ semana_fin: semana })}` : "";
    control = await api<ControlSemanal>(`/descuentos/control${consulta}`);
  } catch (fallo) {
    error = fallo instanceof FalloApi ? fallo.message : "No se pudo conectar con el control de descuentos.";
  }
  const vendedores = [...(control?.vendedores ?? [])].sort((a, b) =>
    Number(a.resultado === "PASA") - Number(b.resultado === "PASA") || a.vendedor_id.localeCompare(b.vendedor_id));
  const bajoCostoDentroTope = vendedores.reduce((s, v) => s + v.lineas_bajo_costo_dentro_tope, 0);

  return (
    <main className="mx-auto max-w-[1440px] px-4 py-8 lg:px-8">
      <p className="font-mono text-sm text-marino">CONTROL COMERCIAL · COM-POL-002</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">Descuentos por vendedor</h1>
      <p className="mt-3 max-w-3xl text-tinta-2">
        Cada semana se compara cada línea vendida con el tope de descuento de su segmento. Un descuento sobre el
        tope sin aprobación especial, o sobre el tope especial, hace que el vendedor no pase. Quien no pasa llega a
        la Bandeja del gerente; antes, el Analista evalúa si la práctica trajo beneficio al negocio, sin cambiar el
        resultado ni las medidas de la política.
      </p>

      <form action="/descuentos" method="get" className="my-6 flex flex-wrap items-end gap-4 border-y border-linea py-5">
        <label className="text-sm font-semibold">Semana que termina el
          <input className={campo} type="date" name="semana_fin" required defaultValue={control?.semana_fin ?? semana} />
        </label>
        <button className="rounded-doc bg-marino px-5 py-2 font-semibold text-white" type="submit">Consultar semana</button>
      </form>

      {error && <p role="alert" className="border border-rechazo bg-papel p-5 text-rechazo">{error}</p>}
      {control && <>
        <dl className="mb-6 grid gap-4 sm:grid-cols-3">
          {[["Semana revisada", `${formatoFechaCorta(control.semana_inicio)} — ${formatoFechaCorta(control.semana_fin)}`],
            ["Vendedores que pasan", formatoNumero(control.pasan)],
            ["Vendedores que no pasan", formatoNumero(control.no_pasan)]].map(([titulo, valor]) => (
            <div key={titulo} className="border border-linea bg-papel p-5">
              <dt className="text-sm text-tinta-2">{titulo}</dt>
              <dd className="cifra mt-2 text-2xl font-semibold">{valor}</dd>
            </div>
          ))}
        </dl>
        <div className="overflow-x-auto border border-linea bg-papel">
          <table className="w-full text-sm">
            <caption className="sr-only">Resultado del control de descuentos por vendedor en la semana revisada.</caption>
            <thead><tr className="border-b border-linea text-left text-tinta-2">
              {columnas.map((c) => <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
            </tr></thead>
            <tbody>{vendedores.map((v) => <tr key={v.vendedor_id} className="border-b border-linea-suave">
              <th scope="row" className="px-3 py-3 text-left font-mono font-medium">{v.vendedor_id}</th>
              <td className="px-3 py-3">{v.region ?? "—"}</td>
              <td className={`px-3 py-3 font-semibold ${v.resultado === "PASA" ? "text-tinta-2" : "text-rechazo"}`}>{v.resultado}</td>
              {[v.lineas, v.lineas_fuera_politica, v.lineas_aprobables, v.lineas_bajo_costo, v.lineas_precio_fuera_lista].map((n, i) =>
                <td key={i} className="cifra px-3 py-3">{formatoNumero(n)}</td>)}
              <td className="cifra px-3 py-3">{v.exceso_descuento_cop ? formatoPesos(v.exceso_descuento_cop) : "—"}</td>
              <td className="cifra px-3 py-3">
                {v.semanas_consecutivas_no_pasa ? formatoNumero(v.semanas_consecutivas_no_pasa) : "—"}
                {v.pierde_facultad_cotizar && <span className="block text-[12px] text-rechazo">cotiza con revisión previa</span>}
              </td>
              <td className="px-3 py-3">{v.alert_id
                ? <Link className="font-mono underline" href={`/bandeja/${v.alert_id}`}>{v.alert_id}</Link>
                : v.resultado === "NO PASA" ? <span className="text-tinta-3">Pendiente de barrido</span> : "—"}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-tinta-2">
          <li>Aprobables: líneas fuera de política que no superaban el tope especial; la aprobación se pide antes de cotizar y no es retroactiva.</li>
          <li>Con {formatoNumero(control.umbral_semanas_consecutivas)} semanas seguidas fuera de política el vendedor pierde la facultad de cotizar sin revisión previa.</li>
          {bajoCostoDentroTope > 0 && <li>{formatoNumero(bajoCostoDentroTope)} líneas se vendieron bajo costo con un descuento permitido: es un problema de precio o costo, no del vendedor, y no cambia su resultado.</li>}
        </ul>
      </>}
    </main>
  );
}
