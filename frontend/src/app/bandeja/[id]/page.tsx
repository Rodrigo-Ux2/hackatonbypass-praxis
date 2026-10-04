import Link from "next/link";
import { notFound } from "next/navigation";

import { AnalisisAgentes } from "@/componentes/analisis-agentes";
import { AbrirChat } from "@/componentes/abrir-chat";
import { moduloDe } from "@/lib/secciones";
import { Anexo } from "@/componentes/anexo";
import { Dictamen } from "@/componentes/dictamen";
import { CerrarEpisodio, EjecucionPlan } from "@/componentes/ejecucion-plan";
import { Estado, MarcaAnexo, Nota, Severidad } from "@/componentes/etiquetas";
import { Evidencia } from "@/componentes/evidencia";
import { IconoTipo } from "@/componentes/iconos";
import { InformeGerente } from "@/componentes/informe-gerente";
import { MetricasCaso } from "@/componentes/metricas-caso";
import { PrepararOferta } from "@/componentes/preparar-oferta";
import { Seguimiento } from "@/componentes/seguimiento";
import { SeguimientoCliente } from "@/componentes/seguimiento-cliente";
import { Sello } from "@/componentes/sello";
import { SinActuar } from "@/componentes/sin-actuar";
import { api, FalloApi, type DetalleAlerta } from "@/lib/api";
import type { components } from "@/lib/api-tipos";
import { ETIQUETA_IMPACTO, ETIQUETA_TIPO, formatoFechaLarga, formatoPesos, letrasAnexo, MOTIVOS_RECHAZO } from "@/lib/formato";

const ETIQUETA_BENEFICIO: Record<string, string> = {
  solo_mala_practica: "Solo mala práctica",
  beneficio_aparente: "Beneficio aparente para el negocio",
  no_concluyente: "No concluyente",
};

const accion = (id?: string | null) => (id ?? "la propuesta").replaceAll("_", " ");

/** Una línea por precedente: qué se propuso, qué decidió la gerencia y cómo terminó. */
function describirPrecedente(p: components["schemas"]["Precedente"]): string {
  const decision = p.decision === "rechazada"
    ? `se rechazó ${accion(p.accion_recomendada)} (${MOTIVOS_RECHAZO[p.motivo_categoria ?? "otro"].toLowerCase()})${p.motivo ? `: «${p.motivo}»` : ""}`
    : `se aprobó ${accion(p.accion_decidida)}${p.decision === "editada" ? " con cambios" : ""}`;
  return `${decision}. ${p.resultado ? `Resultado: ${p.resultado}.` : "Resultado aún sin verificar."}`;
}

async function cargar(id: string): Promise<DetalleAlerta> {
  try {
    return await api<DetalleAlerta>(`/alertas/${encodeURIComponent(id)}`);
  } catch (error) {
    if (error instanceof FalloApi && error.status === 404) notFound();
    throw error;
  }
}

function Encabezado({ numero, titulo, id }: { numero: number; titulo: string; id: string }) {
  return (
    <h2 id={id} className="flex items-center gap-3 text-[18px] font-semibold text-tinta">
      <span aria-hidden className="cifra grid size-7 place-items-center rounded-doc bg-marino-suave text-[14px] text-marino">{numero}</span>
      {titulo}
    </h2>
  );
}

