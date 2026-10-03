import Link from "next/link";

import { AvisoError, CABECERA_TABLA, CabeceraControl, Cifra, Indicadores, Lectura, MARCO_TABLA } from "@/componentes/control";
import { TarjetaCaso } from "@/componentes/tarjeta-caso";
import { api, FalloApi, type Alerta, type ControlCartera, type ListaAlertas } from "@/lib/api";
import {
  ETIQUETA_TIPO,
  esDeCartera,
  formatoFechaCorta,
  formatoNumero,
  formatoPesos,
  contar,
  porDecidir,
} from "@/lib/formato";

type Cliente = ControlCartera["clientes"][number];

/** Tramos y acción de FIN-POL-004 sección 4 (seguimiento y escalamiento), con la redacción de la política. */
const TRAMOS: Record<string, { nombre: string; accion: string }> = {
  al_dia: { nombre: "Al día", accion: "Aún no vence." },
  "1_15": { nombre: "1 a 15 días", accion: "Recordatorio de pago. Analista de cartera." },
  "16_30": { nombre: "16 a 30 días", accion: "Llamada y acuerdo de pago; alertar al vendedor." },
  "31_60": { nombre: "31 a 60 días", accion: "Pedidos nuevos solo de contado. Jefe de cartera." },
  mas_60: { nombre: "Más de 60 días", accion: "Bloquear despachos y escalar a Dirección Financiera." },
};
/** Del tramo más sano al más grave; el color solo refuerza el nombre del tramo. */
const COLOR_TRAMO: Record<string, string> = {
  al_dia: "bg-linea", "1_15": "bg-rechazo/25", "16_30": "bg-rechazo/50", "31_60": "bg-rechazo/75", mas_60: "bg-rechazo",
};
const columnas = ["Cliente", "Vencido", "Peor tramo", "Saldo y cupo", "Del vencido total", "Días de pago", "Expedientes"];
const pct = (v: number | null | undefined) =>
  v == null ? "—" : `${v.toLocaleString("es-CO", { maximumFractionDigits: 1 })}%`;

function Expedientes({ ids, alertas }: { ids: string[]; alertas: Map<string, Alerta> }) {
  if (ids.length === 0) return <span className="text-tinta-3">Sin expediente</span>;
  return (
    <ul className="space-y-1">
      {ids.map((id) => {
        const alerta = alertas.get(id);
        return (
          <li key={id}>
            <Link className="text-marino underline" href={`/bandeja/${id}`}>{id}</Link>
            {alerta && <span className="text-tinta-3"> · {ETIQUETA_TIPO[alerta.tipo] ?? alerta.tipo}</span>}
          </li>
        );
      })}
    </ul>
  );
}

function DiasDePago({ cliente }: { cliente: Cliente }) {
  const { mediana_dias_pago_historica: antes, mediana_dias_pago_reciente: ahora } = cliente;
  if (antes == null || ahora == null) return <span className="text-tinta-3">Sin historia suficiente</span>;
  return (
    <>
      <span className="cifra">{formatoNumero(antes)} → {formatoNumero(ahora)}</span>
      {cliente.tendencia && <span className="block text-[12px] font-semibold text-rechazo">paga cada vez más tarde</span>}
    </>
  );
}

