import type { Alerta } from "@/lib/api";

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