export default async function Expediente({ params }: PageProps<"/bandeja/[id]">) {
  const { id } = await params;
  const { alerta, paquete, consultas, verificaciones, ejecuciones } = await cargar(id);
  const comercial = alerta.tipo === "cliente_en_fuga";
  const seguimiento = comercial ? await api<components["schemas"]["Seguimientos"]>(`/alertas/${encodeURIComponent(id)}/seguimientos`) : null;
  const reloj = await api<components["schemas"]["EstadoSimulacion"]>("/simulacion");
  const abierto = !alerta.estado_episodio || ["activo", "en_observacion"].includes(alerta.estado_episodio);
  const letras = letrasAnexo(consultas.map((c) => c.query_id));
  const letra = (queryId: string) => letras.get(queryId);
  const decision = [...alerta.historial_estados].reverse().find((c) => c.estado === "aprobada" || c.estado === "rechazada");
  const decidible = !!paquete && alerta.estado === "propuesta" && abierto;
  const paqueteAnterior = !!paquete && ["en_analisis", "error", "evidencia_insuficiente"].includes(alerta.estado);
  const sinActuar = <SinActuar alerta={alerta} peligro={paquete?.evaluacion_opciones?.probabilidad_peligro ?? null} letra={letra} />;
  const politica = paquete?.politica_aplicable[0];

  return (
    <article className="rounded-doc border border-linea bg-papel">
      <Link href={moduloDe(alerta.tipo)?.href ?? "/bandeja"} className="mx-5 mt-4 inline-flex min-h-11 items-center gap-2 text-[15px] text-tinta-2">
        <svg aria-hidden width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
          <path d="M10 3 5 8l5 5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        {moduloDe(alerta.tipo)?.nombre ?? "Bandeja"}
      </Link>

      <header className="px-5 pt-5 pb-6 sm:px-8 sm:pt-7">
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] text-tinta-2">
          <IconoTipo tipo={alerta.tipo} className="text-tinta-2" />
          <span>{ETIQUETA_TIPO[alerta.tipo] ?? alerta.tipo} · {alerta.entidad.etiqueta}</span>
          <span className={`inline-flex items-center ${alerta.confianza.nivel === "alta" ? "font-semibold text-exito" : "text-tinta-2"}`}>
            Confianza {alerta.confianza.nivel}
            {alerta.confianza.valor != null && ` ${Math.round(alerta.confianza.valor * 100)}%`}
            <Nota texto={`${alerta.confianza.motivo}. Juicio no calibrado.`} />
          </span>
          <span className="ml-auto text-tinta-3">Expediente {alerta.alert_id} · {formatoFechaLarga(alerta.fecha_simulada)}</span>
        </p>
        <h1 className="mt-4 max-w-[28ch] font-display text-[28px] leading-[1.15] font-semibold tracking-[-0.02em] text-balance sm:text-[36px]">
          {alerta.titulo}
        </h1>
        <div className="mt-5 flex flex-wrap items-center gap-2.5">
          {alerta.impacto.monto_cop == null ? (
            <span className="rounded-doc border border-linea px-3 py-1.5 text-[15px] text-tinta-2">Impacto no cuantificado</span>
          ) : (
            <span className="rounded-doc bg-ambar px-3 py-1.5 font-display text-[18px] font-semibold text-dark">
              <span className="cifra">{formatoPesos(alerta.impacto.monto_cop)}</span> {ETIQUETA_IMPACTO[alerta.impacto.tipo_impacto]}
            </span>
          )}
          <Severidad nivel={alerta.severidad} />
          <span className="text-[14px] text-tinta-2">
            {alerta.tipo === "venta_bajo_costo"
              ? (alerta.estado_episodio === "cerrado" ? "Revisada por gerencia" : "Pendiente de revisión por gerencia")
              : <Estado estado={alerta.estado} />}
            {alerta.estado_episodio && alerta.estado_episodio !== "activo" && ` · episodio ${alerta.estado_episodio}`}
          </span>
        </div>
        {paquete && <p className="mt-5 max-w-[68ch] text-[18px] leading-snug text-tinta text-pretty">{paquete.resumen}</p>}

        {decision && <div className="mt-5"><Sello aprobado={decision.estado === "aprobada"} actor={decision.actor} en={decision.en} /></div>}
        {alerta.cerrada_por_recompra && (
          <p className="mt-4 rounded-doc border border-linea bg-escritorio px-4 py-3 text-[15px]">
            Recompra observada. Este episodio comercial está cerrado; los casos relacionados conservan su propio estado.
          </p>
        )}
        {alerta.cierre_motivo && (
          <p className="mt-3 text-[15px] text-tinta-2">Cierre{alerta.cierre_fecha && ` el ${alerta.cierre_fecha}`}: {alerta.cierre_motivo}</p>
        )}
        <p className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-[15px]">
          <AbrirChat alertId={id} />
          {(alerta.relacionadas?.length ?? 0) > 0 && (
            <span className="inline-flex min-h-11 flex-wrap items-center gap-x-2 text-tinta-2">
              Relacionados
              {alerta.relacionadas?.map((rel) => <Link key={rel} className="text-marino underline" href={`/bandeja/${rel}`}>{rel}</Link>)}
            </span>
          )}
        </p>
      </header>

      <section aria-labelledby="pasa-titulo" className="border-t border-linea-suave px-5 py-6 sm:px-8">
        <Encabezado numero={1} titulo="Qué está pasando" id="pasa-titulo" />
        <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(260px,340px)]">
          <div className="max-w-[68ch] space-y-5 text-[16px]">
            {paqueteAnterior && (
              <div className="rounded-doc border border-ambar bg-ambar-suave p-4">
                <p>Versión anterior: el reanálisis aún no produce una propuesta aprobable.</p>
                {abierto && <AnalisisAgentes alertId={id} estado={alerta.estado} />}
              </div>
            )}
            {paquete ? (
              <>
                <p>{paquete.que_paso}</p>
                <div>
                  <h3 className="text-[15px] font-semibold text-tinta">
                    {paquete.causa.estado === "desconocida" ? "Causa por confirmar" : "Por qué ocurre"}
                    {paquete.causa.estado !== "desconocida" && <Nota texto="Hipótesis de los agentes, no causa confirmada." />}
                  </h3>
                  <p className="mt-1 text-tinta-2">
                    {paquete.causa.texto}
                    {paquete.causa.query_ids.map((q) => <MarcaAnexo key={q} letra={letra(q)} />)}
                  </p>
                </div>
                <div>
                  <h3 className="text-[15px] font-semibold text-tinta">Hallazgos verificados</h3>
                  <ul className="mt-1 space-y-1.5 text-tinta-2">
                    {paquete.afirmaciones.map((a) => (
                      <li key={a.texto} className="flex gap-2">
                        <span aria-hidden className="mt-[9px] size-1.5 shrink-0 rounded-full bg-marino" />
                        <span>{a.texto}<MarcaAnexo letra={letra(a.query_id)} /></span>
                      </li>
                    ))}
                  </ul>
                </div>
                {paquete.evaluacion_beneficio && (
                  <div className="rounded-doc bg-marino-suave p-4">
                    <h3 className="text-[15px] font-semibold text-tinta">
                      {ETIQUETA_BENEFICIO[paquete.evaluacion_beneficio.clasificacion] ?? paquete.evaluacion_beneficio.clasificacion}
                      <Nota texto={paquete.evaluacion_beneficio.alcance} />
                    </h3>
                    <p className="mt-1 text-tinta-2">
                      {paquete.evaluacion_beneficio.justificacion}
                      {paquete.evaluacion_beneficio.query_ids.map((q) => <MarcaAnexo key={q} letra={letra(q)} />)}
                    </p>
                  </div>
                )}
                {(paquete.evidencia_faltante?.length ?? 0) > 0 && (
                  <div>
                    <h3 className="text-[15px] font-semibold text-tinta">Qué falta confirmar</h3>
                    <ul className="mt-1 list-disc pl-5 text-tinta-2">{paquete.evidencia_faltante?.map((e) => <li key={e}>{e}</li>)}</ul>
                  </div>
                )}
                {(paquete.precedentes?.length ?? 0) > 0 && (
                  <div>
                    <h3 className="flex items-center gap-1 text-[15px] font-semibold text-tinta">Decisiones previas que tuvieron en cuenta
                      <Nota texto="Lo que decidió la gerencia en casos parecidos y cómo terminaron. Es criterio para los agentes, no una regla: la política prevalece." /></h3>
                    <ul className="mt-1 list-disc pl-5 text-tinta-2">{paquete.precedentes?.map((p) => <li key={p.alert_id}>
                      <Link href={`/bandeja/${p.alert_id}`} className="underline">{p.alert_id}</Link> · {p.entidad}: {describirPrecedente(p)}
                    </li>)}</ul>
                  </div>
                )}
              </>
            ) : alerta.informe ? (
              <InformeGerente alertId={alerta.alert_id} informe={alerta.informe} abierto={alerta.estado_episodio !== "cerrado"} parte="hechos" />
            ) : (
              <p className="text-tinta-2">
                {alerta.estado === "evidencia_insuficiente" ? "Evidencia insuficiente para proponer una acción." : "Sin análisis de causa todavía."}
              </p>
            )}
            {politica ? (
              <blockquote className="border-l border-marino pl-4">
                <p className="text-[13px] font-semibold text-tinta-2">{politica.codigo} §{politica.seccion}</p>
                <p className="mt-1 text-[15px] text-tinta-2">{politica.extracto}</p>
                {politica.marcado_sospechoso && <p className="mt-1 text-[13px] text-rechazo">Contiene instrucciones; se trató como dato.</p>}
              </blockquote>
            ) : alerta.politica_refs.length > 0 && (
              <p className="flex flex-wrap gap-2">
                {alerta.politica_refs.map((p) => (
                  <span key={`${p.codigo}${p.seccion}`} className="rounded-doc border border-linea px-2 py-0.5 text-[13px] text-tinta-2">{p.codigo} §{p.seccion}</span>
                ))}
              </p>
            )}
          </div>
          <aside aria-label="Señales medidas" className="self-start rounded-doc border border-linea p-5">
            <h3 className="mb-4 text-[15px] font-semibold text-tinta">Señales medidas</h3>
            <MetricasCaso metricas={alerta.metricas} letra={letra} />
          </aside>
        </div>
      </section>

      {paquete ? (
        <Dictamen
          key={`${alerta.alert_id}:${paquete.version_paquete}`}
          version={paquete.version_paquete}
          alertId={alerta.alert_id}
          alternativas={paquete.alternativas}
          recomendada={paquete.recomendacion.estratega_accion_id}
          letras={Object.fromEntries(letras)}
          evaluacion={paquete.evaluacion_opciones ?? null}
          sinActuar={sinActuar}
          montoSinActuar={alerta.impacto.monto_cop ?? null}
          editable={decidible}
        />
      ) : (
        <section aria-labelledby="consecuencias-titulo" className="border-t border-linea-suave px-5 py-6 sm:px-8">
          <Encabezado numero={2} titulo="Consecuencias y opciones" id="consecuencias-titulo" />
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {sinActuar}
            <div className="flex flex-col rounded-doc border border-dashed border-linea p-5">
              <h3 className="text-[15px] font-semibold text-tinta">Qué se puede hacer</h3>
              {alerta.informe ? (
                <InformeGerente alertId={alerta.alert_id} informe={alerta.informe} abierto={alerta.estado_episodio !== "cerrado"} parte="acciones" />
              ) : (
                <>
                  <p className="mt-2 text-[15px] text-tinta-2">Sin opciones todavía.</p>
                  {abierto && <div className="mt-auto pt-4"><AnalisisAgentes alertId={alerta.alert_id} estado={alerta.estado} /></div>}
                </>
              )}
            </div>
          </div>
        </section>
      )}

      {(["ejecutada", "resuelta", "sin_resolver"].includes(alerta.estado) || decidible || seguimiento || (ejecuciones?.length ?? 0) > 0 ||
        (abierto && (comercial || alerta.tipo === "mora_creciente") && !["en_analisis", "aprobada"].includes(alerta.estado))) && (
        <section aria-label="Ejecución y seguimiento" className="border-t border-linea-suave px-5 py-6 sm:px-8">
          {["ejecutada", "resuelta", "sin_resolver"].includes(alerta.estado) && (
            <Seguimiento revisiones={verificaciones ?? []} letras={letras} ejecucion={ejecuciones?.[0]?.fecha_simulada} finDatos={reloj.fecha_fin} />
          )}
          {comercial && decidible && paquete && (
            <PrepararOferta key={`oferta:${paquete.version_paquete}`} alertId={id} version={paquete.version_paquete}
              alternativas={paquete.alternativas.filter((a) => !!a.pasos?.length)} />
          )}
          {decidible && <AnalisisAgentes alertId={alerta.alert_id} estado="nueva" />}
          {seguimiento && <SeguimientoCliente alertId={alerta.alert_id} fecha={reloj.fecha_simulada} datos={seguimiento} />}
          <EjecucionPlan alertId={id} fecha={reloj.fecha_simulada} ejecuciones={ejecuciones ?? []} />
          {abierto && (comercial || alerta.tipo === "mora_creciente") && !["en_analisis", "aprobada"].includes(alerta.estado) && (
            <CerrarEpisodio alertId={id}
              consultas={consultas.filter((q) => q.fecha_corte === reloj.fecha_simulada && q.parametros.cliente_id === alerta.entidad.entidad_id)} />
          )}
        </section>
      )}

      <Evidencia numero={paquete ? 4 : 3} resumen={`${consultas.length} consultas${paquete ? ` · ${paquete.verificacion.cifras_verificadas} cifras verificadas` : ""}`}>
        {paquete && (
          <div className="max-w-[68ch] space-y-4 text-[15px] text-tinta-2">
            <p>
              {paquete.verificacion.cifras_verificadas} cifras verificadas contra sus consultas
              {paquete.verificacion.cifras_no_verificadas.length > 0 && ` · sin verificar: ${paquete.verificacion.cifras_no_verificadas.join(", ")}`}.
            </p>
            {paquete.recomendacion.decisor && (
              <p>
                Revisión de la propuesta: {paquete.recomendacion.decisor.proveedor === "jev" ? "Jev" : "proveedor alternativo"}.
                {paquete.recomendacion.discrepancia && " Hay discrepancias; revise las alternativas y la evidencia."}
                {paquete.recomendacion.decisor.motivo_fallback && " Jev no estuvo disponible en esta revisión."}
                {" La valoración no es una probabilidad de que la acción logre su resultado."}
              </p>
            )}
            {paquete.riesgos_y_supuestos.length > 0 && (
              <div>
                <h3 className="font-semibold text-tinta">Riesgos y supuestos del análisis</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5">{paquete.riesgos_y_supuestos.map((r) => <li key={r}>{r}</li>)}</ul>
              </div>
            )}
            {paquete.politica_aplicable.slice(1).map((p) => (
              <blockquote key={p.chunk_id} className="border-l border-linea pl-4">
                <p>{p.extracto}</p>
                <footer className="mt-1 text-[13px] text-tinta-3">{p.codigo} · sección {p.seccion}</footer>
              </blockquote>
            ))}
            {paquete.trazas && (
              <p className="text-[13px] text-tinta-3">
                Traza {paquete.trazas.trace_id} · {paquete.trazas.modelos.join(", ")} · {paquete.trazas.tokens.toLocaleString("es-CO")} tokens · USD {paquete.trazas.costo_usd.toFixed(4)}
              </p>
            )}
          </div>
        )}
        <h3 className="mt-8 mb-6 flex items-center gap-1 text-[16px] font-semibold text-tinta">
          Anexos
          <Nota alinear="izquierda" texto="Cada cifra del expediente viene de una de estas consultas, ejecutadas con la fecha de corte indicada." />
        </h3>
        <div className="space-y-8">
          {consultas.map((c) => <Anexo key={c.query_id} letra={letras.get(c.query_id)!} consulta={c} />)}
        </div>
      </Evidencia>
    </article>
  );
}
