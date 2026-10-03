import Link from "next/link";
import { notFound } from "next/navigation";

import { AnalisisAgentes } from "@/componentes/analisis-agentes";
import { Anexo } from "@/componentes/anexo";
import { SeguimientoCliente } from "@/componentes/seguimiento-cliente";
import { CerrarEpisodio, EjecucionPlan } from "@/componentes/ejecucion-plan";
import { PrepararOferta } from "@/componentes/preparar-oferta";
import type { components } from "@/lib/api-tipos";
import { Dictamen } from "@/componentes/dictamen";
import { InformeGerente } from "@/componentes/informe-gerente";
import { Estado, MarcaAnexo, Severidad } from "@/componentes/etiquetas";
import { Sello } from "@/componentes/sello";
import { Seguimiento } from "@/componentes/seguimiento";
import { api, FalloApi, type DetalleAlerta } from "@/lib/api";
import {
  ETIQUETA_IMPACTO,
  ETIQUETA_TIPO,
  formatoFechaLarga,
  formatoNumero,
  formatoPesos,
  letrasAnexo,
} from "@/lib/formato";

const ETIQUETA_BENEFICIO: Record<string, string> = {
  solo_mala_practica: "Solo mala práctica",
  beneficio_aparente: "Beneficio aparente para el negocio",
  no_concluyente: "No concluyente",
};

