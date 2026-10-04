import Link from "next/link";

export type Barra = {
  clave: string;
  etiqueta: string;
  valor: number;
  /** Valor ya formateado: va en la punta de la barra y en la tabla. */
  texto: string;
  /** Segunda línea del detalle al pasar el puntero o enfocar. */
  detalle?: string;
  /** Color de la marca; por defecto el del gráfico. El texto nunca usa este color. */
  color?: string;
  /** Referencia por fila, por ejemplo el margen mínimo de la política. */
  marca?: { valor: number; texto: string };
  /** Estado que la fila comunica (siempre con texto, nunca solo color). */
  estado?: string;
  enlace?: string;
};

/** Ocupación máxima de la pista: el resto queda para la etiqueta de valor en la punta. */
const ESCALA = 78;

/**
 * Barras horizontales en HTML: una medida por fila, valor en la punta, detalle al pasar el puntero o enfocar
 * con teclado, y la misma información en una tabla desplegable para quien no ve el gráfico.
 */
export function Barras({ titulo, barras, maximo, leyendaMarca, unidad }: {
  titulo: string;
  barras: Barra[];
  maximo?: number;
  /** Qué representa la marca de referencia; aparece como leyenda bajo el gráfico. */
  leyendaMarca?: string;
  /** Encabezado de la columna de valores en la tabla. */
  unidad: string;
}) {
  const tope = maximo ?? Math.max(1, ...barras.flatMap((b) => [b.valor, b.marca?.valor ?? 0]));
  const ancho = (v: number) => `${Math.max(0, Math.min(1, v / tope)) * ESCALA}%`;
  return (
    <figure className="space-y-1">
      <ul className="space-y-2.5" aria-label={titulo}>
        {barras.map((b) => {
          const etiqueta = b.enlace
            ? <Link href={b.enlace} className="truncate text-tinta-2 no-underline hover:text-tinta hover:underline">{b.etiqueta}</Link>
            : <span className="truncate text-tinta-2">{b.etiqueta}</span>;
          return (
            <li key={b.clave} tabIndex={b.enlace ? undefined : 0}
              aria-label={`${b.etiqueta}: ${b.texto}${b.estado ? `, ${b.estado}` : ""}${b.detalle ? `. ${b.detalle}` : ""}`}
              className="group relative grid grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)] items-center gap-3 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-marino sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)]">
              <span className="flex min-w-0 flex-col text-[13px] leading-tight">
                {etiqueta}
                {b.estado && <span className="mt-0.5 w-fit rounded-full bg-rechazo-suave px-1.5 text-[11px] font-semibold text-rechazo">▼ {b.estado}</span>}
              </span>
              <span className="relative flex h-7 items-center border-l border-linea">
                <span aria-hidden className="h-3.5 rounded-r-[4px] transition-[filter] duration-150 group-hover:brightness-110 group-focus-within:brightness-110"
                  style={{ width: ancho(b.valor), minWidth: b.valor > 0 ? 3 : 0, flexShrink: 0, background: b.color ?? "var(--grafico)" }} />
                {/* Si la referencia queda más allá de la barra, el valor va después de ella: nunca se cruzan. */}
                {b.marca && b.marca.valor > b.valor && <span aria-hidden className="shrink-0" style={{ width: ancho(b.marca.valor - b.valor) }} />}
                <span className="cifra ml-2 shrink-0 text-[13px] font-semibold whitespace-nowrap text-tinta">{b.texto}</span>
                {b.marca && (
                  <span aria-hidden className="absolute top-0.5 bottom-0.5 w-0.5 rounded-full bg-tinta"
                    style={{ left: ancho(b.marca.valor) }} />
                )}
                <span role="tooltip"
                  className="pointer-events-none absolute bottom-full left-0 z-10 mb-1 hidden min-w-44 rounded-doc border border-linea bg-papel px-3 py-2 text-[12px] shadow-[0_2px_6px_rgba(15,35,65,0.12)] group-hover:block group-focus-within:block">
                  <span className="cifra block text-[14px] font-semibold text-tinta">{b.texto}</span>
                  <span className="block text-tinta-2">{b.etiqueta}</span>
                  {b.marca && <span className="block text-tinta-3">{b.marca.texto}</span>}
                  {b.detalle && <span className="block text-tinta-3">{b.detalle}</span>}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      {leyendaMarca && (
        <figcaption className="flex items-center gap-1.5 pt-1 text-[12px] text-tinta-3">
          <span aria-hidden className="inline-block h-3 w-0.5 rounded-full bg-tinta" />{leyendaMarca}
        </figcaption>
      )}
      <details className="pt-1 text-[12px]">
        <summary className="cursor-pointer text-tinta-3 hover:text-tinta">Ver los datos en tabla</summary>
        <table className="mt-2 w-full text-left">
          <thead className="text-tinta-3"><tr><th className="py-1 font-medium">{titulo}</th><th className="py-1 text-right font-medium">{unidad}</th>
            {barras.some((b) => b.marca) && <th className="py-1 text-right font-medium">Referencia</th>}<th className="py-1 font-medium">Detalle</th></tr></thead>
          <tbody className="divide-y divide-linea-suave">
            {barras.map((b) => <tr key={b.clave}>
              <td className="py-1 pr-2 text-tinta">{b.etiqueta}{b.estado ? ` (${b.estado})` : ""}</td>
              <td className="cifra py-1 text-right text-tinta">{b.texto}</td>
              {barras.some((x) => x.marca) && <td className="cifra py-1 text-right text-tinta-2">{b.marca?.texto ?? "—"}</td>}
              <td className="py-1 pl-2 text-tinta-2">{b.detalle ?? "—"}</td>
            </tr>)}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
