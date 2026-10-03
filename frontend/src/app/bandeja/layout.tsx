import { ListaExpedientes } from "@/componentes/lista-expedientes";
import { PanelLista } from "@/componentes/panel-lista";
import { api, type ListaAlertas } from "@/lib/api";
import { esDeCartera } from "@/lib/formato";

export default async function LayoutBandeja({ children }: LayoutProps<"/bandeja">) {
  const [bandeja, digest] = await Promise.all([
    api<ListaAlertas>("/alertas?bandeja=bandeja"),
    api<ListaAlertas>("/alertas?bandeja=digest"),
  ]);
  return (
    <div className="lg:grid lg:grid-cols-[400px_minmax(0,1fr)]">
      <PanelLista>
        <ListaExpedientes
          bandeja={bandeja.alertas}
          // Cartera rutinaria solo en su pestaña; las de cartera que piden decisión sí están en la Bandeja.
          digest={digest.alertas.filter((a) => !esDeCartera(a))}
        />
      </PanelLista>
      <main className="min-w-0 px-4 py-6 lg:px-10 lg:py-10">{children}</main>
    </div>
  );
}
