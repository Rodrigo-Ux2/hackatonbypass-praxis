import type { Metadata } from "next";
import Link from "next/link";
import { Source_Sans_3, Space_Grotesk } from "next/font/google";

import { BotonAvanzar } from "@/componentes/boton-avanzar";
import { EventosEnVivo } from "@/componentes/eventos-en-vivo";
import { Navegacion, TituloSeccion } from "@/componentes/navegacion";
import { Icono } from "@/componentes/icono";
import { api, type EstadoSimulacion, type ListaAlertas } from "@/lib/api";
import { MODULOS, pendiente } from "@/lib/secciones";
import { formatoFechaLarga } from "@/lib/formato";

import "./globals.css";

const texto = Source_Sans_3({ variable: "--font-texto", subsets: ["latin"] });
const titular = Space_Grotesk({ variable: "--font-titular", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Centinela",
  description: "Bandeja de decisiones: problemas del negocio explicados con evidencia y listos para aprobar.",
};

async function estadoSimulacion(): Promise<EstadoSimulacion | null> {
  try {
    return await api<EstadoSimulacion>("/simulacion");
  } catch {
    return null;
  }
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const [simulacion, lista] = await Promise.all([estadoSimulacion(), api<ListaAlertas>("/alertas").catch(() => null)]);
  const alertas = lista?.alertas ?? [];
  const referencias = alertas.map(({ alert_id, tipo }) => ({ alert_id, tipo }));
  const activas = alertas.filter(pendiente);
  const conteos = Object.fromEntries(MODULOS.map((m) => [m.href, activas.filter((a) => (m.tipos as readonly string[]).includes(a.tipo)).length]));
  const avisos = [...activas].sort((a, b) => b.creada_en.localeCompare(a.creada_en)).map((a) => ({ id: a.alert_id, titulo: a.titulo, tipo: a.tipo, severidad: a.severidad, version: `${a.creada_en}:${a.estado}:${a.informe?.generado_en ?? a.titulo}` }));
  return (
    <html lang="es-CO" className={`${texto.variable} ${titular.variable} antialiased`}>
      <body className="min-h-dvh lg:grid lg:grid-cols-[252px_minmax(0,1fr)]">
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-20 focus:rounded-doc focus:bg-papel focus:px-3 focus:py-2"
        >
          Saltar al contenido
        </a>
        <Navegacion alertas={referencias} conteos={conteos} />
        <div className="min-w-0">
          <header className="flex min-h-[76px] flex-wrap items-center gap-x-6 gap-y-3 border-b border-linea bg-papel px-4 py-3 lg:px-8">
            <TituloSeccion alertas={referencias} />
            <div className="ml-auto flex flex-wrap items-center gap-x-4 gap-y-2">
              <EventosEnVivo apiUrl={process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"} iniciales={avisos} disponibles={lista !== null} />
              {simulacion ? (
                <>
                  <p className="flex min-h-10 items-center gap-2 rounded-doc border border-linea px-3 text-[12px]">
                    <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="text-tinta-2">
                      <circle cx="10" cy="10" r="7" />
                      <path d="M10 6v4l2.5 2" strokeLinecap="round" />
                    </svg>
                    <span className="sr-only">Fecha de corte</span>
                    <time dateTime={simulacion.fecha_simulada} className="cifra font-semibold text-tinta">
                      {formatoFechaLarga(simulacion.fecha_simulada)}
                    </time>
                  </p>
                  <BotonAvanzar deshabilitado={simulacion.fecha_simulada >= simulacion.fecha_fin} />
                </>
              ) : (
                <p role="status" className="text-[15px] text-rechazo">
                  Sin conexión con la API de Centinela
                </p>
              )}
              <div className="flex items-center border-l border-linea pl-2">
                <Link href="/bitacora" className="boton-util" aria-label="Bitácora" title="Bitácora"><Icono nombre="reloj" size={18} /></Link>
                <Link href="/config" className="boton-util" aria-label="Configuración" title="Configuración"><Icono nombre="ajustes" size={18} /></Link>
              </div>
            </div>
          </header>
          <div id="contenido" className="pb-24">{children}</div>
        </div>
      </body>
    </html>
  );
}
