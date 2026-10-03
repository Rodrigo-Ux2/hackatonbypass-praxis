import { ETIQUETA_ESTADO } from "@/lib/formato";

const ESTILO_SEVERIDAD: Record<string, string> = {
  critica: "border-rechazo bg-rechazo text-papel",
  alta: "border-rechazo bg-rechazo text-papel",
  media: "border-linea bg-marino-suave text-marino",
  baja: "border-linea text-tinta-3",
};

const NOMBRE_SEVERIDAD: Record<string, string> = { critica: "Crítica", alta: "Alta", media: "Media", baja: "Baja" };

/** Severidad: la palabra lleva el nivel; el color solo lo refuerza. */
export function Severidad({ nivel }: { nivel: string }) {
  return (
    <span
      className={`inline-block rounded-doc border px-1.5 py-px text-[12px] font-semibold tracking-[0.04em] uppercase ${ESTILO_SEVERIDAD[nivel]}`}
    >
      <span className="sr-only">Severidad </span>
      {NOMBRE_SEVERIDAD[nivel] ?? nivel}
    </span>
  );
}

export function Estado({ estado }: { estado: string }) {
  return <span className="font-mono text-[13px] text-tinta-2">{ETIQUETA_ESTADO[estado] ?? estado}</span>;
}

/** Marca de anexo: cada cifra cita la consulta que la produjo. */
export function MarcaAnexo({ letra }: { letra: string | undefined }) {
  if (!letra) return null;
  return (
    <a
      href={`#anexo-${letra}`}
      className="ml-1 inline-flex size-5 items-center justify-center rounded-doc bg-ambar-suave align-[0.15em] font-mono text-[12px] font-bold text-ambar-tinta no-underline hover:bg-tinta hover:text-papel"
      aria-label={`Ver anexo ${letra}`}
    >
      {letra}
    </a>
  );
}

const ESTILO_RESULTADO: Record<string, string> = {
  en_curso: "border-tinta-3 text-tinta-2",
  resuelta: "border-exito bg-exito text-papel",
  sin_resolver: "border-rechazo text-rechazo",
};

const NOMBRE_RESULTADO: Record<string, string> = { en_curso: "En curso", resuelta: "Resuelta", sin_resolver: "Sin resolver" };

/** Resultado de una revisión: palabra en caja, legible sin color. */
export function Resultado({ resultado }: { resultado: string }) {
  return (
    <span
      className={`inline-block rounded-doc border px-1.5 py-px font-sans text-[12px] font-semibold tracking-[0.04em] uppercase ${ESTILO_RESULTADO[resultado]}`}
    >
      <span className="sr-only">Resultado </span>
      {NOMBRE_RESULTADO[resultado] ?? resultado}
    </span>
  );
}
