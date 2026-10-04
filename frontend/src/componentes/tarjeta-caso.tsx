import Link from "next/link";

import { Estado, Severidad } from "@/componentes/etiquetas";
import { IconoTipo } from "@/componentes/iconos";
import type { Alerta } from "@/lib/api";
import { ETIQUETA_IMPACTO, ETIQUETA_TIPO, formatoFechaCorta, formatoPesos } from "@/lib/formato";

/** Tarjeta de un caso: severidad, tipo, entidad, titular y dinero en juego. */
export function TarjetaCaso({ alerta, abierta = false }: { alerta: Alerta; abierta?: boolean }) {
  return (
    <li>
      <Link
        href={`/bandeja/${alerta.alert_id}`}
        aria-current={abierta ? "page" : undefined}
        className={`group block h-full rounded-doc border bg-papel p-4 no-underline transition-[border-color,box-shadow] duration-150 ease-[var(--ease-salida)] ${
          abierta
            ? "border-ambar shadow-[0_0_0_1px_var(--ambar),0_6px_16px_-10px_rgba(15,35,65,0.35)]"
            : "border-linea hover:border-tinta-3"
        }`}
      >
        <span className="flex flex-wrap items-center gap-2">
          <Severidad nivel={alerta.severidad} />
          <span className="text-[13px] text-tinta-3">{alerta.alert_id}</span>
          <span className="ml-auto text-[13px] text-tinta-3">{formatoFechaCorta(alerta.fecha_simulada)}</span>
        </span>
        <span className="mt-3 flex gap-2.5">
          <IconoTipo tipo={alerta.tipo} className="mt-0.5 text-tinta-2" />
          <span className="min-w-0">
            <span className="block text-[15px] leading-snug font-semibold text-tinta">
              {ETIQUETA_TIPO[alerta.tipo] ?? alerta.tipo} · {alerta.entidad.etiqueta}
            </span>
            <span className="mt-1 line-clamp-2 block text-[14px] leading-snug text-tinta-2">{alerta.titulo}</span>
          </span>
        </span>
        <span className="mt-4 flex flex-wrap items-baseline gap-x-2 gap-y-1 border-t border-linea-suave pt-3">
          <span className={`cifra font-display text-[18px] font-semibold tracking-[-0.01em] ${alerta.impacto.monto_cop == null ? "text-tinta-3" : "text-tinta"}`}>
            {formatoPesos(alerta.impacto.monto_cop)}
          </span>
          {alerta.impacto.monto_cop != null && (
            <span className="text-[13px] text-tinta-3">{ETIQUETA_IMPACTO[alerta.impacto.tipo_impacto]}</span>
          )}
          <span className="ml-auto text-[13px]">
            {alerta.tipo === "venta_bajo_costo"
              ? <span className="text-tinta-2">{alerta.estado_episodio === "cerrado" ? "Revisada" : "Por revisar"}</span>
              : <Estado estado={alerta.estado} />}
          </span>
        </span>
      </Link>
    </li>
  );
}
