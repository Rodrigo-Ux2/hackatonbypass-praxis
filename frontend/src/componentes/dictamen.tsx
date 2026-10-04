"use client";

import { useState, useTransition, type ReactNode } from "react";

import { decidir } from "@/app/acciones";
import { MarcaAnexo, Nota } from "@/componentes/etiquetas";
import type { components } from "@/lib/api-tipos";
import { formatoPesos, MOTIVOS_RECHAZO } from "@/lib/formato";

type Alternativa = components["schemas"]["Alternativa"];
type EvaluacionOpciones = components["schemas"]["EvaluacionOpciones"];

const MOTIVO_MINIMO = 10;

type CategoriaRechazo = keyof typeof MOTIVOS_RECHAZO;

function Medidor({ nombre, valor, tono }: { nombre: string; valor: number; tono: "exito" | "rechazo" }) {
  const porcentaje = Math.round(valor * 100);
  return (
    <div>
      <p className="flex justify-between text-[14px] text-tinta-2">
        <span>{nombre}</span>
        <span className="cifra font-semibold text-tinta">{porcentaje}%</span>
      </p>
      <div className="mt-1 h-2 bg-linea-suave" aria-hidden>
        <div className={`h-full ${tono === "exito" ? "bg-exito" : "bg-rechazo"}`} style={{ width: `${porcentaje}%` }} />
      </div>
    </div>
  );
}

