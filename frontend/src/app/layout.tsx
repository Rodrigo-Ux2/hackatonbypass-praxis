import type { Metadata } from "next";
import { Source_Sans_3, Space_Grotesk } from "next/font/google";

import { BotonAvanzar } from "@/componentes/boton-avanzar";
import { EventosEnVivo } from "@/componentes/eventos-en-vivo";
import { Navegacion, TituloSeccion } from "@/componentes/navegacion";
import { api, type EstadoSimulacion } from "@/lib/api";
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
  const simulacion = await estadoSimulacion();
  return (
    <html lang="es-CO" className={`${texto.variable} ${titular.variable} antialiased`}>
      <body className="min-h-dvh lg:grid lg:grid-cols-[240px_minmax(0,1fr)]">
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-20 focus:rounded-doc focus:bg-papel focus:px-3 focus:py-2"
        >
          Saltar al contenido
        </a>
        <Navegacion />
        <div className="min-w-0">
          <header className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-linea bg-papel px-4 py-3 lg:px-8">
            <TituloSeccion />
            <div className="ml-auto flex flex-wrap items-center gap-x-4 gap-y-2">
              <EventosEnVivo apiUrl={process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"} />
              {simulacion ? (
                <>
                  <p className="flex min-h-11 items-center gap-2 rounded-doc border border-linea px-3 text-[15px]">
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
            </div>
          </header>
          <div id="contenido">{children}</div>
        </div>
      </body>
    </html>
  );
}
