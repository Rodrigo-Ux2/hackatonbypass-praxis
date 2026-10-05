import Link from "next/link";

export type Bar = {
  key: string;
  label: string;
  value: number;
  /** Already formatted value: it goes at the tip of the bar and in the table. */
  text: string;
  /** Second line of the detail on hover or focus. */
  detail?: string;
  /** Mark color; by default the chart's. Text never uses this color. */
  color?: string;
  /** Per-row reference, for example the policy's minimum margin. */
  mark?: { value: number; text: string };
  /** State the row communicates (always with text, never color alone). */
  status?: string;
  link?: string;
};

/** Maximum occupancy of the track: the rest is left for the value label at the tip. */
const SCALE = 78;

/**
 * Horizontal bars in HTML: one measure per row, value at the tip, detail on hover or focus
 * with the keyboard, and the same information in a collapsible table for those who cannot see the chart.
 */
export function Bars({ title, bars, max, markLegend, unit }: {
  title: string;
  bars: Bar[];
  max?: number;
  /** What the reference mark represents; it appears as a legend below the chart. */
  markLegend?: string;
  /** Header of the values column in the table. */
  unit: string;
}) {
  const cap = max ?? Math.max(1, ...bars.flatMap((b) => [b.value, b.mark?.value ?? 0]));
  const width = (v: number) => `${Math.max(0, Math.min(1, v / cap)) * SCALE}%`;
  return (
    <figure className="space-y-1">
      <ul className="space-y-2.5" aria-label={title}>
        {bars.map((b) => {
          const label = b.link
            ? <Link href={b.link} className="truncate text-ink-2 no-underline hover:text-ink hover:underline">{b.label}</Link>
            : <span className="truncate text-ink-2">{b.label}</span>;
          return (
            <li key={b.key} tabIndex={b.link ? undefined : 0}
              aria-label={`${b.label}: ${b.text}${b.status ? `, ${b.status}` : ""}${b.detail ? `. ${b.detail}` : ""}`}
              className="group relative grid grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)] items-center gap-3 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-navy sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)]">
              <span className="flex min-w-0 flex-col text-[13px] leading-tight">
                {label}
                {b.status && <span className="mt-0.5 w-fit rounded-full bg-rejection-soft px-1.5 text-[11px] font-semibold text-rejection">▼ {b.status}</span>}
              </span>
              <span className="relative flex h-7 items-center border-l border-line">
                <span aria-hidden className="h-3.5 rounded-r-[4px] transition-[filter] duration-150 group-hover:brightness-110 group-focus-within:brightness-110"
                  style={{ width: width(b.value), minWidth: b.value > 0 ? 3 : 0, flexShrink: 0, background: b.color ?? "var(--chart)" }} />
                {/* If the reference lies beyond the bar, the value goes after it: they never overlap. */}
                {b.mark && b.mark.value > b.value && <span aria-hidden className="shrink-0" style={{ width: width(b.mark.value - b.value) }} />}
                <span className="figure ml-2 shrink-0 text-[13px] font-semibold whitespace-nowrap text-ink">{b.text}</span>
                {b.mark && (
                  <span aria-hidden className="absolute top-0.5 bottom-0.5 w-0.5 rounded-full bg-ink"
                    style={{ left: width(b.mark.value) }} />
                )}
                <span role="tooltip"
                  className="pointer-events-none absolute bottom-full left-0 z-10 mb-1 hidden min-w-44 rounded-doc border border-line bg-paper px-3 py-2 text-[12px] shadow-[0_2px_6px_rgba(15,35,65,0.12)] group-hover:block group-focus-within:block">
                  <span className="figure block text-[14px] font-semibold text-ink">{b.text}</span>
                  <span className="block text-ink-2">{b.label}</span>
                  {b.mark && <span className="block text-ink-3">{b.mark.text}</span>}
                  {b.detail && <span className="block text-ink-3">{b.detail}</span>}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      {markLegend && (
        <figcaption className="flex items-center gap-1.5 pt-1 text-[12px] text-ink-3">
          <span aria-hidden className="inline-block h-3 w-0.5 rounded-full bg-ink" />{markLegend}
        </figcaption>
      )}
      <details className="pt-1 text-[12px]">
        <summary className="cursor-pointer text-ink-3 hover:text-ink">Ver los datos en tabla</summary>
        <table className="mt-2 w-full text-left">
          <thead className="text-ink-3"><tr><th className="py-1 font-medium">{title}</th><th className="py-1 text-right font-medium">{unit}</th>
            {bars.some((b) => b.mark) && <th className="py-1 text-right font-medium">Referencia</th>}<th className="py-1 font-medium">Detalle</th></tr></thead>
          <tbody className="divide-y divide-line-soft">
            {bars.map((b) => <tr key={b.key}>
              <td className="py-1 pr-2 text-ink">{b.label}{b.status ? ` (${b.status})` : ""}</td>
              <td className="figure py-1 text-right text-ink">{b.text}</td>
              {bars.some((x) => x.mark) && <td className="figure py-1 text-right text-ink-2">{b.mark?.text ?? "—"}</td>}
              <td className="py-1 pl-2 text-ink-2">{b.detail ?? "—"}</td>
            </tr>)}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
