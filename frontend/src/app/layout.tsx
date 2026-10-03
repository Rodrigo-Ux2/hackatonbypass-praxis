import type { Metadata } from "next";
import { Courier_Prime, Source_Sans_3 } from "next/font/google";
import Link from "next/link";

import { BotonAvanzar } from "@/componentes/boton-avanzar";
import { EventosEnVivo } from "@/componentes/eventos-en-vivo";
import { api, type EstadoSimulacion } from "@/lib/api";
import { formatoFechaLarga } from "@/lib/formato";

import "./globals.css";

const texto = Source_Sans_3({ variable: "--font-texto", subsets: ["latin"] });
const maquina = Courier_Prime({ variable: "--font-maquina", subsets: ["latin"], weight: ["400", "700"] });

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
    <html lang="es-CO" className={`${texto.variable} ${maquina.variable} antialiased`}>
      <body className="min-h-dvh">
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-20 focus:bg-papel focus:px-3 focus:py-2"
        >
          Saltar al contenido
        </a>
        <header className="border-b border-linea bg-papel">
          <div className="flex flex-wrap items-center gap-x-8 gap-y-3 px-4 py-3 lg:px-8">
            <Link href="/bandeja" className="text-lg font-bold tracking-[-0.02em] text-tinta no-underline">
              Centinela
            </Link>
            <nav aria-label="Secciones" className="flex flex-wrap gap-6 text-[15px]">
              <Link href="/bandeja" className="text-tinta-2 hover:text-tinta">
                Bandeja
              </Link>
              <Link href="/bitacora" className="text-tinta-2 hover:text-tinta">
                Bitácora
              </Link>
              <Link href="/cartera" className="text-tinta-2 hover:text-tinta">
                Cartera
              </Link>
              <Link href="/inventario" className="text-tinta-2 hover:text-tinta">
                Inventario
              </Link>
              <Link href="/descuentos" className="text-tinta-2 hover:text-tinta">
                Descuentos
              </Link>
              <Link href="/margen" className="text-tinta-2 hover:text-tinta">
                Margen
              </Link>
              <Link href="/chat" className="text-tinta-2 hover:text-tinta">Chat</Link>
              <Link href="/config" className="text-tinta-2 hover:text-tinta">Configuración</Link>
            </nav>
            <div className="ml-auto flex flex-wrap items-center gap-x-6 gap-y-2">
              {simulacion ? (
                <>
                  <p className="flex items-baseline gap-2 text-[15px]">
                    <span className="text-tinta-3">Fecha de corte</span>
                    <time dateTime={simulacion.fecha_simulada} className="font-mono text-tinta">
                      {formatoFechaLarga(simulacion.fecha_simulada)}
                    </time>
                  </p>
                  <BotonAvanzar
                    deshabilitado={simulacion.fecha_simulada >= simulacion.fecha_fin}
                  />
                </>
              ) : (
                <p role="status" className="text-[15px] text-rechazo">
                  Sin conexión con la API de Centinela
                </p>
              )}
              <EventosEnVivo apiUrl={process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"} />
            </div>
          </div>
        </header>
        <div id="contenido">{children}</div>
      </body>
    </html>
  );
}