export default async function Cartera() {
  let control: ControlCartera | null = null;
  let alertas: Alerta[] = [];
  let error = "";
  try {
    const [respuesta, lista] = await Promise.all([api<ControlCartera>("/cartera/control"), api<ListaAlertas>("/alertas")]);
    control = respuesta;
    alertas = lista.alertas.filter(esDeCartera);
  } catch (fallo) {
    error = fallo instanceof FalloApi ? fallo.message : "No se pudo conectar con el control de cartera.";
  }
  const porId = new Map(alertas.map((a) => [a.alert_id, a]));
  const porDecidirHoy = alertas.filter((a) => a.bandeja === "bandeja" && porDecidir(a.estado));

  const saldo = (tramo: string) => control?.tramos.find((t) => t.tramo === tramo)?.saldo_cop ?? 0;
  const clientesTramo = (tramo: string) => control?.tramos.find((t) => t.tramo === tramo)?.clientes ?? 0;
  const totalAbierto = control?.tramos.reduce((s, t) => s + t.saldo_cop, 0) ?? 0;

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-8 lg:px-8">
      <CabeceraControl titulo="Cartera y cobranza" politicas={["FIN-POL-004 · Crédito y cobranza"]}>
        Cada día se revisa la antigüedad de las facturas abiertas, el saldo frente al cupo, el peso de cada cliente en
        el vencido total y si paga cada vez más tarde frente a su propio histórico. Un saldo vencido es exposición, no una pérdida.
      </CabeceraControl>

      {error && <AvisoError>{error}</AvisoError>}
      {control && (
        <>
          <Indicadores items={[
            { nombre: "Vencido total", valor: formatoPesos(control.vencido_total_cop), destacado: control.vencido_total_cop > 0,
              detalle: `al ${formatoFechaCorta(control.fecha_corte)}` },
            { nombre: "Clientes con más de 15 días", valor: formatoNumero(control.clientes_mas_15) },
            { nombre: "Clientes sobre su cupo", valor: formatoNumero(control.clientes_sobre_cupo) },
            { nombre: "Pagan cada vez más tarde", valor: formatoNumero(control.clientes_tendencia), detalle: "frente a su propio histórico" },
          ]} />

          <Lectura
            situacion={<>
              <p>Saldo abierto por antigüedad:</p>
              <div className="flex h-3 overflow-hidden bg-linea-suave" role="img"
                aria-label={control.tramos.map((t) => `${TRAMOS[t.tramo].nombre}: ${formatoPesos(t.saldo_cop)}`).join("; ")}>
                {control.tramos.map((t) => (
                  <span key={t.tramo} className={COLOR_TRAMO[t.tramo]} style={{ width: `${totalAbierto ? (t.saldo_cop / totalAbierto) * 100 : 0}%` }} />
                ))}
              </div>
              <ul className="space-y-1 text-[14px]">
                {control.tramos.map((t) => (
                  <li key={t.tramo} className="flex items-center gap-2">
                    <span aria-hidden className={`size-2.5 shrink-0 ${COLOR_TRAMO[t.tramo]}`} />
                    <span>{TRAMOS[t.tramo].nombre}</span>
                    <span className="cifra ml-auto font-semibold text-tinta">{formatoPesos(t.saldo_cop)}</span>
                  </li>
                ))}
              </ul>
            </>}
            sinActuar={<>
              <Cifra tono="rechazo">{formatoPesos(saldo("16_30"))}</Cifra>
              <p>vencidos entre 16 y 30 días pasan al tramo de 31 a 60 en menos de dos semanas si no se cobran; ahí la política exige vender solo de contado.</p>
              <p><span className="cifra font-semibold text-tinta">{formatoPesos(saldo("mas_60"))}</span> ya superan 60 días ({contar(clientesTramo("mas_60"), "cliente")}) y piden bloqueo de despachos.</p>
              {control.clientes_sobre_cupo > 0 && <p>{contar(control.clientes_sobre_cupo, "cliente")} seguirían comprando por encima de su cupo.</p>}
            </>}
            accion={<>
              <ul className="space-y-2">
                {["16_30", "31_60", "mas_60"].filter((t) => clientesTramo(t) > 0).map((t) => (
                  <li key={t}><span className="font-semibold text-tinta">{TRAMOS[t].nombre} ({contar(clientesTramo(t), "cliente")}):</span> {TRAMOS[t].accion}</li>
                ))}
              </ul>
              {porDecidirHoy.length > 0 && <p>{contar(porDecidirHoy.length, "expediente")} {porDecidirHoy.length === 1 ? "espera" : "esperan"} decisión: ábralos abajo para ver las opciones y sus consecuencias.</p>}
            </>}
          />

          <section aria-labelledby="titulo-decidir">
            <h2 id="titulo-decidir" className="font-display text-[22px] font-semibold">
              Por decidir · {formatoNumero(porDecidirHoy.length)}
            </h2>
            {porDecidirHoy.length === 0 ? (
              <p className="mt-2 text-tinta-2">Ningún expediente de cartera espera decisión a esta fecha.</p>
            ) : (
              <ul className="mt-3 grid gap-2.5 md:grid-cols-2 xl:grid-cols-3">
                {porDecidirHoy.map((a) => <TarjetaCaso key={a.alert_id} alerta={a} />)}
              </ul>
            )}
          </section>
          <section aria-labelledby="titulo-tramos">
            <h2 id="titulo-tramos" className="font-display text-[22px] font-semibold">Saldo abierto por antigüedad</h2>
            <div className={`mt-3 ${MARCO_TABLA}`}>
              <table className="w-full text-sm">
                <caption className="sr-only">Saldo abierto por tramo de días vencidos y acción que manda la política.</caption>
                <thead>
                  <tr className={CABECERA_TABLA}>
                    {["Tramo", "Saldo", "Facturas", "Clientes", "Qué manda FIN-POL-004"].map((c) => (
                      <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {control.tramos.map((t) => (
                    <tr key={t.tramo} className="border-b border-linea-suave">
                      <th scope="row" className="px-3 py-3 text-left font-medium">{TRAMOS[t.tramo].nombre}</th>
                      <td className="cifra px-3 py-3">{formatoPesos(t.saldo_cop)}</td>
                      <td className="cifra px-3 py-3">{formatoNumero(t.facturas)}</td>
                      <td className="cifra px-3 py-3">{formatoNumero(t.clientes)}</td>
                      <td className="px-3 py-3 text-tinta-2">{TRAMOS[t.tramo].accion}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section aria-labelledby="titulo-clientes">
            <h2 id="titulo-clientes" className="font-display text-[22px] font-semibold">
              Clientes con un disparador de la política · {formatoNumero(control.clientes.length)}
            </h2>
            <div className={`mt-3 ${MARCO_TABLA}`}>
              <table className="w-full text-sm">
                <caption className="sr-only">
                  Clientes con facturas de más de 15 días, saldo sobre el cupo, más del 10% del vencido total, pago cada vez
                  más tarde o un expediente de cartera, de mayor a menor vencido.
                </caption>
                <thead>
                  <tr className={CABECERA_TABLA}>
                    {columnas.map((c) => <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {control.clientes.map((c) => (
                    <tr key={c.cliente_id} className="border-b border-linea-suave align-top">
                      <th scope="row" className="px-3 py-3 text-left font-normal">
                        <span className="font-semibold">{c.cliente_id}</span>
                        <span className="block text-[12px] text-tinta-3">{c.segmento}</span>
                      </th>
                      <td className="cifra px-3 py-3">{formatoPesos(c.saldo_vencido_cop)}</td>
                      <td className="px-3 py-3">
                        {TRAMOS[c.tramo].nombre}
                        {c.max_dias_vencido != null && c.max_dias_vencido > 0 && (
                          <span className="block text-[12px] text-tinta-3">factura más atrasada: {c.max_dias_vencido} días</span>
                        )}
                      </td>
                      <td className="px-3 py-3">
                        <span className="cifra">{formatoPesos(c.saldo_abierto_cop)}</span>
                        <span className="block text-[12px] text-tinta-3">cupo {formatoPesos(c.cupo_cop)}</span>
                        {c.sobre_cupo && <span className="block text-[12px] font-semibold text-rechazo">sobre el cupo</span>}
                      </td>
                      <td className="cifra px-3 py-3">{pct(c.pct_vencido_total)}</td>
                      <td className="px-3 py-3"><DiasDePago cliente={c} /></td>
                      <td className="px-3 py-3"><Expedientes ids={c.alert_ids} alertas={porId} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <ul className="list-disc space-y-1 pl-5 text-sm text-tinta-2">
            <li>Días de pago: mediana del histórico del cliente frente a sus facturas recientes. Paga cada vez más tarde cuando la reciente supera 1,5 veces la histórica.</li>
            <li>Un saldo sobre el cupo abre expediente solo si además tiene facturas con más de 15 días vencidas.</li>
            <li>Concentración (más del 10% del vencido total) y el tramo de más de 60 días piden decisión cuando el vencido llega a 5 millones; con menos, quedan como seguimiento rutinario.</li>
          </ul>
        </>
      )}
    </main>
  );
}
