import { EnlaceChatAnterior } from "@/componentes/abrir-chat";

export default async function PaginaChat({ searchParams }: PageProps<"/chat">) {
  const { alerta } = await searchParams;
  return <EnlaceChatAnterior alertId={typeof alerta === "string" ? alerta : undefined} />;
}
