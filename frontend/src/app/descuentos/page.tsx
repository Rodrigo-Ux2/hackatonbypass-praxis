import Link from "next/link";

import { AvisoError, BOTON_PRIMARIO, CABECERA_TABLA, CAMPO, CabeceraControl, Cifra, Indicadores, Lectura, MARCO_TABLA } from "@/componentes/control";
import { api, FalloApi, type ControlSemanal } from "@/lib/api";
import { contar, formatoFechaCorta, formatoNumero, formatoPesos } from "@/lib/formato";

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

  const noPasan = vendedores.filter((v) => v.resultado !== "PASA");
  const exceso = vendedores.reduce((s, v) => s + (v.exceso_descuento_cop ?? 0), 0);
  const pierden = vendedores.filter((v) => v.pierde_facultad_cotizar).length;
  const alBorde = vendedores.filter((v) => !v.pierde_facultad_cotizar && (v.semanas_consecutivas_no_pasa ?? 0) > 0).length;
  const aprobables = vendedores.reduce((s, v) => s + v.lineas_aprobables, 0);
  const conExpediente = noPasan.filter((v) => v.alert_id).length;

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <CabeceraControl titulo="Descuentos por vendedor" politicas={["COM-POL-002 · Precios y descuentos"]}>
        Cada semana se compara cada línea vendida con el tope de descuento de su segmento. Quien supera el tope sin
        aprobación no pasa y llega a la Bandeja del gerente; el Analista evalúa si la práctica trajo beneficio, sin cambiar
        el resultado ni las medidas de la política.
      </CabeceraControl>

      <form action="/descuentos" method="get" className="flex flex-wrap items-end gap-4 rounded-doc border border-linea bg-papel p-4">
        <label className="text-sm font-semibold">Semana que termina el
          <input className={CAMPO} type="date" name="semana_fin" required defaultValue={control?.semana_fin ?? semana} />
        </label>
        <button className={BOTON_PRIMARIO} type="submit">Consultar semana</button>
      </form>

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
            <p>{formatoNumero(control.no_pasan)} de {formatoNumero(control.pasan + control.no_pasan)} vendedores dieron descuentos sobre el tope de su segmento esta semana.</p>
            <div className="flex h-3 overflow-hidden bg-linea-suave" role="img" aria-label={`${control.pasan} pasan y ${control.no_pasan} no pasan`}>
              <span className="bg-exito" style={{ width: `${(control.pasan / Math.max(1, control.pasan + control.no_pasan)) * 100}%` }} />
              <span className="bg-rechazo" style={{ width: `${(control.no_pasan / Math.max(1, control.pasan + control.no_pasan)) * 100}%` }} />
            </div>
          </>}
          sinActuar={<>
            {exceso === 0
              ? <p>Esta semana no hubo descuentos sobre el tope.</p>
              : <>
                <Cifra tono="rechazo">{formatoPesos(exceso)}</Cifra>
                <p>de descuento sobre el tope solo en esta semana; la práctica se repite mientras nadie la revise.</p>
              </>}
            {alBorde > 0 && <p>{contar(alBorde, "vendedor", "vendedores")} ya {alBorde === 1 ? "acumula" : "acumulan"} semanas seguidas fuera de política; con {formatoNumero(control.umbral_semanas_consecutivas)} pierden la facultad de cotizar sin revisión.</p>}
            {pierden > 0 && <p className="font-semibold text-rechazo">{contar(pierden, "vendedor", "vendedores")} ya {pierden === 1 ? "cotiza" : "cotizan"} solo con revisión previa.</p>}
          </>}
          accion={<>
            {conExpediente > 0 && <p>Decidir {contar(conExpediente, "expediente")} en la Bandeja, con la evaluación de beneficio del Analista.</p>}
            {aprobables > 0 && <p>{formatoNumero(aprobables)} líneas eran aprobables: pedir la aprobación especial antes de cotizar, no después.</p>}
            {noPasan.length === 0 && <p>Nada que corregir esta semana.</p>}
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
        <ul className="list-disc space-y-1 pl-5 text-sm text-tinta-2">
          <li>Aprobables: líneas fuera de política que no superaban el tope especial; la aprobación se pide antes de cotizar y no es retroactiva.</li>
          <li>Con {formatoNumero(control.umbral_semanas_consecutivas)} semanas seguidas fuera de política el vendedor pierde la facultad de cotizar sin revisión previa.</li>
          {bajoCostoDentroTope > 0 && <li>{formatoNumero(bajoCostoDentroTope)} líneas se vendieron bajo costo con un descuento permitido: es un problema de precio o costo, no del vendedor, y no cambia su resultado.</li>}
        </ul>
      </>}
    </main>
  );
}
