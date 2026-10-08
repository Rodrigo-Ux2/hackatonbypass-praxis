import type { Metadata } from "next";
import Link from "next/link";
import { Source_Sans_3, Space_Grotesk } from "next/font/google";

import { UpdateButton } from "@/components/update-button";
import { LiveEvents } from "@/components/live-events";
import { Navigation, SectionTitle } from "@/components/navigation";
import { Icon } from "@/components/icon";
import { api, type SimulationStatus, type AlertsList } from "@/lib/api";
import { MODULES, pending } from "@/lib/sections";
import { longDateFormat } from "@/lib/format";

import "./globals.css";

const text = Source_Sans_3({ variable: "--font-body", subsets: ["latin"] });
const headline = Space_Grotesk({ variable: "--font-headline", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Centinela",
  description: "Bandeja de decisiones: problemas del negocio explicados con evidencia y listos para aprobar.",
};

async function simulationStatus(): Promise<SimulationStatus | null> {
  try {
    return await api<SimulationStatus>("/simulation");
  } catch {
    return null;
  }
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const [simulation, list_price] = await Promise.all([simulationStatus(), api<AlertsList>("/alerts").catch(() => null)]);
  const alerts = list_price?.alerts ?? [];
  const references = alerts.map(({ alert_id, type }) => ({ alert_id, type }));
  const active = alerts.filter(pending);
  const counts = Object.fromEntries(MODULES.map((m) => [m.href, active.filter((a) => (m.types as readonly string[]).includes(a.type)).length]));
  const notices = [...active].sort((a, b) => b.created_at.localeCompare(a.created_at)).map((a) => ({ id: a.alert_id, title: a.title, type: a.type, severity: a.severity, version: `${a.created_at}:${a.status}:${a.report?.generated_at ?? a.title}` }));
  return (
    // Browser extensions add classes to <html> before hydration; only this element's attributes are exempt.
    <html lang="es-CO" className={`${text.variable} ${headline.variable} antialiased`} suppressHydrationWarning>
      <body className="min-h-dvh lg:grid lg:grid-cols-[252px_minmax(0,1fr)]">
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-20 focus:rounded-doc focus:bg-paper focus:px-3 focus:py-2"
        >
          Saltar al contenido
        </a>
        <Navigation alerts={references} counts={counts} />
        <div className="min-w-0">
          <header className="flex min-h-[76px] flex-wrap items-center gap-x-6 gap-y-3 border-b border-line bg-paper px-4 py-3 lg:px-8">
            <SectionTitle alerts={references} />
            <div className="ml-auto flex flex-wrap items-center gap-x-4 gap-y-2">
              <LiveEvents initial={notices} available={list_price !== null} />
              {simulation ? (
                <>
                  <p className="flex min-h-10 items-center gap-2 rounded-doc border border-line px-3 text-[12px]">
                    <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5" className="text-ink-2">
                      <circle cx="10" cy="10" r="7" />
                      <path d="M10 6v4l2.5 2" strokeLinecap="round" />
                    </svg>
                    <span className="text-ink-3">Datos al</span>
                    <time dateTime={simulation.simulated_date} className="figure font-semibold text-ink">
                      {longDateFormat(simulation.simulated_date)}
                    </time>
                  </p>
                  <UpdateButton />
                </>
              ) : (
                <p role="status" className="text-[15px] text-rejection">
                  Sin conexión con la API de Centinela
                </p>
              )}
              <div className="flex items-center border-l border-line pl-2">
                <Link href="/bitacora" className="utility-button" aria-label="Bitácora" title="Bitácora"><Icon name="clock" size={18} /></Link>
                <Link href="/config" className="utility-button" aria-label="Configuración" title="Configuración"><Icon name="adjustments" size={18} /></Link>
              </div>
            </div>
          </header>
          <div id="contenido" className="pb-24">{children}</div>
        </div>
      </body>
    </html>
  );
}
