import type { Alerta } from "@/lib/api";
import { esDeCartera, porDecidir } from "@/lib/formato";

const GRAVEDAD = ["baja", "media", "alta", "critica"];

export type GrupoDigest = {
  clave: string;
  entidadId: string;
  alertas: Alerta[];
  peor: string;
  /** Saldo vencido según el aviso de cartera más reciente; null si el grupo no es de cartera. */
  vencido: number | null;
  sobreCupo: boolean;
};

const masGrave = (a: Alerta, b: Alerta) =>
  GRAVEDAD.indexOf(b.severidad) - GRAVEDAD.indexOf(a.severidad) || b.fecha_simulada.localeCompare(a.fecha_simulada);

/** Digest por entidad: el peor caso primero y una sola cifra por cliente, sin sumar los avisos de cada tramo. */
export function agruparDigest(alertas: Alerta[]): GrupoDigest[] {
  const porEntidad = new Map<string, Alerta[]>();
  for (const alerta of alertas) {
    const clave = `${alerta.entidad.tipo_entidad}:${alerta.entidad.entidad_id}`;
    porEntidad.set(clave, [...(porEntidad.get(clave) ?? []), alerta]);
  }
  const grupos = [...porEntidad].map(([clave, grupo]) => {
    const ordenadas = [...grupo].sort(masGrave);
    const ultimaVencida = grupo
      .filter((a) => a.tipo === "cartera_vencida")
      .sort((a, b) => b.fecha_simulada.localeCompare(a.fecha_simulada))[0];
    return {
      clave,
      entidadId: grupo[0].entidad.entidad_id,
      alertas: ordenadas,
      peor: ordenadas[0].severidad,
      vencido: ultimaVencida?.impacto.monto_cop ?? null,
      sobreCupo: grupo.some((a) => a.tipo === "sobrecupo"),
    };
  });
  return grupos.sort(
    (a, b) => GRAVEDAD.indexOf(b.peor) - GRAVEDAD.indexOf(a.peor) || (b.vencido ?? 0) - (a.vencido ?? 0),
  );
}

const pendiente = (a: Alerta) => porDecidir(a.estado) && !a.cerrada_por_recompra && a.estado_episodio !== "cerrado";

/** Dinero en juego de las alertas pendientes: cada exposición una sola vez, con el tipo de alerta que la aporta.
 * Las pérdidas ya facturadas quedan fuera: no son exposición. */
export function exposiciones(alertas: Alerta[]): Map<string, { monto: number; tipo: string }> {
  const resultado = new Map<string, { monto: number; tipo: string }>();
  alertas.filter(pendiente).filter((a) => a.impacto.tipo_impacto !== "perdida_realizada").forEach((a) => {
    // Las alertas de cartera no traen exposicion_id: el vencido de un cliente se cuenta una sola vez.
    const clave = a.impacto.exposicion_id ?? (esDeCartera(a) ? `cartera:${a.entidad.entidad_id}` : a.alert_id);
    const monto = a.impacto.monto_cop ?? 0;
    if (monto >= (resultado.get(clave)?.monto ?? 0)) resultado.set(clave, { monto, tipo: a.tipo });
  });
  return resultado;
}

/** Cifras de la Bandeja: lo pendiente y el dinero comprometido, contando cada exposición una sola vez. */
export function resumenBandeja(bandeja: Alerta[]) {
  const pendientes = bandeja.filter(pendiente);
  return {
    pendientes,
    criticas: pendientes.filter((a) => a.severidad === "alta" || a.severidad === "critica").length,
    enRiesgo: [...exposiciones(bandeja).values()].reduce((total, e) => total + e.monto, 0),
    perdidas: pendientes.filter((a) => a.impacto.tipo_impacto === "perdida_realizada")
      .reduce((total, a) => total + (a.impacto.monto_cop ?? 0), 0),
    enSeguimiento: bandeja.filter((a) => a.estado === "ejecutada").length,
    aprobadas: bandeja.filter((a) => a.historial_estados.some((c) => c.estado === "aprobada")).length,
  };
}
