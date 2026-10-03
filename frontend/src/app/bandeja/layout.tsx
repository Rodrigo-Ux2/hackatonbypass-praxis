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
            detalle: resumen.criticas === 1 ? "1 de severidad alta" : `${resumen.criticas} de severidad alta` },
          { nombre: "Dinero en juego", valor: formatoPesos(resumen.enRiesgo), destacado: resumen.enRiesgo > 0,
            detalle: resumen.perdidas > 0 ? `más ${formatoPesos(resumen.perdidas)} de pérdida facturada` : "COP estimados, sin duplicar exposiciones" },
          { nombre: "En seguimiento", valor: String(resumen.enSeguimiento), detalle: "Revisión a 7, 30 y 60 días" },
          { nombre: "Aprobadas", valor: String(resumen.aprobadas), detalle: "Solo borradores sandbox" },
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
