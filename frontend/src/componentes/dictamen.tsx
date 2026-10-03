"use client";

import { useState, useTransition } from "react";

import { decidir } from "@/app/acciones";
import type { components } from "@/lib/api-tipos";
import { formatoPesos } from "@/lib/formato";

type Alternativa = components["schemas"]["Alternativa"];
type EvaluacionOpciones = components["schemas"]["EvaluacionOpciones"];

const MOTIVO_MINIMO = 10;

/** Dictamen: el humano elige una alternativa y la aprueba, o rechaza con motivo obligatorio. */
export function Dictamen({
  alertId,
  alternativas,
  recomendada,
  letras,
  version,
  evaluacion = null,
}: {
  alertId: string;
  alternativas: Alternativa[];
  recomendada: string;
  letras: Record<string, string>;
  version: number;
  evaluacion?: EvaluacionOpciones | null;
}) {
  const [accion, setAccion] = useState(recomendada);
  const [rechazando, setRechazando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const [nota, setNota] = useState("");
  const [plazo, setPlazo] = useState(2);
  const [pendiente, iniciar] = useTransition();
  // ponytail: usuario fijo hasta que Plataforma agregue roles; la API ya exige usuario y rol.
  const firmante = { usuario: "cfo.demo", rol: "gerencia" };

  const enviar = (decision: "aprobar" | "rechazar" | "editar") =>
    iniciar(async () => {
      const resultado = await decidir(
        alertId,
        decision === "rechazar"
          ? { decision, motivo: motivo.trim(), version_paquete: version, ...firmante }
          : { decision, accion_id: accion, version_paquete: version, ...firmante,
              ...(decision === "editar" ? { parametros: {
                ...alternativas.find((a) => a.accion_id === accion)?.parametros, nota, plazo_dias: plazo,
              } } : {}),
            },
      );
      setError(resultado.ok ? null : resultado.mensaje);
      if (resultado.ok) setEditando(false);
    });

  const motivoValido = motivo.trim().length >= MOTIVO_MINIMO;

  return (
    <section aria-labelledby="dictamen-titulo" className="mt-10 border-t-2 border-tinta pt-6">
      <h2 id="dictamen-titulo" className="text-[20px] font-semibold tracking-[-0.01em]">
        Dictamen · versión {version}
      </h2>
      <p className="mt-2 text-sm text-tinta-2">CFO simulado. La aprobación solo habilita artefactos sandbox y no concede excepciones de otras autoridades.</p>
      <fieldset className="mt-4" disabled={pendiente}>
        <legend className="text-[15px] text-tinta-2">Acción a ejecutar en borrador</legend>
        <div className="mt-3 divide-y divide-linea-suave border-y border-linea-suave">
          {alternativas.map((alt) => (
            <label
              key={alt.accion_id}
              className="grid cursor-pointer grid-cols-[auto_1fr] gap-x-4 gap-y-1 py-4 has-[:checked]:bg-marino-suave/60 sm:grid-cols-[auto_1fr_auto]"
            >
              <input
                type="radio"
                name="accion"
                value={alt.accion_id}
                checked={accion === alt.accion_id}
                onChange={() => { setAccion(alt.accion_id); setEditando(false); }}
                className="mt-1 size-4 accent-[var(--marino)]"
              />
              <span>
                <span className="block text-[16px] text-tinta">
                  {alt.descripcion}
                  {alt.accion_id === recomendada && (
                    <span className="ml-2 font-mono text-[12px] font-bold text-marino uppercase">Recomendada</span>
                  )}
                </span>
                <span className="mt-1 block text-[14px] text-tinta-3">
                  {alt.responsable} · {alt.permitida_por}
                </span>
                {(() => {
                  const juicio = evaluacion?.opciones.find((o) => o.accion_id === alt.accion_id);
                  return juicio && (
                    <span className="mt-1 block text-[14px] font-semibold text-tinta">
                      {evaluacion?.proveedor === "jev" ? "JEV" : "Evaluador de respaldo"}: éxito {Math.round(juicio.probabilidad_exito * 100)}%
                      {" "}· riesgo {Math.round(juicio.probabilidad_riesgo * 100)}%
                    </span>
                  );
                })()}
                <span className="mt-2 block text-[14px] text-tinta-2">
                  {(alt.pasos ?? []).map((paso) => (
                    <span key={paso.paso_id} className="block">{paso.responsable}: {paso.descripcion}</span>
                  ))}
                  {(alt.restricciones ?? []).map((r) => <span className="block" key={r}>{r}</span>)}
                  {alt.riesgos.map((r) => <span className="block" key={r}>Riesgo: {r}</span>)}
                  {Object.entries(alt.consecuencias ?? {}).map(([k, v]) => <span className="block" key={k}>{k}: {v}</span>)}
                  {typeof alt.parametros?.nota === "string" && <span className="block">Indicaciones guardadas: {alt.parametros.nota || "Sin indicaciones adicionales"}</span>}
                  {typeof alt.parametros?.plazo_dias === "number" && <span className="block">Plazo guardado: {alt.parametros.plazo_dias} días</span>}
                  {alt.parametros?.oferta != null && <span className="mt-2 block whitespace-pre-wrap font-mono text-xs">Oferta guardada: {JSON.stringify(alt.parametros.oferta, null, 2)}</span>}
                </span>
              </span>
              <span className="col-start-2 sm:col-start-3 sm:row-start-1 sm:text-right">
                <span className="cifra text-[16px] font-semibold text-tinta">
                  {formatoPesos(alt.impacto_esperado.monto_cop)}
                </span>
                {alt.impacto_esperado.query_ids.map((q) => (
                  <span key={q} className="ml-1 font-mono text-[12px] font-bold text-ambar-tinta">
                    [{letras[q]}]
                  </span>
                ))}
              </span>
            </label>
          ))}
        </div>

        {editando && <div className="mt-5 space-y-3">
          <p className="text-[14px] text-tinta-2">Guardar crea una nueva versión. Revísela y apruébela después.</p>
          <label className="block">Indicaciones para el responsable
            <textarea value={nota} maxLength={1000} onChange={(e) => setNota(e.target.value)}
              className="mt-1 block w-full rounded-doc border border-linea p-2" rows={3} />
          </label>
          <label className="block">Plazo de seguimiento en días
            <input type="number" min={1} max={30} value={plazo} onChange={(e) => setPlazo(Number(e.target.value))}
              className="ml-3 w-20 rounded-doc border border-linea p-2" />
          </label>
          <button type="button" disabled={!Number.isInteger(plazo) || plazo < 1 || plazo > 30}
            onClick={() => enviar("editar")} className="min-h-11 rounded-doc border px-4">Guardar nueva versión</button>
          <button type="button" onClick={() => setEditando(false)} className="min-h-11 px-4 underline">Cancelar edición</button>
        </div>}

        {rechazando && (
          <div className="mt-5">
            <label htmlFor="motivo" className="block text-[15px] font-semibold">
              Motivo del rechazo
            </label>
            <p id="motivo-ayuda" className="text-[14px] text-tinta-3">
              Centinela lo tendrá en cuenta la próxima vez que vea un caso igual.
            </p>
            <textarea
              id="motivo"
              rows={3}
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
              aria-describedby="motivo-ayuda"
              aria-invalid={motivo.length > 0 && !motivoValido}
              className="mt-2 w-full max-w-[65ch] rounded-doc border border-linea bg-papel px-3 py-2 text-[16px] focus-visible:border-marino"
            />
            {motivo.length > 0 && !motivoValido && (
              <p className="text-[14px] text-rechazo">Escriba al menos una frase ({MOTIVO_MINIMO} caracteres).</p>
            )}
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-3">
          {!rechazando ? (
            <>
              <button
                type="button"
                disabled={editando}
                onClick={() => enviar("aprobar")}
                className="min-h-11 rounded-doc bg-marino px-6 text-[16px] font-semibold text-papel transition-transform duration-150 ease-[var(--ease-salida)] hover:bg-[#4a2270] active:scale-[0.98] disabled:opacity-60"
              >
                {pendiente ? "Registrando…" : "Aprobar y sellar"}
              </button>
              {(alternativas.find((a) => a.accion_id === accion)?.pasos?.length ?? 0) > 0 && (
                <button type="button" onClick={() => {
                  const p = alternativas.find((a) => a.accion_id === accion)?.parametros;
                  setNota(typeof p?.nota === "string" ? p.nota : "");
                  setPlazo(typeof p?.plazo_dias === "number" ? p.plazo_dias : 2);
                  setEditando(true);
                }} className="min-h-11 rounded-doc border px-5">
                  Editar propuesta
                </button>
              )}
              <button
                type="button"
                onClick={() => setRechazando(true)}
                className="min-h-11 rounded-doc border border-tinta-3 px-5 text-[16px] text-tinta hover:border-tinta"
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
              <button
                type="button"
                onClick={() => setRechazando(false)}
                className="min-h-11 px-3 text-[16px] text-tinta-2 underline"
              >
                Volver
              </button>
            </>
          )}
        </div>
        {error && (
          <p role="alert" className="mt-3 text-[15px] text-rechazo">
            {error}
          </p>
        )}
      </fieldset>
    </section>
  );
}