/** Consecuencia de aprobar la opción elegida: impacto esperado, juicio del evaluador, pasos, riesgos y consecuencias. */
function SiApruebas({ alt, juicio, proveedor, montoSinActuar, letras }: {
  alt: Alternativa;
  juicio: EvaluacionOpciones["opciones"][number] | undefined;
  proveedor: string | undefined;
  montoSinActuar: number | null;
  letras: Record<string, string>;
}) {
  const esperado = alt.impacto_esperado.monto_cop ?? null;
  const escala = Math.max(esperado ?? 0, montoSinActuar ?? 0) || 1;
  return (
    <div key={alt.accion_id} className="aparecer flex h-full flex-col rounded-doc border border-exito/25 bg-exito-suave p-5">
      <h3 className="flex items-center gap-2 text-[15px] font-semibold text-exito">
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">
          <path d="m5 10.5 3.2 3L15 6.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        Si apruebas
        <Nota className="ml-auto" alinear="derecha" texto={`Escenario condicional, no resultado garantizado.${alt.impacto_esperado.supuestos?.length ? ` Supuestos: ${alt.impacto_esperado.supuestos.join(" ")}` : ""} Responsable: ${alt.responsable}; autorizada por ${alt.permitida_por}.`} />
      </h3>
      <p className="mt-1 text-[15px] font-semibold text-tinta">{alt.descripcion}</p>
      {esperado == null ? (
        <p className="mt-3 flex items-center gap-1 font-display text-[22px] font-semibold text-tinta">
          No cuantificado
          <Nota texto="La opción no trae un monto esperado; decida por pasos y riesgos." />
        </p>
      ) : (
        <p className="mt-3">
          <span className="cifra block font-display text-[28px] leading-tight font-semibold tracking-[-0.02em] text-exito">
            {formatoPesos(esperado)}
          </span>
          <span className="text-[15px] text-tinta-2">
            esperado{alt.impacto_esperado.horizonte_dias ? ` · ${alt.impacto_esperado.horizonte_dias} días` : ""}
            {alt.impacto_esperado.query_ids.map((q) => <MarcaAnexo key={q} letra={letras[q]} />)}
          </span>
        </p>
      )}

      {esperado != null && montoSinActuar != null && (
        <div className="mt-4 space-y-1.5" role="img"
          aria-label={`En juego sin actuar ${formatoPesos(montoSinActuar)}; impacto esperado de la opción ${formatoPesos(esperado)}.`}>
          <div className="flex items-center gap-2">
            <span className="w-20 shrink-0 text-[12px] text-tinta-3">Sin actuar</span>
            <span className="h-2.5 flex-1"><span className="block h-full bg-rechazo" style={{ width: `${(montoSinActuar / escala) * 100}%` }} /></span>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-20 shrink-0 text-[12px] text-tinta-3">Esperado</span>
            <span className="h-2.5 flex-1"><span className="block h-full bg-exito" style={{ width: `${(esperado / escala) * 100}%` }} /></span>
          </div>
        </div>
      )}

      {juicio && (
        <div className="mt-4 space-y-2.5">
          <Medidor nombre="Éxito" valor={juicio.probabilidad_exito} tono="exito" />
          <Medidor nombre="Riesgo material" valor={juicio.probabilidad_riesgo} tono="rechazo" />
          <p className="flex items-center gap-1 text-[13px] text-tinta-3">
            {proveedor === "jev" ? "JEV" : "Evaluador de respaldo"}
            <Nota texto="Probabilidades no calibradas con resultados de la empresa." />
          </p>
        </div>
      )}

      {Object.keys(alt.consecuencias ?? {}).length > 0 && (
        <dl className="mt-4 space-y-1.5 text-[14px]">
          {Object.entries(alt.consecuencias ?? {}).map(([clave, texto]) => (
            <div key={clave}>
              <dt className="font-semibold text-tinta first-letter:uppercase">{clave}</dt>
              <dd className="text-tinta-2">{texto}</dd>
            </div>
          ))}
        </dl>
      )}

      {(alt.pasos ?? []).length > 0 && (
        <div className="mt-4">
          <p className="text-[14px] font-semibold text-tinta">Pasos</p>
          <ol className="mt-1.5 space-y-1.5 text-[14px] text-tinta-2">
            {(alt.pasos ?? []).map((paso, i) => (
              <li key={paso.paso_id} className="flex gap-2">
                <span className="cifra grid size-5 shrink-0 place-items-center rounded-doc bg-papel text-[12px] font-semibold text-tinta">{i + 1}</span>
                <span><span className="font-semibold text-tinta">{paso.responsable}:</span> {paso.descripcion}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      {(alt.riesgos.length > 0 || (alt.restricciones ?? []).length > 0) && (
        <div className="mt-4">
          <p className="text-[14px] font-semibold text-tinta">Riesgos</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[14px] text-tinta-2">
            {alt.riesgos.map((r) => <li key={r}>{r}</li>)}
            {(alt.restricciones ?? []).map((r) => <li key={r}>{r}</li>)}
          </ul>
        </div>
      )}

      <div className="mt-auto pt-4 text-[13px] text-tinta-3">
        {typeof alt.parametros?.nota === "string" && <p>Indicaciones guardadas: {alt.parametros.nota || "sin indicaciones adicionales"}</p>}
        {typeof alt.parametros?.plazo_dias === "number" && <p>Plazo guardado: {alt.parametros.plazo_dias} días</p>}
        {alt.parametros?.oferta != null && (
          <pre className="mt-2 overflow-x-auto rounded-doc bg-papel p-2 text-[12px] whitespace-pre-wrap text-tinta-2">
            Oferta guardada: {JSON.stringify(alt.parametros.oferta, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
}

/**
 * Opciones, consecuencias y dictamen. El humano compara no actuar con cada opción y, si el caso está abierto,
 * aprueba una alternativa, la edita o rechaza con motivo obligatorio.
 */
export function Dictamen({
  alertId,
  alternativas,
  recomendada,
  letras,
  version,
  evaluacion = null,
  sinActuar,
  montoSinActuar,
  editable,
}: {
  alertId: string;
  alternativas: Alternativa[];
  recomendada: string;
  letras: Record<string, string>;
  version: number;
  evaluacion?: EvaluacionOpciones | null;
  sinActuar: ReactNode;
  montoSinActuar: number | null;
  editable: boolean;
}) {
  const [accion, setAccion] = useState(recomendada);
  const [rechazando, setRechazando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [categoria, setCategoria] = useState<CategoriaRechazo | "">("");
  const [error, setError] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const [nota, setNota] = useState("");
  const [plazo, setPlazo] = useState(2);
  const [pendiente, iniciar] = useTransition();
  // ponytail: usuario fijo hasta que Plataforma agregue roles; la API ya exige usuario y rol.
  const firmante = { usuario: "cfo", rol: "gerencia" };
  const elegida = alternativas.find((a) => a.accion_id === accion) ?? alternativas[0];

  const enviar = (decision: "aprobar" | "rechazar" | "editar") =>
    iniciar(async () => {
      const resultado = await decidir(
        alertId,
        decision === "rechazar"
          ? { decision, motivo: motivo.trim(), motivo_categoria: categoria || null, version_paquete: version, ...firmante }
          : { decision, accion_id: accion, version_paquete: version, ...firmante,
              ...(decision === "editar" ? { parametros: {
                ...elegida.parametros, nota, plazo_dias: plazo,
              } } : {}),
            },
      );
      setError(resultado.ok ? null : resultado.mensaje);
      if (resultado.ok) setEditando(false);
    });

  const motivoValido = motivo.trim().length >= MOTIVO_MINIMO && categoria !== "";
  const abrirTrazabilidad = () => {
    const evidencia = document.getElementById("evidencia");
    if (evidencia instanceof HTMLDetailsElement) evidencia.open = true;
    evidencia?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <>
      <section aria-labelledby="opciones-titulo" className="border-t border-linea-suave px-5 py-6 sm:px-8">
        <h2 id="opciones-titulo" className="flex items-center gap-3 text-[18px] font-semibold text-tinta">
          <span aria-hidden className="cifra grid size-7 place-items-center rounded-doc bg-marino-suave text-[14px] text-marino">2</span>
          Elige una opción
          {editable && <span className="rounded-doc border border-linea px-1.5 text-[12px] font-normal text-tinta-3">v{version}</span>}
        </h2>
        {!editable && <p className="mt-1 text-[14px] text-tinta-2">Solo consulta: el expediente no está abierto a decisión.</p>}
        <fieldset className="mt-4" disabled={pendiente}>
          <legend className="sr-only">Opción a comparar{editable ? " y ejecutar en borrador" : ""}</legend>
          <div className={`grid gap-2.5 ${alternativas.length > 1 ? "sm:grid-cols-2" : ""} ${alternativas.length > 2 ? "xl:grid-cols-3" : ""}`}>
            {alternativas.map((alt) => {
              const juicio = evaluacion?.opciones.find((o) => o.accion_id === alt.accion_id);
              return (
                <label
                  key={alt.accion_id}
                  className="flex cursor-pointer gap-3 rounded-doc border border-linea bg-papel p-4 transition-[border-color,box-shadow] duration-150 ease-[var(--ease-salida)] hover:border-tinta-3 has-[:checked]:border-primary has-[:checked]:shadow-[0_0_0_1px_var(--primary)] has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-marino"
                >
                  <input
                    type="radio"
                    name="accion"
                    value={alt.accion_id}
                    checked={accion === alt.accion_id}
                    onChange={() => { setAccion(alt.accion_id); setEditando(false); }}
                    className="mt-1 size-4 shrink-0 accent-[var(--marino)] focus-visible:outline-none"
                  />
                  <span className="min-w-0">
                    {alt.accion_id === recomendada && (
                      <span className="mb-1.5 inline-flex items-center gap-1 rounded-doc bg-marino-suave px-1.5 py-px text-[12px] font-semibold text-marino">
                        <svg aria-hidden width="12" height="12" viewBox="0 0 20 20" fill="currentColor"><path d="m10 2 2.4 5.2 5.6.6-4.2 3.8 1.2 5.6L10 14.4l-5 2.8 1.2-5.6L2 7.8l5.6-.6z" /></svg>
                        Recomendada
                      </span>
                    )}
                    <span className="block text-[15px] leading-snug font-semibold text-tinta">{alt.descripcion}</span>
                    <span className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[13px] text-tinta-2">
                      <span className="cifra font-semibold text-tinta">{formatoPesos(alt.impacto_esperado.monto_cop)}</span>
                      {juicio && <span>éxito {Math.round(juicio.probabilidad_exito * 100)}% · riesgo {Math.round(juicio.probabilidad_riesgo * 100)}%</span>}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </fieldset>
      </section>

      <section aria-labelledby="consecuencias-titulo" className="border-t border-linea-suave px-5 py-6 sm:px-8">
        <h2 id="consecuencias-titulo" className="flex items-center gap-3 text-[18px] font-semibold text-tinta">
          <span aria-hidden className="cifra grid size-7 place-items-center rounded-doc bg-marino-suave text-[14px] text-marino">3</span>
          Consecuencias
        </h2>
        <div aria-live="polite" className="mt-4 grid gap-4 md:grid-cols-2">
          {sinActuar}
          <SiApruebas alt={elegida} juicio={evaluacion?.opciones.find((o) => o.accion_id === elegida.accion_id)}
            proveedor={evaluacion?.proveedor} montoSinActuar={montoSinActuar} letras={letras} />
        </div>
      </section>

      {editable && (
        <section aria-label="Dictamen" className="sticky bottom-0 z-10 border-t border-linea bg-papel/95 px-5 py-4 backdrop-blur-sm sm:px-8 lg:rounded-b-doc">
          {editando && (
            <div className="mb-4 space-y-3">
              <p className="text-[14px] text-tinta-2">Guardar crea la versión {version + 1}.</p>
              <label className="block text-[15px] font-semibold">Indicaciones para el responsable
                <textarea value={nota} maxLength={1000} onChange={(e) => setNota(e.target.value)}
                  className="mt-1 block w-full rounded-doc border border-linea p-2 font-normal" rows={3} />
              </label>
              <label className="block text-[15px] font-semibold">Plazo de seguimiento en días
                <input type="number" min={1} max={30} value={plazo} onChange={(e) => setPlazo(Number(e.target.value))}
                  className="ml-3 w-20 rounded-doc border border-linea p-2 font-normal" />
              </label>
              <div className="flex flex-wrap gap-2">
                <button type="button" disabled={pendiente || !Number.isInteger(plazo) || plazo < 1 || plazo > 30}
                  onClick={() => enviar("editar")} className="min-h-11 rounded-doc bg-marino px-5 font-semibold text-papel hover:bg-marino-2 disabled:opacity-60">
                  {pendiente ? "Guardando…" : "Guardar nueva versión"}
                </button>
                <button type="button" onClick={() => setEditando(false)} className="min-h-11 rounded-doc px-4 text-tinta-2 hover:bg-escritorio">Cancelar edición</button>
              </div>
            </div>
          )}

          {rechazando && (
            <div className="mb-4">
              <label htmlFor="categoria-rechazo" className="block text-[15px] font-semibold">¿Por qué se rechaza?</label>
              <select id="categoria-rechazo" value={categoria} onChange={(e) => setCategoria(e.target.value as CategoriaRechazo | "")}
                className="mt-2 mb-3 w-full max-w-[65ch] rounded-doc border border-linea bg-papel px-3 py-2 text-[16px] focus-visible:border-marino">
                <option value="" disabled>Elija una opción</option>
                {Object.entries(MOTIVOS_RECHAZO).map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
              </select>
              <label htmlFor="motivo" className="block text-[15px] font-semibold">Explique el motivo</label>
              <p id="motivo-ayuda" className="text-[14px] text-tinta-3">Los agentes lo tendrán en cuenta en casos parecidos.</p>
              <textarea
                id="motivo"
                rows={3}
                value={motivo}
                onChange={(e) => setMotivo(e.target.value)}
                aria-describedby="motivo-ayuda"
                aria-invalid={motivo.length > 0 && !motivoValido}
                className="mt-2 w-full max-w-[65ch] rounded-doc border border-linea bg-papel px-3 py-2 text-[16px] focus-visible:border-marino"
              />
              {motivo.length > 0 && motivo.trim().length < MOTIVO_MINIMO && (
                <p className="text-[14px] text-rechazo">Escriba al menos una frase ({MOTIVO_MINIMO} caracteres).</p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2.5">
            {!rechazando ? (
              <>
                <button
                  type="button"
                  disabled={editando || pendiente}
                  onClick={() => enviar("aprobar")}
                  className="min-h-11 rounded-doc bg-marino px-6 text-[16px] font-semibold text-papel transition-[background-color,transform] duration-150 ease-[var(--ease-salida)] hover:bg-marino-2 active:scale-[0.98] disabled:opacity-60"
                >
                  {pendiente ? "Registrando…" : "Aprobar borrador"}
                </button>
                <Nota alinear="izquierda" texto="Aprobar genera los borradores del plan y no concede excepciones de otras autoridades." />
                {(elegida.pasos?.length ?? 0) > 0 && !editando && (
                  <button type="button" onClick={() => {
                    const p = elegida.parametros;
                    setNota(typeof p?.nota === "string" ? p.nota : "");
                    setPlazo(typeof p?.plazo_dias === "number" ? p.plazo_dias : 2);
                    setEditando(true);
                  }} className="min-h-11 rounded-doc border border-linea px-5 text-[16px] text-tinta hover:border-tinta-3">
                    Editar
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => { setRechazando(true); setEditando(false); }}
                  className="min-h-11 rounded-doc border border-rechazo/40 px-5 text-[16px] text-rechazo hover:border-rechazo hover:bg-rechazo-suave"
                >
                  Rechazar
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  disabled={!motivoValido || pendiente}
                  onClick={() => enviar("rechazar")}
                  className="min-h-11 rounded-doc bg-rechazo px-6 text-[16px] font-semibold text-papel active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {pendiente ? "Registrando…" : "Confirmar rechazo"}
                </button>
                <button type="button" onClick={() => setRechazando(false)} className="min-h-11 rounded-doc px-4 text-[16px] text-tinta-2 hover:bg-escritorio">
                  Volver
                </button>
              </>
            )}
            <button type="button" onClick={abrirTrazabilidad} className="min-h-11 px-2 text-[15px] text-tinta underline sm:ml-auto">
              Ver trazabilidad
            </button>
          </div>
          {error && <p role="alert" className="mt-2 text-[15px] text-rechazo">{error}</p>}
        </section>
      )}
    </>
  );
}
