import { Indicadores } from "@/componentes/control";
import { ListaExpedientes } from "@/componentes/lista-expedientes";
import { PanelLista, SoloConLista } from "@/componentes/panel-lista";
import { api, type ListaAlertas } from "@/lib/api";
import { resumenBandeja } from "@/lib/digest";
import { esDeCartera, formatoPesos } from "@/lib/formato";

export default async function LayoutBandeja({ children }: LayoutProps<"/bandeja">) {
  const [bandeja, digest] = await Promise.all([
    api<ListaAlertas>("/alertas?bandeja=bandeja"),
    api<ListaAlertas>("/alertas?bandeja=digest"),
  ]);
  const resumen = resumenBandeja(bandeja.alertas);
  return (
    <div className="px-0 py-0 lg:px-6 lg:pt-6">
      <SoloConLista>
        <Indicadores items={[
          { nombre: "Decisiones pendientes", valor: String(resumen.pendientes.length),
            detalle: `${resumen.criticas} alta` },
          { nombre: "Dinero en juego", valor: formatoPesos(resumen.enRiesgo), destacado: resumen.enRiesgo > 0,
            detalle: resumen.perdidas > 0 ? `+ ${formatoPesos(resumen.perdidas)} facturados bajo costo` : undefined,
            nota: "Estimado en COP; cada exposición se cuenta una sola vez. Es exposición, no pérdida." },
          { nombre: "En seguimiento", valor: String(resumen.enSeguimiento), detalle: "7 · 30 · 60 días" },
          { nombre: "Aprobadas", valor: String(resumen.aprobadas), nota: "Aprobar genera los borradores y tareas del plan." },
        ]} />
      </SoloConLista>
      <div className="lg:mt-6 lg:grid lg:grid-cols-[380px_minmax(0,1fr)] lg:gap-6">
        <PanelLista>
          <ListaExpedientes
            bandeja={bandeja.alertas}
            // Cartera rutinaria solo en su pestaña; las de cartera que piden decisión sí están en la Bandeja.
            digest={digest.alertas.filter((a) => !esDeCartera(a))}
          />
        </PanelLista>
        <main className="min-w-0 px-4 py-6 lg:px-0 lg:pt-0 lg:pb-10">{children}</main>
      </div>
    </div>
  );
}
