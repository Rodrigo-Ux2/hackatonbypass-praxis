import { AnnexMark, Result } from "@/components/labels";
import type { ResultVerification as Review } from "@/lib/api";
import { shortDateFormat } from "@/lib/format";
import { Note } from "@/components/labels";

const HORIZONS = [7, 30, 60];
const DAY_MS = 86_400_000;

function sumDays(iso: string, days: number): string {
  return new Date(new Date(`${iso.slice(0, 10)}T00:00:00Z`).getTime() + days * DAY_MS).toISOString();
}

/** What happened after executing: reviews at 7, 30 and 60 days, with pending ones in view. */
export function FollowUp({
  reviews,
  letters,
  execution: executionDate,
  dataEnd,
}: {
  reviews: Review[];
  letters: Map<string, string>;
  execution?: string | null;
  dataEnd: string;
}) {
  const byHorizon = new Map(reviews.map((r) => [r.horizon_days, r]));
  const execution = reviews[0]?.execution_date ?? executionDate;
  const closed = reviews.some((r) => r.result !== "in_progress");
  const pending_items = closed ? [] : HORIZONS.filter((h) => !byHorizon.has(h));

  return (
    <section aria-labelledby="seguimiento-titulo" className="mt-10 max-w-[68ch]">
      <h2 id="seguimiento-titulo" className="flex items-center gap-1 text-[16px] font-semibold text-ink">
        Qué pasó después
        <Note align="left" text="Revisión a los 7, 30 y 60 días de la ejecución, con los datos de cada fecha. Un resultado favorable no demuestra que la acción lo causó." />
      </h2>
      <p className="mt-1 text-[14px] text-ink-2">
        {closed ? "Seguimiento cerrado." : `${reviews.length} de ${HORIZONS.length} revisiones`}
      </p>

      <ol className="mt-5 border-l border-line">
        {reviews.map((r) => {
          const marks = [...new Set(r.metrics.map((m) => m.query_id))];
          return (
            <li key={r.horizon_days} className="relative pb-6 pl-5 last:pb-0">
              <span aria-hidden className="absolute top-[7px] -left-[5px] size-[9px] rounded-doc bg-ink" />
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-[14px] text-ink-2">
                <span>
                  +{r.horizon_days} días · {shortDateFormat(r.review_date)}
                </span>
                <Result result={r.result} />
              </p>
              <p className="mt-1.5 text-[16px] text-pretty">
                {r.summary}
                {marks.map((q) => (
                  <AnnexMark key={q} letter={letters.get(q)} />
                ))}
              </p>
              <p className="mt-1 text-[14px] text-ink-3">
                Resultado: {r.label} · El problema sigue: {r.active_problem ? "sí" : "no"}
              </p>
            </li>
          );
        })}
        {pending_items.map((h) => {
          const date = execution ? sumDays(execution, h) : null;
          const outside = date !== null && date.slice(0, 10) > dataEnd.slice(0, 10);
          return (
            <li key={h} className="relative pb-6 pl-5 last:pb-0">
              <span
                aria-hidden
                className="absolute top-[7px] -left-[5px] size-[9px] rounded-doc border border-ink-3 bg-paper"
              />
              <p className="font-mono text-[14px] text-ink-3">
                +{h} días{date && ` · ${shortDateFormat(date)}`} ·{" "}
                {outside ? "pendiente: aún no hay datos de esa fecha" : "pending"}
              </p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
