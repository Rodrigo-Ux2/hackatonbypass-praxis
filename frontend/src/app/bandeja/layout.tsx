import { ListaExpedientes } from "@/componentes/lista-expedientes";
import { PanelLista, SoloConLista } from "@/componentes/panel-lista";
import { api, type ListaAlertas } from "@/lib/api";
import { resumenBandeja } from "@/lib/digest";
import { esDeCartera, formatoPesos } from "@/lib/formato";

function Indicador({ nombre, valor, detalle, destacado = false }: { nombre: string; valor: string; detalle: string; destacado?: boolean }) {
  return (
    <div className={`px-4 py-4 sm:px-5 ${destacado ? "order-first col-span-2 lg:order-none lg:col-span-1" : ""}`}>
      <dt className="text-[14px] text-tinta-2">{nombre}</dt>
      <dd className="cifra mt-1 font-display text-[24px] leading-tight font-semibold tracking-[-0.02em] text-tinta sm:text-[30px]">
        {destacado ? <span className="rounded-doc bg-ambar px-1.5 text-marino">{valor}</span> : valor}
      </dd>
      <dd className="mt-1 text-[13px] text-tinta-3">{detalle}</dd>
    </div>
  );
}

export default async function LayoutBandeja({ children }: LayoutProps<"/bandeja">) {
  const [bandeja, digest] = await Promise.all([
    api<ListaAlertas>("/alertas?bandeja=bandeja"),
    api<ListaAlertas>("/alertas?bandeja=digest"),
  ]);
  const resumen = resumenBandeja(bandeja.alertas);
  return (
    <div className="px-0 py-0 lg:px-6 lg:pt-6">
      <SoloConLista>
      <dl className="grid grid-cols-2 divide-linea-suave border-b border-linea bg-papel lg:grid-cols-4 lg:divide-x lg:rounded-doc lg:border">
        <Indicador nombre="Decisiones pendientes" valor={String(resumen.pendientes.length)}
          detalle={resumen.criticas === 1 ? "1 de severidad alta" : `${resumen.criticas} de severidad alta`} />
        <Indicador nombre="Dinero en juego" valor={formatoPesos(resumen.enRiesgo)} destacado={resumen.enRiesgo > 0}
          detalle={resumen.perdidas > 0 ? `más ${formatoPesos(resumen.perdidas)} de pérdida facturada` : "COP estimados, sin duplicar exposiciones"} />
        <Indicador nombre="En seguimiento" valor={String(resumen.enSeguimiento)} detalle="Revisión a 7, 30 y 60 días" />
        <Indicador nombre="Aprobadas" valor={String(resumen.aprobadas)} detalle="Solo borradores sandbox" />
      </dl>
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
