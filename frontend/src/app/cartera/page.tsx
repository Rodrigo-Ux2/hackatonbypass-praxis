import Link from "next/link";

import { Severidad } from "@/componentes/etiquetas";
import { api, FalloApi, type Alerta, type ControlCartera, type ListaAlertas } from "@/lib/api";
import {
  ETIQUETA_ESTADO,
  ETIQUETA_TIPO,
  esDeCartera,
  formatoFechaCorta,
  formatoNumero,
  formatoPesos,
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
            <Link className="font-mono underline" href={`/bandeja/${id}`}>{id}</Link>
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

  return (
    <main className="mx-auto max-w-[1440px] px-4 py-8 lg:px-8">
      <p className="font-mono text-sm text-marino">CONTROL DE CARTERA · FIN-POL-004</p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">Cartera y cobranza</h1>
      <p className="mt-3 max-w-3xl text-tinta-2">
        Cada día se revisa la antigüedad de las facturas abiertas, el saldo frente al cupo, el peso de cada cliente en
        el vencido total y si paga cada vez más tarde frente a su propio histórico. Los casos que piden una decisión
        aparecen primero; el resto queda aquí como seguimiento rutinario. Un saldo vencido es exposición, no una pérdida.
      </p>

      {error && <p role="alert" className="mt-6 border border-rechazo bg-papel p-5 text-rechazo">{error}</p>}
      {control && (
        <>
          <section aria-labelledby="titulo-decidir" className="mt-8">
            <h2 id="titulo-decidir" className="text-xl font-semibold">
              Por decidir · {formatoNumero(porDecidirHoy.length)}
            </h2>
            {porDecidirHoy.length === 0 ? (
              <p className="mt-2 text-tinta-2">Ningún expediente de cartera espera decisión a esta fecha.</p>
            ) : (
              <ul className="mt-3 divide-y divide-linea-suave border-y border-linea bg-papel">
                {porDecidirHoy.map((a) => (
                  <li key={a.alert_id}>
                    <Link
                      href={`/bandeja/${a.alert_id}`}
                      className="grid grid-cols-[auto_1fr] items-baseline gap-x-4 gap-y-1 px-4 py-4 text-tinta no-underline transition-colors duration-150 hover:bg-escritorio/60 sm:grid-cols-[auto_1fr_auto]"
                    >
                      <span className="font-mono text-[14px] font-bold text-ambar-tinta">{a.alert_id}</span>
                      <span className="text-[16px] leading-snug">
                        <span className="block text-[13px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">
                          {ETIQUETA_TIPO[a.tipo] ?? a.tipo} · {ETIQUETA_ESTADO[a.estado] ?? a.estado}
                        </span>
                        {a.titulo}
                      </span>
                      <span className="col-start-2 flex items-baseline gap-3 sm:col-start-3 sm:row-start-1">
                        <span className="cifra text-[16px] font-semibold">{formatoPesos(a.impacto.monto_cop)}</span>
                        <Severidad nivel={a.severidad} />
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <dl className="my-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ["Fecha de corte", formatoFechaCorta(control.fecha_corte)],
              ["Vencido total", formatoPesos(control.vencido_total_cop)],
              ["Clientes con más de 15 días", formatoNumero(control.clientes_mas_15)],
              ["Clientes sobre su cupo", formatoNumero(control.clientes_sobre_cupo)],
              ["Pagan cada vez más tarde", formatoNumero(control.clientes_tendencia)],
            ].map(([titulo, valor]) => (
              <div key={titulo} className="border border-linea bg-papel p-5">
                <dt className="text-sm text-tinta-2">{titulo}</dt>
                <dd className="cifra mt-2 text-2xl font-semibold">{valor}</dd>
              </div>
            ))}
          </dl>

          <section aria-labelledby="titulo-tramos">
            <h2 id="titulo-tramos" className="text-xl font-semibold">Saldo abierto por antigüedad</h2>
            <div className="mt-3 overflow-x-auto border border-linea bg-papel">
              <table className="w-full text-sm">
                <caption className="sr-only">Saldo abierto por tramo de días vencidos y acción que manda la política.</caption>
                <thead>
                  <tr className="border-b border-linea text-left text-tinta-2">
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

          <section aria-labelledby="titulo-clientes" className="mt-10">
            <h2 id="titulo-clientes" className="text-xl font-semibold">
              Clientes con un disparador de la política · {formatoNumero(control.clientes.length)}
            </h2>
            <div className="mt-3 overflow-x-auto border border-linea bg-papel">
              <table className="w-full text-sm">
                <caption className="sr-only">
                  Clientes con facturas de más de 15 días, saldo sobre el cupo, más del 10% del vencido total, pago cada vez
                  más tarde o un expediente de cartera, de mayor a menor vencido.
                </caption>
                <thead>
                  <tr className="border-b border-linea text-left text-tinta-2">
                    {columnas.map((c) => <th scope="col" key={c} className="px-3 py-2 font-semibold">{c}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {control.clientes.map((c) => (
                    <tr key={c.cliente_id} className="border-b border-linea-suave align-top">
                      <th scope="row" className="px-3 py-3 text-left font-normal">
                        <span className="font-mono font-medium">{c.cliente_id}</span>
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

          <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-tinta-2">
            <li>Días de pago: mediana del histórico del cliente frente a sus facturas recientes. Paga cada vez más tarde cuando la reciente supera 1,5 veces la histórica.</li>
            <li>Un saldo sobre el cupo abre expediente solo si además tiene facturas con más de 15 días vencidas.</li>
            <li>Concentración (más del 10% del vencido total) y el tramo de más de 60 días piden decisión cuando el vencido llega a 5 millones; con menos, quedan como seguimiento rutinario.</li>
          </ul>
        </>
      )}
    </main>
  );
}
