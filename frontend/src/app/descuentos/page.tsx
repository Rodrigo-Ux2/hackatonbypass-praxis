import Link from "next/link";
import Form from "next/form";

import { AvisoError, BOTON_PRIMARIO, CABECERA_TABLA, CAMPO, CabeceraControl, Cifra, Dato, Indicadores, Lectura, MARCO_TABLA, Reglas } from "@/componentes/control";
import { api, FalloApi, type ControlSemanal, type EstadoSimulacion } from "@/lib/api";
import { formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";

const columnas = ["Vendedor", "Región", "Resultado", "Líneas", "Fuera de política", "Aprobables", "Bajo costo",
  "Precio fuera de lista", "Exceso sobre el tope", "Semanas seguidas", "Expediente"];

export default async function Descuentos({ searchParams }: PageProps<"/descuentos">) {
  const parametros = await searchParams;
  const semana = typeof parametros.semana_fin === "string" ? parametros.semana_fin : "";
  let control: ControlSemanal | null = null;
  let error = "";
  const corte = await api<EstadoSimulacion>("/simulacion").then((s) => s.fecha_simulada, () => undefined);
  try {
    const consulta = semana ? `?${new URLSearchParams({ semana_fin: semana })}` : "";
    control = await api<ControlSemanal>(`/descuentos/control${consulta}`);
  } catch (fallo) {
    error = fallo instanceof FalloApi ? fallo.message : "No se pudo conectar con el control de descuentos.";
  }
  const vendedores = [...(control?.vendedores ?? [])].sort((a, b) =>
    Number(a.resultado === "PASA") - Number(b.resultado === "PASA") || a.vendedor_id.localeCompare(b.vendedor_id));
  const bajoCostoDentroTope = vendedores.reduce((s, v) => s + v.lineas_bajo_costo_dentro_tope, 0);

  const noPasan = vendedores.filter((v) => v.resultado !== "PASA");
  const exceso = vendedores.reduce((s, v) => s + (v.exceso_descuento_cop ?? 0), 0);
  const pierden = vendedores.filter((v) => v.pierde_facultad_cotizar).length;
  const alBorde = vendedores.filter((v) => !v.pierde_facultad_cotizar && (v.semanas_consecutivas_no_pasa ?? 0) > 0).length;
  const aprobables = vendedores.reduce((s, v) => s + v.lineas_aprobables, 0);
  const conExpediente = noPasan.filter((v) => v.alert_id).length;

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <CabeceraControl area="/descuentos" titulo="Descuentos fuera de política" politicas={["COM-POL-002"]}
        nota="Cada semana se compara cada línea vendida con el tope de su segmento. Quien lo supera sin aprobación no pasa y llega a la Bandeja; el Analista evalúa si hubo beneficio, sin cambiar el resultado ni las medidas." />

      <Form action="/descuentos" scroll={false} className="superficie flex flex-wrap items-end gap-4 p-4">
        <label className="text-sm font-semibold">Semana que termina el
          <input className={CAMPO} type="date" name="semana_fin" required max={corte} defaultValue={control?.semana_fin ?? semana} />
        </label>
        <button className={BOTON_PRIMARIO} type="submit">Consultar semana</button>
      </Form>

      {error && <AvisoError>{error}</AvisoError>}
      {control && <>
        <Indicadores items={[
          { nombre: "Exceso sobre el tope", valor: formatoPesos(exceso), destacado: exceso > 0,
            detalle: `${formatoFechaCorta(control.semana_inicio)} — ${formatoFechaCorta(control.semana_fin)}` },
          { nombre: "Vendedores que pasan", valor: formatoNumero(control.pasan) },
          { nombre: "Vendedores que no pasan", valor: formatoNumero(control.no_pasan) },
        ]} />

        <Lectura
          situacion={<>
            <Dato valor={`${formatoNumero(control.no_pasan)} de ${formatoNumero(control.pasan + control.no_pasan)}`} tono="rechazo">Sobre el tope</Dato>
            <div className="flex h-3 overflow-hidden bg-linea-suave" role="img" aria-label={`${control.pasan} pasan y ${control.no_pasan} no pasan`}>
              <span className="bg-exito" style={{ width: `${(control.pasan / Math.max(1, control.pasan + control.no_pasan)) * 100}%` }} />
              <span className="bg-rechazo" style={{ width: `${(control.no_pasan / Math.max(1, control.pasan + control.no_pasan)) * 100}%` }} />
            </div>
          </>}
          sinActuar={<>
            {exceso === 0
              ? <p>Nada sobre el tope esta semana.</p>
              : <>
                <Cifra tono="rechazo">{formatoPesos(exceso)}</Cifra>
                <p className="text-[14px]">por semana, mientras nadie lo revise</p>
              </>}
            {alBorde > 0 && <Dato valor={formatoNumero(alBorde)}>{`Camino a perder cotización (${formatoNumero(control.umbral_semanas_consecutivas)} sem.)`}</Dato>}
            {pierden > 0 && <Dato valor={formatoNumero(pierden)} tono="rechazo">Ya cotizan con revisión</Dato>}
          </>}
          accion={<>
            {conExpediente > 0 && <Dato valor={formatoNumero(conExpediente)} tono="exito">Expedientes por decidir</Dato>}
            {aprobables > 0 && <Dato valor={formatoNumero(aprobables)} tono="exito">Líneas: pedir aprobación antes</Dato>}
            {noPasan.length === 0 && <p>Nada que corregir.</p>}
          </>}
        />

        <div className={MARCO_TABLA}>
          <table className="w-full text-sm">
            <caption className="sr-only">Resultado del control de descuentos por vendedor en la semana revisada.</caption>
            <thead><tr className={CABECERA_TABLA}>
              {columnas.map((c) => <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
            </tr></thead>
            <tbody>{vendedores.map((v) => <tr key={v.vendedor_id} className="border-b border-linea-suave">
              <th scope="row" className="px-3 py-3 text-left font-semibold">{v.vendedor_id}</th>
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
                ? <Link className="text-marino underline" href={`/bandeja/${v.alert_id}`}>{v.alert_id}</Link>
                : v.resultado === "NO PASA" ? <span className="text-tinta-3">Pendiente de barrido</span> : "—"}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <Reglas items={[
          "Aprobables: líneas fuera de política que no superaban el tope especial; la aprobación se pide antes de cotizar y no es retroactiva.",
          `Con ${formatoNumero(control.umbral_semanas_consecutivas)} semanas seguidas fuera de política el vendedor pierde la facultad de cotizar sin revisión previa.`,
          ...(bajoCostoDentroTope > 0 ? [`${formatoNumero(bajoCostoDentroTope)} líneas se vendieron bajo costo con un descuento permitido: es un problema de precio o costo, no del vendedor, y no cambia su resultado.`] : []),
        ]} />
      </>}
    </main>
  );
}
