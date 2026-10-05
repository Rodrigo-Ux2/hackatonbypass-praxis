import { AnnexMark, Note } from "@/components/labels";
import type { Alert } from "@/lib/api";
import { numberFormat, currencyFormat } from "@/lib/format";
import { legible } from "@/lib/display";

type Metric = Alert["metrics"][number];

const value = (v: number, unit: string) => (unit === "COP" ? currencyFormat(v) : `${numberFormat(v)} ${legible(unit)}`);
const name = (m: Metric) => legible(m.name);

/** Each metric that triggered the alert against its reference: two bars at the same scale and the difference. */
export function CaseMetrics({ metrics, letter }: { metrics: Metric[]; letter: (queryId: string) => string | undefined }) {
  if (metrics.length === 0) return null;
  return (
    <ul className="space-y-5">
      {metrics.map((m) => {
        const base = m.baseline ?? null;
        const scale = Math.max(Math.abs(m.value), Math.abs(base ?? 0)) || 1;
        const difference = base === null ? null : m.value - base;
        return (
          <li key={`${m.name}:${m.query_id}`}>
            <p className="flex items-baseline justify-between gap-3">
              <span className="text-[14px] text-ink-2 first-letter:uppercase">
                {name(m)}
                <AnnexMark letter={letter(m.query_id)} />
                {m.threshold && <Note text={`Umbral: ${m.threshold}`} />}
              </span>
              {difference !== null && difference !== 0 && (
                <span className="figure shrink-0 font-display text-[18px] font-semibold text-ink">
                  {difference > 0 ? "▲" : "▼"} {value(Math.abs(difference), m.unit)}
                </span>
              )}
            </p>
            {base !== null && (
              <div className="mt-2 space-y-1.5" aria-hidden>
                <div className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-[12px] text-ink-3">Actual</span>
                  <span className="h-2.5 flex-1"><span className="block h-full bg-navy" style={{ width: `${Math.max(2, (Math.abs(m.value) / scale) * 100)}%` }} /></span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-16 shrink-0 text-[12px] text-ink-3">Referencia</span>
                  <span className="h-2.5 flex-1"><span className="block h-full bg-line" style={{ width: `${Math.max(2, (Math.abs(base) / scale) * 100)}%` }} /></span>
                </div>
              </div>
            )}
            <p className={`figure mt-1.5 text-[13px] ${base === null ? "text-ink-2" : "text-ink-3"}`}>
              Actual <span className={base === null ? "font-semibold text-ink" : ""}>{value(m.value, m.unit)}</span>
              {base !== null && <> · referencia {value(base, m.unit)}</>}

            </p>
          </li>
        );
      })}
    </ul>
  );
}
