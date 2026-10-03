import Link from "next/link";
import { Chat } from "@/componentes/chat";

export default async function PaginaChat({ searchParams }: PageProps<"/chat">) {
  const { alerta } = await searchParams;
  const alertId = typeof alerta === "string" ? alerta : undefined;
  return <main className="mx-auto max-w-4xl p-6 lg:p-10">
    <h1 className="text-3xl font-semibold">Consultar con evidencia</h1>
    <p className="mt-3 text-tinta-2">Pregunte por actividad, cartera, ventas, margen por línea o descuentos. Las respuestas incluyen el corte y las consultas que las respaldan. El chat es de solo lectura.</p>
    {alertId && <p className="mt-3">Contexto: <Link className="underline" href={`/bandeja/${encodeURIComponent(alertId)}`}>{alertId}</Link> · <Link className="underline" href="/chat">Quitar contexto</Link></p>}
    <Chat key={alertId ?? "general"} alertId={alertId} />
  </main>;
}
