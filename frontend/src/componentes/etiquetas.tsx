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

/**
 * Nota al margen: los matices (supuestos, alcance, calibración) quedan a un toque o al pasar el cursor.
 * El texto completo va en aria-label para lectores de pantalla; el globo es solo visual.
 */
export function Nota({ texto, className = "", alinear = "centro" }: { texto: string; className?: string; alinear?: "centro" | "derecha" | "izquierda" }) {
  const posicion = { centro: "left-1/2 -translate-x-1/2", derecha: "right-0", izquierda: "left-0" }[alinear];
  return (
    <span className={`group relative inline-flex align-middle ${className}`}>
      <button
        type="button"
        aria-label={`Nota: ${texto}`}
        className="grid size-6 place-items-center rounded-full text-tinta-3 transition-colors duration-150 ease-[var(--ease-salida)] hover:text-marino focus-visible:text-marino"
      >
        <svg aria-hidden width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
          <circle cx="10" cy="10" r="7.25" />
          <path d="M10 9.25v4.5M10 6.6v.1" strokeLinecap="round" />
        </svg>
      </button>
      <span
        aria-hidden
        className={`pointer-events-none absolute bottom-full ${posicion} z-20 mb-1.5 hidden w-max max-w-[min(18rem,80vw)] rounded-doc bg-marino px-3 py-2 text-left text-[13px] leading-snug font-normal text-papel shadow-[0_8px_20px_-8px_rgba(15,35,65,0.45)] group-focus-within:block group-hover:block`}
      >
        {texto}
      </span>
    </span>
  );
}
