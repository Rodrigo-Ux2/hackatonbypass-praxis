import { STATUS_LABEL } from "@/lib/format";

const SEVERITY_STYLE: Record<string, string> = {
  critical: "border-rejection bg-rejection text-paper",
  high: "border-rejection/10 bg-rejection-soft text-rejection",
  medium: "border-amber/15 bg-amber-soft text-amber-ink",
  low: "border-line text-ink-3",
};

const SEVERITY_NAME: Record<string, string> = { critical: "Crítica", high: "Alta", medium: "Media", low: "Baja" };

/** Severity: the word carries the level; the color only reinforces it. */
export function Severity({ level }: { level: string }) {
  return (
    <span
      className={`inline-block shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${SEVERITY_STYLE[level]}`}
    >
      <span className="sr-only">Severidad </span>
      {SEVERITY_NAME[level] ?? level}
    </span>
  );
}

export function Status({ status }: { status: string }) {
  return <span className="font-mono text-[13px] text-ink-2">{STATUS_LABEL[status] ?? status}</span>;
}

/** Annex mark: each figure cites the query that produced it. */
export function AnnexMark({ letter }: { letter: string | undefined }) {
  if (!letter) return null;
  return (
    <a
      href={`#anexo-${letter}`}
      className="ml-1 inline-flex size-5 items-center justify-center rounded-doc bg-amber-soft align-[0.15em] font-mono text-[12px] font-bold text-amber-ink no-underline hover:bg-ink hover:text-paper"
      aria-label={`Ver anexo ${letter}`}
    >
      {letter}
    </a>
  );
}

const RESULT_STYLE: Record<string, string> = {
  in_progress: "border-ink-3 text-ink-2",
  resolved: "border-success bg-success text-paper",
  unresolved: "border-rejection text-rejection",
};

const RESULT_NAME: Record<string, string> = { in_progress: "En curso", resolved: "Resuelta", unresolved: "Sin resolver" };

/** Result of a review: word in a box, legible without color. */
export function Result({ result }: { result: string }) {
  return (
    <span
      className={`inline-block rounded-doc border px-1.5 py-px font-sans text-[12px] font-semibold tracking-[0.04em] uppercase ${RESULT_STYLE[result]}`}
    >
      <span className="sr-only">Resultado </span>
      {RESULT_NAME[result] ?? result}
    </span>
  );
}

/**
 * Margin note: the nuances (assumptions, scope, calibration) are a tap or hover away.
 * The full text goes in aria-label for screen readers; the bubble is visual only.
 */
export function Note({ text, className = "", align = "center" }: { text: string; className?: string; align?: "center" | "right" | "left" }) {
  const position = { center: "left-1/2 -translate-x-1/2", right: "right-0", left: "left-0" }[align];
  return (
    <span className={`group relative inline-flex align-middle ${className}`}>
      <button
        type="button"
        aria-label={`Nota: ${text}`}
        className="grid size-6 place-items-center rounded-full text-ink-3 transition-colors duration-150 ease-[var(--ease-exit)] hover:text-navy focus-visible:text-navy"
      >
        <svg aria-hidden width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6">
          <circle cx="10" cy="10" r="7.25" />
          <path d="M10 9.25v4.5M10 6.6v.1" strokeLinecap="round" />
        </svg>
      </button>
      <span
        aria-hidden
        className={`pointer-events-none absolute bottom-full ${position} z-20 mb-1.5 hidden w-max max-w-[min(18rem,80vw)] rounded-doc bg-navy px-3 py-2 text-left text-[13px] leading-snug font-normal text-paper shadow-[0_8px_20px_-8px_rgba(15,35,65,0.45)] group-focus-within:block group-hover:block`}
      >
        {text}
      </span>
    </span>
  );
}
