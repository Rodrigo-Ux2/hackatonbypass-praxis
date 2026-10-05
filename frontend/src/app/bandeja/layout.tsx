import { Indicators } from "@/components/control";
import { DossiersList } from "@/components/dossiers-list";
import { ListPanel, OnlyWithList } from "@/components/list-panel";
import { api, type AlertsList } from "@/lib/api";
import { inboxSummary } from "@/lib/digest";
import { receivablesIs, currencyFormat } from "@/lib/format";

export default async function LayoutInbox({ children }: LayoutProps<"/bandeja">) {
  const [inbox, digest] = await Promise.all([
    api<AlertsList>("/alerts?inbox=inbox"),
    api<AlertsList>("/alerts?inbox=digest"),
  ]);
  const summary = inboxSummary(inbox.alerts);
  return (
    <div className="px-0 py-0 lg:px-6 lg:pt-6">
      <OnlyWithList>
        <Indicators items={[
          { name: "Decisiones pendientes", value: String(summary.pending_items.length),
            detail: `${summary.critical} alta` },
          { name: "Dinero en juego", value: currencyFormat(summary.atRisk), highlighted: summary.atRisk > 0,
            detail: summary.losses > 0 ? `+ ${currencyFormat(summary.losses)} facturados bajo costo` : undefined,
            note: "Estimado en COP; cada exposición se cuenta una sola vez. Es exposición, no pérdida." },
          { name: "En seguimiento", value: String(summary.inFollowUp), detail: "7 · 30 · 60 días" },
          { name: "Aprobadas", value: String(summary.approved), note: "Aprobar genera los borradores y tareas del plan." },
        ]} />
      </OnlyWithList>
      <div className="lg:mt-6 lg:grid lg:grid-cols-[380px_minmax(0,1fr)] lg:gap-6">
        <ListPanel>
          <DossiersList
            inbox={inbox.alerts}
            // Routine receivables only in their own tab; receivables that need a decision are in the Inbox.
            digest={digest.alerts.filter((a) => !receivablesIs(a))}
          />
        </ListPanel>
        <main className="min-w-0 px-4 py-6 lg:px-0 lg:pt-0 lg:pb-10">{children}</main>
      </div>
    </div>
  );
}
