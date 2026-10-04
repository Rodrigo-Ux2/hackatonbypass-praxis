import Link from "next/link";
import type { ReactNode } from "react";

import { Barras, type Barra } from "@/componentes/barras";
import { Icono } from "@/componentes/icono";
import { Severidad } from "@/componentes/etiquetas";
import { api, FalloApi, type Alerta, type ControlAbastecimiento, type ControlCartera, type ControlMargen,
  type ControlSemanal } from "@/lib/api";
import { exposiciones } from "@/lib/digest";
import { contar, formatoFechaCorta, formatoNumero, formatoPesos, formatoPesosCorto } from "@/lib/formato";
import { MODULOS, moduloDe, pendiente } from "@/lib/secciones";

/** Rampa ordinal de un solo tono para la antigüedad de la cartera (validada: monótona, pasos visibles). */
const RAMPA_ANTIGUEDAD = ["#79a9cc", "#4a87b6", "#1f679b", "#003f63"];
/** Gris de contraste para lo que está dentro de la política: lo que no cumple va en el color de estado. */
const CONTEXTO = "#7d8a94";
const GRAVEDAD = ["critica", "alta", "media", "baja"];

function Tarjeta({ titulo, pregunta, enlace, children, pie }: {
  titulo: string; pregunta: string; enlace?: string; children: ReactNode; pie?: ReactNode;
}) {
  return (
    <section className="superficie flex flex-col p-5" aria-label={titulo}>
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h3 className="font-display text-[17px] font-semibold tracking-tight">{titulo}</h3>
          <p className="mt-0.5 text-[13px] text-tinta-3">{pregunta}</p>
        </div>
        {enlace && <Link href={enlace} className="shrink-0 text-[12px] font-semibold text-acento hover:underline">Ver detalle →</Link>}
      </header>
      <div className="flex-1">{children}</div>
      {pie && <div className="mt-4 border-t border-linea-suave pt-3 text-[13px] text-tinta-2">{pie}</div>}
    </section>
  );
}

export function TarjetaCargando({ titulo }: { titulo: string }) {
  return (
    <section className="superficie p-5" aria-busy="true" aria-label={`${titulo}: cargando`}>
      <p className="font-display text-[17px] font-semibold tracking-tight">{titulo}</p>
      <div className="mt-5 space-y-3">{[80, 62, 45, 30].map((w) => <div key={w} className="h-3.5 rounded-r bg-linea-suave motion-safe:animate-pulse" style={{ width: `${w}%` }} />)}</div>
    </section>
  );
}

function NoDisponible({ titulo, error }: { titulo: string; error: unknown }) {
  const mensaje = error instanceof FalloApi ? error.message : "No se pudo conectar con la API de Centinela.";
  return <Tarjeta titulo={titulo} pregunta="Sin datos en este momento"><p className="text-[13px] text-rechazo">{mensaje}</p></Tarjeta>;
}

/** La cifra que abre el tablero: dinero en juego de todas las alertas abiertas, cada exposición una vez. */
export function DineroEnJuego({ alertas }: { alertas: Alerta[] }) {
  const total = [...exposiciones(alertas).values()].reduce((s, e) => s + e.monto, 0);
  const enBandeja = [...exposiciones(alertas.filter((a) => a.bandeja === "bandeja")).values()].reduce((s, e) => s + e.monto, 0);
  const perdidas = alertas.filter(pendiente).filter((a) => a.impacto.tipo_impacto === "perdida_realizada")
    .reduce((s, a) => s + (a.impacto.monto_cop ?? 0), 0);
  return (
    <section className="superficie flex flex-col justify-between p-6" aria-labelledby="dinero-en-juego">
      <div>
        <p id="dinero-en-juego" className="eyebrow">Dinero en juego</p>
        <p className="mt-3 font-display text-[44px] leading-none font-semibold tracking-[-0.05em] sm:text-[52px]">{formatoPesos(total)}</p>
        <p className="mt-3 max-w-[46ch] text-[13px] leading-relaxed text-tinta-3">
          Exposición de las alertas abiertas, contada una sola vez. Es dinero en riesgo o recuperable, no pérdida.
        </p>
        <div className="mt-6">
          <p className="flex justify-between text-[12px] text-tinta-2"><span>Parte que espera tu decisión</span>
            <span className="cifra font-semibold text-tinta">{total ? formatoNumero((100 * enBandeja) / total) : 0} %</span></p>
          {/* Medidor: la pista es un tono más claro de la misma rampa que el relleno. */}
          <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-marino-suave" role="img"
            aria-label={`${formatoPesos(enBandeja)} de ${formatoPesos(total)} esperan tu decisión`}>
            <div className="h-full rounded-full bg-grafico" style={{ width: `${total ? (100 * enBandeja) / total : 0}%` }} />
          </div>
          <p className="mt-2 text-[12px] text-tinta-3">El resto son avisos de seguimiento (Digest) que no piden una decisión hoy.</p>
        </div>
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-4 border-t border-linea-suave pt-4">
        <div><dt className="text-[12px] text-tinta-3">Pide tu decisión</dt><dd className="mt-1 font-display text-[20px] font-semibold">{formatoPesos(enBandeja)}</dd></div>
        <div><dt className="text-[12px] text-tinta-3">Pérdida ya facturada</dt><dd className="mt-1 font-display text-[20px] font-semibold">{formatoPesos(perdidas)}</dd></div>
      </dl>
    </section>
  );
}

