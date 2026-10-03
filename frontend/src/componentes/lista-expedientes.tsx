"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Estado, Severidad } from "@/componentes/etiquetas";
import type { Alerta } from "@/lib/api";
import { agruparDigest } from "@/lib/digest";
import { ETIQUETA_IMPACTO, ETIQUETA_TIPO, formatoPesos, porDecidir } from "@/lib/formato";

function Pestana({ alerta, abierta }: { alerta: Alerta; abierta: boolean }) {
  return (
    <li>
      <Link
        href={`/bandeja/${alerta.alert_id}`}
        aria-current={abierta ? "page" : undefined}
        className={`block px-4 pt-3 pb-4 no-underline transition-colors duration-150 ease-[var(--ease-salida)] lg:px-6 ${
          abierta ? "bg-papel shadow-[0_1px_3px_rgba(26,26,26,0.08)]" : "hover:bg-papel/60"
        }`}
      >
        <span className="flex items-center gap-3">
          <span className="rounded-doc bg-ambar-suave px-2 py-0.5 font-mono text-[13px] font-bold text-ambar-tinta">
            {alerta.alert_id}
          </span>
          <span className="text-[13px] font-semibold tracking-[0.04em] text-tinta-3 uppercase">
            {ETIQUETA_TIPO[alerta.tipo] ?? alerta.tipo}
          </span>
          <span className="ml-auto">
            {alerta.tipo === "venta_bajo_costo"
              ? <span className="text-[13px] text-tinta-2">{alerta.estado_episodio === "cerrado" ? "Revisada" : "Por revisar"}</span>
              : <Estado estado={alerta.estado} />}
          </span>
        </span>
        <span className="mt-2 line-clamp-2 block text-[15px] leading-snug text-tinta">{alerta.titulo}</span>
        <span className="mt-2 flex items-baseline gap-3">
          <span className="cifra text-[22px] font-semibold tracking-[-0.02em] text-tinta">
            {formatoPesos(alerta.impacto.monto_cop)}
          </span>
          <span className="text-[13px] text-tinta-3">{ETIQUETA_IMPACTO[alerta.impacto.tipo_impacto]}</span>
          <span className="ml-auto">
            <Severidad nivel={alerta.severidad} />
          </span>
        </span>
      </Link>
    </li>
  );
}

export function ListaExpedientes({ bandeja, digest }: { bandeja: Alerta[]; digest: Alerta[] }) {
  const ruta = usePathname();
  const abierta = (a: Alerta) => ruta === `/bandeja/${a.alert_id}`;
  const pendientes = bandeja.filter((a) => porDecidir(a.estado) && !a.cerrada_por_recompra && a.estado_episodio !== "cerrado");
  const decididos = bandeja.filter((a) => !porDecidir(a.estado) || a.cerrada_por_recompra || a.estado_episodio === "cerrado");
  const grupos = agruparDigest(digest);

  return (
    <>
      <h2 className="px-4 pt-6 pb-2 text-[13px] font-semibold tracking-[0.06em] text-tinta-3 uppercase lg:px-6">
        Por decidir · {pendientes.length} expedientes
      </h2>
      {pendientes.length === 0 ? (
        <p className="px-4 pb-6 text-[15px] text-tinta-2 lg:px-6">No hay expedientes por decidir a esta fecha.</p>
      ) : (
        <ol className="divide-y divide-linea-suave">
          {pendientes.map((a) => (
            <Pestana key={a.alert_id} alerta={a} abierta={abierta(a)} />
          ))}
        </ol>
      )}
      {decididos.length > 0 && (
        <>
          <h2 className="border-t border-linea px-4 pt-6 pb-2 text-[13px] font-semibold tracking-[0.06em] text-tinta-3 uppercase lg:px-6">
            Decididos · {decididos.length}
          </h2>
          <ol className="divide-y divide-linea-suave">
            {decididos.map((a) => (
              <Pestana key={a.alert_id} alerta={a} abierta={abierta(a)} />
            ))}
          </ol>
        </>
      )}
      {digest.length > 0 && (
        <details className="group border-t border-linea" open={digest.some(abierta)}>
          <summary className="flex min-h-11 cursor-pointer items-center px-4 text-[13px] font-semibold tracking-[0.06em] text-tinta-3 uppercase lg:px-6">
            Incumplimientos rutinarios · {grupos.length} clientes · {digest.length} avisos
          </summary>
          <ol className="divide-y divide-linea-suave pb-4">
            {grupos.map((g) => {
              const tipos = [...new Set(g.alertas.map((a) => ETIQUETA_TIPO[a.tipo] ?? a.tipo))];
              return (
                <li key={g.clave}>
                  <details open={g.alertas.some(abierta)}>
                    <summary className="block cursor-pointer px-4 pt-3 pb-4 transition-colors duration-150 ease-[var(--ease-salida)] hover:bg-papel/60 lg:px-6">
                      <span className="flex items-center gap-3">
                        <span className="rounded-doc bg-ambar-suave px-2 py-0.5 font-mono text-[13px] font-bold text-ambar-tinta">
                          {g.entidadId}
                        </span>
                        <span className="text-[13px] text-tinta-2">
                          {g.alertas.length} {g.alertas.length === 1 ? "aviso" : "avisos"}
                        </span>
                        <span className="ml-auto">
                          <Severidad nivel={g.peor} />
                        </span>
                      </span>
                      <span className="mt-2 block text-[15px] leading-snug text-tinta">{tipos.join(" · ")}</span>
                      {g.vencido !== null && (
                        <span className="mt-2 flex items-baseline gap-3">
                          <span className="cifra text-[18px] font-semibold tracking-[-0.02em] text-tinta">
                            {formatoPesos(g.vencido)}
                          </span>
                          <span className="text-[13px] text-tinta-3">
                            vencidos en el último aviso{g.sobreCupo && " · sobre cupo"}
                          </span>
                        </span>
                      )}
                    </summary>
                    <ol className="ml-4 divide-y divide-linea-suave border-l border-linea-suave lg:ml-6">
                      {g.alertas.map((a) => (
                        <Pestana key={a.alert_id} alerta={a} abierta={abierta(a)} />
                      ))}
                    </ol>
                  </details>
                </li>
              );
            })}
          </ol>
        </details>
      )}
    </>
  );
}
