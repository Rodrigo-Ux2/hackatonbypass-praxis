import { AnnexChart } from "@/components/annex-chart";
import type { RecordedQuery } from "@/lib/api";
import { shortDateFormat, valueFormat } from "@/lib/format";
import { legible, original, originalValue } from "@/lib/display";

const PERIOD = /^\d{4}-\d{2}(-\d{2})?$/;

/** If the query is a time series (period + number), returns the points sorted for plotting. */
function timeSeries(query: RecordedQuery) {
  const { columns, rows } = query;
  const valueIndex = columns.findIndex((_, i) => i > 0 && rows.every((f) => typeof f[i] === "number"));
  if (rows.length < 4 || valueIndex < 0 || !rows.every((f) => PERIOD.test(String(f[0])))) return null;
  const points = rows
    .map((f) => ({ x: String(f[0]), y: f[valueIndex] as number }))
    .sort((a, b) => a.x.localeCompare(b.x));
  return { points, column: columns[valueIndex] };
}

export function Annex({ letter, query, prefix = "" }: { letter: string; query: RecordedQuery; prefix?: string }) {
  const series = timeSeries(query);
  return (
    <section id={`${prefix}anexo-${letter}`} aria-labelledby={`${prefix}anexo-${letter}-titulo`} className="min-w-0 scroll-mt-6 border-t border-line pt-6 [overflow-wrap:anywhere]">
      <header className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h3 id={`${prefix}anexo-${letter}-titulo`} className="min-w-0 font-mono text-[15px] font-bold">
          <span className="mr-2 rounded-doc bg-amber-soft px-2 py-0.5 text-amber-ink">Anexo {letter}</span>
          {original(query.name)}
        </h3>
        <p className="min-w-0 font-mono text-[13px] text-ink-3">
          {query.query_id} · corte {shortDateFormat(query.cutoff_date)} · sql {query.sql_hash}
        </p>
      </header>
      {Object.keys(query.parameters).length > 0 && (
        <p className="mt-1 font-mono text-[13px] text-ink-3">
          {Object.entries(query.parameters)
            .map(([k, v]) => `${original(k)} = ${Array.isArray(v) ? v.join(", ") : String(v)}`)
            .join(" · ")}
        </p>
      )}
      {series && <AnnexChart points={series.points} title={legible(series.column)} />}
      <div className="mt-4 overflow-x-auto">
        <table className="min-w-max border-collapse text-[14px]">
          <thead>
            <tr className="border-b border-line text-left">
              {query.columns.map((c, i) => (
                <th
                  key={c}
                  scope="col"
                  className={`py-2 pr-6 font-semibold text-ink-2 ${typeof query.rows[0]?.[i] === "number" ? "text-right" : ""}`}
                >
                  {legible(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="figure">
            {query.rows.map((row, i) => (
              <tr key={i} className="border-b border-line-soft">
                {row.map((value, j) => (
                  <td key={j} className={`py-1.5 pr-6 ${typeof value === "number" ? "text-right" : ""}`}>
                    {valueFormat(typeof value === "string" ? originalValue(value) : value)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {query.trimmed && <p className="mt-2 text-[13px] text-ink-3">Resultado recortado por tamaño.</p>}
      </div>
    </section>
  );
}