type Pendiente = { alerta: Alerta; accion: string; tono: string };

/** Lo que espera al usuario, en orden: decidir propuestas, revisar análisis que no concluyeron, leer informes. */
export function Atencion({ alertas }: { alertas: Alerta[] }) {
  const abiertas = alertas.filter(pendiente);
  const porGravedad = (a: Alerta, b: Alerta) =>
    GRAVEDAD.indexOf(a.severidad) - GRAVEDAD.indexOf(b.severidad) || (b.impacto.monto_cop ?? 0) - (a.impacto.monto_cop ?? 0);
  const decidir = abiertas.filter((a) => a.estado === "propuesta").sort(porGravedad);
  const revisar = abiertas.filter((a) => a.estado === "error" || a.estado === "evidencia_insuficiente").sort(porGravedad);
  const leer = abiertas.filter((a) => a.tipo === "venta_bajo_costo" && a.estado === "nueva").sort(porGravedad);
  const enAnalisis = abiertas.filter((a) => a.estado === "en_analisis").length;
  const lista: Pendiente[] = [
    ...decidir.map((alerta) => ({ alerta, accion: "Decidir", tono: "bg-marino-suave text-marino" })),
    ...revisar.map((alerta) => ({ alerta, accion: "Revisar análisis", tono: "bg-ambar-suave text-ambar-tinta" })),
    ...leer.map((alerta) => ({ alerta, accion: "Leer informe", tono: "bg-rechazo-suave text-rechazo" })),
  ];
  return (
    <section className="superficie flex flex-col overflow-hidden" aria-labelledby="atencion">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-linea-suave px-5 py-4">
        <div>
          <h2 id="atencion" className="font-display text-[19px] font-semibold tracking-tight">Necesita tu atención</h2>
          <p className="mt-0.5 text-[12px] text-tinta-3">
            {contar(decidir.length, "propuesta lista", "propuestas listas")} para decidir
            {revisar.length > 0 && ` · ${contar(revisar.length, "análisis", "análisis")} por revisar`}
            {enAnalisis > 0 && ` · ${formatoNumero(enAnalisis)} en análisis por los agentes`}
          </p>
        </div>
        <Link href="/bandeja" className="text-[12px] font-semibold text-acento hover:underline">Ir a la Bandeja →</Link>
      </header>
      {lista.length ? (
        <ul className="divide-y divide-linea-suave">
          {lista.slice(0, 6).map(({ alerta: a, accion, tono }) => (
            <li key={a.alert_id}>
              <Link href={`/bandeja/${a.alert_id}`} className="flex items-center gap-3 px-5 py-3 no-underline hover:bg-escritorio/60">
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-center text-[11px] font-semibold sm:w-28 ${tono}`}>{accion}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] font-semibold text-tinta">{a.titulo}</span>
                  <span className="mt-0.5 block text-[12px] text-tinta-3">{moduloDe(a.tipo)?.nombre ?? "Otros avisos"} · {a.entidad.etiqueta}</span>
                </span>
                <span className="cifra hidden text-right text-[13px] font-semibold text-tinta sm:block">{formatoPesosCorto(a.impacto.monto_cop ?? 0)}</span>
                <Severidad nivel={a.severidad} />
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center px-5 py-10 text-center">
          <span className="grid size-11 place-items-center rounded-full bg-acento-suave text-acento"><Icono nombre="check" /></span>
          <p className="mt-3 text-[14px] font-semibold">Nada espera tu decisión</p>
          <p className="mt-1 text-[13px] text-tinta-3">{enAnalisis ? `Los agentes analizan ${contar(enAnalisis, "caso")}.` : "Las próximas propuestas aparecerán aquí."}</p>
        </div>
      )}
      {lista.length > 6 && <p className="border-t border-linea-suave px-5 py-2.5 text-[12px] text-tinta-3">Y {formatoNumero(lista.length - 6)} más en la Bandeja.</p>}
    </section>
  );
}

/** ¿Dónde está el dinero? Una barra por área con su dinero en juego; la pérdida facturada va aparte. */
export function DineroPorArea({ alertas }: { alertas: Alerta[] }) {
  const porArea = new Map<string, number>();
  for (const e of exposiciones(alertas).values()) {
    const area = moduloDe(e.tipo)?.href;
    if (area) porArea.set(area, (porArea.get(area) ?? 0) + e.monto);
  }
  const barras: Barra[] = MODULOS.filter((m) => (porArea.get(m.href) ?? 0) > 0)
    .map((m) => ({ clave: m.href, etiqueta: m.nombre, valor: porArea.get(m.href)!, texto: formatoPesosCorto(porArea.get(m.href)!),
      detalle: formatoPesos(porArea.get(m.href)!), enlace: m.href }))
    .sort((a, b) => b.valor - a.valor);
  return (
    <Tarjeta titulo="Dinero en juego por área" pregunta="¿Dónde está el dinero en riesgo o recuperable?">
      {barras.length ? <Barras titulo="Área" unidad="Dinero en juego" barras={barras} />
        : <p className="text-[13px] text-tinta-3">Ninguna área tiene dinero en juego en este corte.</p>}
    </Tarjeta>
  );
}

/** ¿Qué tan vieja es la deuda? Saldo vencido por tramo de antigüedad (FIN-POL-004). */
export async function CarteraPorAntiguedad() {
  const titulo = "Cartera vencida por antigüedad";
  let control: ControlCartera;
  try { control = await api<ControlCartera>("/cartera/control"); } catch (error) { return <NoDisponible titulo={titulo} error={error} />; }
  const nombres: Record<string, string> = { "1_15": "1 a 15 días", "16_30": "16 a 30 días", "31_60": "31 a 60 días", mas_60: "Más de 60 días" };
  const barras: Barra[] = control.tramos.filter((t) => t.tramo in nombres).map((t, i) => ({
    clave: t.tramo, etiqueta: nombres[t.tramo], valor: t.saldo_cop, texto: formatoPesosCorto(t.saldo_cop),
    detalle: `${formatoPesos(t.saldo_cop)} · ${contar(t.facturas, "factura")} · ${contar(t.clientes, "cliente")}`,
    color: RAMPA_ANTIGUEDAD[i] }));
  return (
    <Tarjeta titulo={titulo} pregunta="¿Cuánto nos deben y hace cuánto venció?" enlace="/cartera"
      pie={<>Vencido total <b className="cifra text-tinta">{formatoPesos(control.vencido_total_cop)}</b> · {contar(control.clientes_mas_15, "cliente")} con más de 15 días · {contar(control.clientes_sobre_cupo, "cliente")} sobre su cupo</>}>
      <Barras titulo="Antigüedad" unidad="Saldo vencido" barras={barras} />
    </Tarjeta>
  );
}

/** ¿Qué líneas pierden rentabilidad? Margen de 28 días de cada línea frente al mínimo de OPE-POL-007. */
export async function MargenPorLinea() {
  const titulo = "Margen por línea frente al mínimo";
  let control: ControlMargen;
  try { control = await api<ControlMargen>("/margen/control"); } catch (error) { return <NoDisponible titulo={titulo} error={error} />; }
  const porcentaje = (v: number) => `${formatoNumero(v)} %`;
  const barras: Barra[] = control.lineas.filter((l) => l.margen_28d_pct != null)
    .map((l) => {
      const bajo = l.margen_28d_pct! < l.margen_minimo_pct;
      return { clave: l.linea, etiqueta: l.linea, valor: l.margen_28d_pct!, texto: porcentaje(l.margen_28d_pct!),
        marca: { valor: l.margen_minimo_pct, texto: `Mínimo ${porcentaje(l.margen_minimo_pct)}` },
        color: bajo ? "var(--rechazo)" : CONTEXTO, estado: bajo ? "Bajo mínimo" : undefined,
        detalle: l.margen_perdido_mes_cop ? `Margen perdido ${formatoPesos(l.margen_perdido_mes_cop)} al mes` : undefined,
        enlace: "/margen" };
    })
    .sort((a, b) => (a.valor - a.marca.valor) - (b.valor - b.marca.valor));
  const vencidas = control.revisiones.filter((r) => r.estado === "vencida");
  const perdidoRevisiones = vencidas.reduce((s, r) => s + (r.margen_perdido_mes_cop ?? 0), 0);
  return (
    <Tarjeta titulo={titulo} pregunta="¿Qué líneas venden por debajo del margen que exige la política?" enlace="/margen"
      pie={vencidas.length
        ? <>{contar(vencidas.length, "revisión de precio vencida", "revisiones de precio vencidas")} tras alzas de costo: <b className="cifra text-tinta">{formatoPesos(perdidoRevisiones)}</b> de margen perdido al mes</>
        : "Sin revisiones de precio vencidas."}>
      <Barras titulo="Línea" unidad="Margen 28 días" barras={barras} leyendaMarca="Margen mínimo de OPE-POL-007" />
    </Tarjeta>
  );
}

/** ¿Qué clientes podemos perder y cuánto valen? Los de mayor exposición entre los que dejaron de comprar. */
export function ClientesEnFuga({ alertas }: { alertas: Alerta[] }) {
  const fuga = alertas.filter(pendiente).filter((a) => a.tipo === "cliente_en_fuga")
    .sort((a, b) => (b.impacto.monto_cop ?? 0) - (a.impacto.monto_cop ?? 0));
  const barras: Barra[] = fuga.slice(0, 6).map((a) => ({
    clave: a.alert_id, etiqueta: a.entidad.etiqueta, valor: a.impacto.monto_cop ?? 0, texto: formatoPesosCorto(a.impacto.monto_cop ?? 0),
    detalle: a.titulo, enlace: `/bandeja/${a.alert_id}` }));
  return (
    <Tarjeta titulo="Clientes en riesgo de fuga" pregunta="¿Qué clientes dejaron de comprar y cuánto venden al mes?" enlace="/churn"
      pie={<>{contar(fuga.length, "cliente")} con señales de fuga · se muestran los de mayor exposición</>}>
      {barras.length ? <Barras titulo="Cliente" unidad="Ventas en riesgo (30 días)" barras={barras} />
        : <p className="text-[13px] text-tinta-3">Ningún cliente muestra señales de fuga en este corte.</p>}
    </Tarjeta>
  );
}

function Cifra({ titulo, valor, detalle, enlace, alerta }: { titulo: string; valor: string; detalle: string; enlace: string; alerta: boolean }) {
  return (
    <Link href={enlace} className="superficie group block p-5 no-underline hover:border-acento/40">
      <p className="flex items-center justify-between text-[13px] font-medium text-tinta-2">{titulo}
        <Icono nombre="flecha" size={14} className="text-tinta-3 transition-transform group-hover:translate-x-1" /></p>
      <p className={`mt-2 font-display text-[28px] leading-tight font-semibold tracking-[-0.03em] ${alerta ? "text-tinta" : "text-tinta-2"}`}>{valor}</p>
      <p className="mt-1 text-[12px] text-tinta-3">{detalle}</p>
    </Link>
  );
}

/** Lo que es un solo número no necesita gráfico: descuentos, quiebre y ventas bajo costo. */
export async function CifrasOperacion({ alertas }: { alertas: Alerta[] }) {
  const [descuentos, riesgo] = await Promise.all([
    api<ControlSemanal>("/descuentos/control").catch(() => null),
    api<ControlAbastecimiento>("/inventario/riesgo").catch(() => null),
  ]);
  const ventas = alertas.filter(pendiente).filter((a) => a.tipo === "venta_bajo_costo");
  const perdida = ventas.reduce((s, a) => s + (a.impacto.monto_cop ?? 0), 0);
  const exceso = descuentos?.vendedores.reduce((s, v) => s + (v.exceso_descuento_cop ?? 0), 0) ?? 0;
  const graves = riesgo?.filas.filter((f) => f.estado === "critico" || f.estado === "en_peligro") ?? [];
  const primerQuiebre = graves.map((f) => f.fecha_quiebre_estimada).filter((f): f is string => !!f).sort()[0];
  const ventasRiesgo = graves.reduce((s, f) => s + (f.ventas_en_riesgo_cop ?? 0), 0);
  return (
    <div className="grid gap-4 md:grid-cols-3">
      <Cifra titulo="Descuentos sobre el tope" enlace="/descuentos" alerta={(descuentos?.no_pasan ?? 0) > 0}
        valor={descuentos ? `${descuentos.no_pasan} de ${descuentos.pasan + descuentos.no_pasan} vendedores` : "No disponible"}
        detalle={descuentos ? `Semana al ${formatoFechaCorta(descuentos.semana_fin)} · exceso ${formatoPesos(exceso)}` : "No se pudo consultar el control."} />
      <Cifra titulo="Quiebre de stock" enlace="/inventario" alerta={graves.length > 0}
        valor={riesgo ? contar(graves.length, "SKU en peligro", "SKU en peligro") : "No disponible"}
        detalle={riesgo ? (primerQuiebre ? `Primer quiebre ${formatoFechaCorta(primerQuiebre)} · ventas en riesgo ${formatoPesos(ventasRiesgo)}` : "Todo con cobertura suficiente.")
          : "No se pudo consultar el control."} />
      <Cifra titulo="Ventas bajo costo" enlace="/ventas-bajo-costo" alerta={perdida > 0}
        valor={formatoPesos(perdida)} detalle={ventas.length ? `Pérdida ya facturada en ${contar(ventas.length, "aviso")}` : "Sin ventas bajo costo abiertas."} />
    </div>
  );
}