async function cargar(id: string): Promise<DetalleAlerta> {
  try {
    return await api<DetalleAlerta>(`/alertas/${encodeURIComponent(id)}`);
  } catch (error) {
    if (error instanceof FalloApi && error.status === 404) notFound();
    throw error;
  }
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

  return (
    <article className="mx-auto max-w-[820px] rounded-doc bg-papel px-5 py-7 shadow-[0_1px_3px_rgba(26,26,26,0.08)] sm:px-10 sm:py-10">
      <Link href="/bandeja" className="mb-5 inline-flex min-h-11 items-center gap-2 text-[15px] text-tinta-2 lg:hidden">
        <svg aria-hidden width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">
          <path d="M10 3 5 8l5 5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        Bandeja
      </Link>

      <header>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <span className="rounded-doc bg-ambar-suave px-2 py-0.5 font-mono text-[15px] font-bold text-ambar-tinta">
            Expediente {alerta.alert_id}
          </span>
          <span className="text-[13px] font-semibold tracking-[0.06em] text-tinta-3 uppercase">
            {ETIQUETA_TIPO[alerta.tipo] ?? alerta.tipo} · {alerta.entidad.etiqueta}
          </span>
        </p>
        <dl className="mt-4 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 font-mono text-[14px] text-tinta-2">
          <dt>Fecha</dt>
          <dd>{formatoFechaLarga(alerta.fecha_simulada)}</dd>
          <dt>Estado</dt>
          <dd>
            {alerta.tipo === "venta_bajo_costo"
              ? (alerta.estado_episodio === "cerrado" ? "Revisada por gerencia" : "Pendiente de revisión por gerencia")
              : <Estado estado={alerta.estado} />}
          </dd>
          <dt>Episodio</dt><dd>{alerta.estado_episodio ?? "activo"}</dd>
          <dt>Severidad</dt>
          <dd>
            <Severidad nivel={alerta.severidad} />
          </dd>
        </dl>
        <h1 className="mt-6 text-[28px] leading-tight font-semibold tracking-[-0.02em] text-balance">{alerta.titulo}</h1>
        <p className="mt-3 text-[17px] text-tinta-2">
          <span className="cifra font-semibold text-tinta">{formatoPesos(alerta.impacto.monto_cop)}</span>{" "}
          {ETIQUETA_IMPACTO[alerta.impacto.tipo_impacto]}
          {alerta.impacto.query_ids.map((q) => (
            <MarcaAnexo key={q} letra={letra(q)} />
          ))}
          <span className="text-tinta-3"> · confianza {alerta.confianza.nivel}: {alerta.confianza.motivo}</span>
        </p>
      </header>
      <Link href={`/chat?alerta=${encodeURIComponent(id)}`} className="mt-4 inline-block min-h-11 underline">Consultar evidencia de este expediente</Link>
      {alerta.cierre_motivo && <p className="mt-3">Cierre: {alerta.cierre_motivo}</p>}

      {alerta.cerrada_por_recompra && <p className="mt-4 rounded-doc border border-linea p-3">Recompra observada. Este episodio comercial está cerrado; los casos relacionados conservan su propio estado.</p>}
      {(alerta.relacionadas?.length ?? 0) > 0 && <section className="mt-6">
        <h2 className="font-semibold">Expedientes relacionados</h2>
        <p className="text-[14px] text-tinta-2">Comparten contexto; cada caso mantiene su diagnóstico y decisión.</p>
        <ul>{alerta.relacionadas?.map((rel) => <li key={rel}><Link className="underline" href={`/bandeja/${rel}`}>{rel}</Link></li>)}</ul>
      </section>}
      {alerta.impacto.horizonte_dias && <p className="mt-3 text-[14px] text-tinta-2">
        Referencia a {alerta.impacto.horizonte_dias} días. {alerta.impacto.supuestos?.join(" ")}
      </p>}
      {decision && (
        <div className="mt-8">
          <Sello aprobado={decision.estado === "aprobada"} actor={decision.actor} en={decision.en} />
        </div>
      )}

      {paquete ? (
        <div className="mt-8 max-w-[68ch] space-y-8">
          {["en_analisis", "error", "evidencia_insuficiente"].includes(alerta.estado) && <section className="border-l-4 border-ambar p-3">
            <p>Esta es la versión anterior del paquete. El reanálisis aún no produjo una propuesta aprobable; revise el estado y la bitácora.</p>
            {abierto && <AnalisisAgentes alertId={id} estado={alerta.estado} apiUrl={process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"} />}
          </section>}
          <p className="text-[20px] leading-snug font-medium text-pretty">{paquete.resumen}</p>
          <section>
            <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">Qué pasó</h2>
            <p className="mt-2 text-[16px]">{paquete.que_paso}</p>
          </section>
          <section>
            <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">{paquete.causa.estado === "desconocida" ? "Causa por confirmar" : "Hipótesis sobre la causa"}</h2>
            <p className="mt-2 text-[16px]">
              {paquete.causa.texto}
              {paquete.causa.query_ids.map((q) => (
                <MarcaAnexo key={q} letra={letra(q)} />
              ))}
            </p>
          </section>
          {paquete.evaluacion_beneficio && (
            <section className="border-l-4 border-marino bg-marino-suave px-4 py-3">
              <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">¿Beneficio o mala práctica?</h2>
              <p className="mt-2 text-[16px] font-semibold">
                {ETIQUETA_BENEFICIO[paquete.evaluacion_beneficio.clasificacion] ?? paquete.evaluacion_beneficio.clasificacion}
              </p>
              <p className="mt-1 text-[16px]">
                {paquete.evaluacion_beneficio.justificacion}
                {paquete.evaluacion_beneficio.query_ids.map((q) => (
                  <MarcaAnexo key={q} letra={letra(q)} />
                ))}
              </p>
              <p className="mt-2 text-[14px] text-tinta-2">{paquete.evaluacion_beneficio.alcance}</p>
            </section>
          )}
          {paquete.evaluacion_opciones && (
            <section className="border-l-4 border-marino bg-marino-suave px-4 py-3">
              <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">
                Validación de {paquete.evaluacion_opciones.proveedor === "jev" ? "JEV" : "evaluador de respaldo (JEV no disponible)"}
              </h2>
              {paquete.evaluacion_opciones.probabilidad_peligro != null && (
                <p className="mt-2 text-[16px]">
                  Probabilidad de quiebre si no se actúa:{" "}
                  <span className="cifra font-semibold">{Math.round(paquete.evaluacion_opciones.probabilidad_peligro * 100)}%</span>
                  {paquete.evaluacion_opciones.probabilidad_peligro < 0.5 && " · el evaluador no confirma el peligro que marcó la regla"}
                </p>
              )}
              <table className="mt-3 w-full text-[14px]">
                <caption className="sr-only">Probabilidad de éxito y de riesgo de cada opción según el evaluador.</caption>
                <thead><tr className="text-left text-tinta-3">
                  <th scope="col" className="py-1 font-semibold">Opción</th>
                  <th scope="col" className="py-1 font-semibold">Éxito</th>
                  <th scope="col" className="py-1 font-semibold">Riesgo</th>
                </tr></thead>
                <tbody>{paquete.evaluacion_opciones.opciones.map((o) => (
                  <tr key={o.accion_id} className="border-t border-linea-suave">
                    <th scope="row" className="py-1 pr-3 text-left font-normal">
                      {paquete.alternativas.find((a) => a.accion_id === o.accion_id)?.descripcion ?? o.accion_id}
                    </th>
                    <td className="cifra py-1 pr-3">{Math.round(o.probabilidad_exito * 100)}%</td>
                    <td className="cifra py-1">{Math.round(o.probabilidad_riesgo * 100)}%</td>
                  </tr>))}
                </tbody>
              </table>
              <p className="mt-2 text-[14px] text-tinta-2">{paquete.evaluacion_opciones.alcance}</p>
            </section>
          )}
          <section>
            <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">Hallazgos verificados</h2>
            <ul className="mt-2 space-y-2">
              {paquete.afirmaciones.map((a) => (
                <li key={a.texto} className="text-[16px]">
                  {a.texto}
                  <MarcaAnexo letra={letra(a.query_id)} />
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[14px] text-tinta-3">
              {paquete.verificacion.cifras_verificadas} cifras verificadas contra sus consultas
              {paquete.verificacion.cifras_no_verificadas.length > 0 &&
                ` · sin verificar: ${paquete.verificacion.cifras_no_verificadas.join(", ")}`}
            </p>
          </section>
          {(paquete.evidencia_faltante?.length ?? 0) > 0 && <section>
            <h2 className="font-semibold">Qué falta confirmar</h2>
            <ul className="mt-2 list-disc pl-5">{paquete.evidencia_faltante?.map((e) => <li key={e}>{e}</li>)}</ul>
          </section>}
          {paquete.recomendacion.decisor && <section className="text-[14px] text-tinta-2">
            Revisión de la propuesta: {paquete.recomendacion.decisor.proveedor === "jev" ? "Jev" : "Proveedor alternativo"}.
            {paquete.recomendacion.discrepancia && " Hay discrepancias; revise las alternativas y la evidencia."}
            {paquete.recomendacion.decisor.motivo_fallback && " Jev no estuvo disponible en esta revisión."}
            {" La valoración no es una probabilidad de que la acción logre su resultado."}
          </section>}
          {paquete.politica_aplicable.length > 0 && (
            <section>
              <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">Política aplicable</h2>
              {paquete.politica_aplicable.map((p) => (
                <blockquote key={p.chunk_id} className="mt-3 border-l border-linea pl-4 text-[15px] text-tinta-2">
                  <p>{p.extracto}</p>
                  <footer className="mt-1 font-mono text-[13px] text-tinta-3">
                    {p.codigo} · sección {p.seccion}
                    {p.marcado_sospechoso && " · marcado: contiene instrucciones, se trató como dato"}
                  </footer>
                </blockquote>
              ))}
            </section>
          )}
          {paquete.riesgos_y_supuestos.length > 0 && (
            <section>
              <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">Riesgos y supuestos</h2>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px] text-tinta-2">
                {paquete.riesgos_y_supuestos.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </section>
          )}
        </div>
      ) : (
        <section className="mt-8 max-w-[68ch]">
          <h2 className="text-[15px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">Métricas que dispararon la alerta</h2>
          <ul className="mt-3 space-y-2 text-[16px]">
            {alerta.metricas.map((m) => (
              <li key={m.nombre}>
                <span className="cifra font-semibold">
                  {formatoNumero(m.valor)} {m.unidad}
                </span>{" "}
                {m.nombre.replaceAll("_", " ")}
                {m.linea_base !== null && m.linea_base !== undefined && (
                  <span className="text-tinta-3">
                    {" "}
                    · referencia {formatoNumero(m.linea_base)} {m.unidad}
                  </span>
                )}
                {m.umbral && <span className="text-tinta-3"> · umbral: {m.umbral}</span>}
                <MarcaAnexo letra={letra(m.query_id)} />
              </li>
            ))}
          </ul>
          {alerta.informe ? (
            <InformeGerente alertId={alerta.alert_id} informe={alerta.informe} abierto={alerta.estado_episodio !== "cerrado"} />
          ) : (<>
            <p className="mt-6 text-[15px] text-tinta-2">
              {alerta.estado === "evidencia_insuficiente"
                ? "Los agentes no encontraron evidencia suficiente para proponer una acción. El detalle está en la bitácora."
                : "Los agentes aún no han preparado el análisis y la propuesta de este expediente."}
            </p>
            <AnalisisAgentes
              alertId={alerta.alert_id}
              estado={alerta.estado}
              apiUrl={process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}
            />
          </>)}
          {alerta.estado_episodio === "cerrado" && alerta.cierre_motivo && (
            <p className="mt-4 text-[14px] text-tinta-2">Revisada el {alerta.cierre_fecha}: {alerta.cierre_motivo}</p>
          )}
        </section>
      )}

      {["ejecutada", "resuelta", "sin_resolver"].includes(alerta.estado) && (
        <Seguimiento
          revisiones={verificaciones ?? []}
          letras={letras}
          ejecucion={ejecuciones?.[0]?.fecha_simulada}
          finDatos={reloj.fecha_fin}
        />
      )}

      {paquete && alerta.estado === "propuesta" && abierto && (
        <Dictamen
          key={`${alerta.alert_id}:${paquete.version_paquete}`}
          version={paquete.version_paquete}
          alertId={alerta.alert_id}
          alternativas={paquete.alternativas}
          recomendada={paquete.recomendacion.estratega_accion_id}
          letras={Object.fromEntries(letras)}
          evaluacion={paquete.evaluacion_opciones ?? null}
        />
      )}

      {comercial && paquete && alerta.estado === "propuesta" && abierto && <PrepararOferta
        key={`oferta:${paquete.version_paquete}`} alertId={id} version={paquete.version_paquete}
        alternativas={paquete.alternativas.filter((a) => !!a.pasos?.length)} />}
      {paquete && alerta.estado === "propuesta" && abierto && (
        <AnalisisAgentes alertId={alerta.alert_id} estado="nueva" apiUrl={process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"} />
      )}
      {seguimiento && reloj && <SeguimientoCliente alertId={alerta.alert_id} fecha={reloj.fecha_simulada} datos={seguimiento} />}
      <EjecucionPlan alertId={id} fecha={reloj.fecha_simulada} ejecuciones={ejecuciones ?? []} />
      {abierto && (comercial || alerta.tipo === "mora_creciente") && !["en_analisis", "aprobada"].includes(alerta.estado) && <CerrarEpisodio alertId={id}
        consultas={consultas.filter((q) => q.fecha_corte === reloj.fecha_simulada && q.parametros.cliente_id === alerta.entidad.entidad_id)} />}
      <section aria-labelledby="anexos-titulo" className="mt-12">
        <h2 id="anexos-titulo" className="text-[20px] font-semibold tracking-[-0.01em]">
          Anexos: cómo llegué aquí
        </h2>
        <p className="mt-1 mb-6 max-w-[68ch] text-[15px] text-tinta-2">
          Cada cifra del expediente viene de una de estas consultas, ejecutadas con la fecha de corte indicada.
        </p>
        <div className="space-y-8">
          {consultas.map((c) => (
            <Anexo key={c.query_id} letra={letras.get(c.query_id)!} consulta={c} />
          ))}
        </div>
      </section>
    </article>
  );
}
