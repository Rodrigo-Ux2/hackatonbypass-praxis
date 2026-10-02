import { ETIQUETA_ESTADO } from "@/lib/formato";

const ESTILO_SEVERIDAD: Record<string, string> = {
  critica: "bg-tinta text-papel border-tinta",
  alta: "border-tinta text-tinta",
  media: "border-tinta-3 text-tinta-2",
  baja: "border-transparent text-tinta-3",
};

const NOMBRE_SEVERIDAD: Record<string, string> = { critica: "Crítica", alta: "Alta", media: "Media", baja: "Baja" };

/** Severidad legible sin color: palabra en caja, con relleno, borde o sin borde según el nivel. */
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
      className="ml-1 inline-flex size-5 items-center justify-center rounded-doc bg-kraft align-[0.15em] font-mono text-[12px] font-bold text-kraft-tinta no-underline hover:bg-tinta hover:text-papel"
      aria-label={`Ver anexo ${letra}`}
    >
      {letra}
    </a>
  );
}
