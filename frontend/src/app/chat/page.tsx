import Link from "next/link";

import { Chat } from "@/componentes/chat";
import { CabeceraControl } from "@/componentes/control";

export default async function PaginaChat({ searchParams }: PageProps<"/chat">) {
  const { alerta } = await searchParams;
  const alertId = typeof alerta === "string" ? alerta : undefined;
  return <main className="mx-auto max-w-[880px] px-4 py-8 lg:px-8">
    <CabeceraControl titulo="Consultar con evidencia" politicas={["Solo lectura"]}>
      Pregunte por actividad, cartera, ventas, margen por línea o descuentos. Cada respuesta indica el corte y las
      consultas que la respaldan.
    </CabeceraControl>
    {alertId && <p className="mt-4 flex flex-wrap items-center gap-2 rounded-doc bg-marino-suave px-4 py-2 text-[15px]">
      Contexto: <Link className="font-semibold text-marino underline" href={`/bandeja/${encodeURIComponent(alertId)}`}>{alertId}</Link>
      <Link className="ml-auto text-tinta-2 underline" href="/chat">Quitar contexto</Link></p>}
    <Chat key={alertId ?? "general"} alertId={alertId} />
  </main>;
}
