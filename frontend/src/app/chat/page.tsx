import { PreviousChatLink } from "@/components/open-chat";

export default async function ChatPage({ searchParams }: PageProps<"/chat">) {
  const { alerta: alert } = await searchParams;
  return <PreviousChatLink alertId={typeof alert === "string" ? alert : undefined} />;
}
