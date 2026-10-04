import type { CSSProperties, ReactNode } from "react";

const caminos: Record<string, ReactNode> = {
  dashboard: <><rect x="3" y="3" width="7" height="7" rx="2" /><rect x="14" y="3" width="7" height="11" rx="2" /><rect x="3" y="14" width="7" height="7" rx="2" /><rect x="14" y="18" width="7" height="3" rx="1" /></>,
  clientes: <><circle cx="9" cy="8" r="3" /><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6M21 20v-2a6 6 0 0 0-3-5" /></>,
  cartera: <><rect x="3" y="6" width="18" height="15" rx="3" /><path d="M3 9V6a2 2 0 0 1 2-2h12M16 12h5v5h-5a2.5 2.5 0 0 1 0-5Z" /></>,
  descuento: <><path d="m3 12 9-9h7a2 2 0 0 1 2 2v7l-9 9Z" /><circle cx="16.5" cy="7.5" r="1" /><path d="m9 10 5 5" /></>,
  perdida: <><path d="m3 6 6 6 4-4 8 8M15 16h6v-6M3 21h18" /></>,
  margen: <><path d="M4 3v17h17M8 13l4-4 4 3 5-7" /><path d="M17 5h4v4" /></>,
  stock: <><path d="m12 3 9 5v9l-9 5-9-5V8Z" /><path d="m3 8 9 5 9-5M12 13v9M7.5 5.5l9 5" /></>,
  ia: <><rect x="5" y="5" width="14" height="14" rx="4" /><path d="M9 1v4M15 1v4M9 19v4M15 19v4M1 9h4M1 15h4M19 9h4M19 15h4" /><path d="m13 8-4 5h4l-2 3" /></>,
  chat: <><path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l-2 2v-10A9 9 0 0 1 11 3h1.5a8.5 8.5 0 0 1 8.5 8.5Z" /><path d="M7 9h9M7 13h6" /></>,
  campana: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" /></>,
  cerrar: <path d="m6 6 12 12M18 6 6 18" />,
  abajo: <path d="m6 9 6 6 6-6" />,
  flecha: <path d="M4 12h16m-6-6 6 6-6 6" />,
  buscar: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 5 5" /></>,
  reloj: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  ajustes: <><path d="M3 6h7m4 0h7M3 18h3m4 0h11M3 12h12m4 0h2" /><circle cx="12" cy="6" r="2" /><circle cx="17" cy="12" r="2" /><circle cx="8" cy="18" r="2" /></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  escudo: <><path d="m12 3 8 3v6c0 5-8 10-8 10S4 17 4 12V6Z" /><path d="m8 12 3 3 5-6" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  alerta: <><path d="M10.3 4a2 2 0 0 1 3.4 0L22 18a2 2 0 0 1-1.7 3H3.7A2 2 0 0 1 2 18Z" /><path d="M12 9v4M12 17h.01" /></>,
  enviar: <><path d="m22 2-7 20-4-9-9-4Z" /><path d="m11 13 11-11" /></>,
  chispa: <><path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5Z" /><path d="M20 2v4M18 4h4" /></>,
};

export function Icono({ nombre, className = "", size = 20, style }: { nombre: string; className?: string; size?: number; style?: CSSProperties }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`} style={style}>{caminos[nombre] ?? caminos.alerta}</svg>;
}
