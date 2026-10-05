"use client";

import { useSelectedLayoutSegment } from "next/navigation";
import type { ReactNode } from "react";

/** On mobile the list is hidden when a case is open; on desktop it is always in view. */
export function ListPanel({ children }: { children: ReactNode }) {
  const openDossier = useSelectedLayoutSegment() !== null;
  return (
    <aside
      aria-label="Expedientes"
      className={`${openDossier ? "hidden lg:block" : "block"} lg:sticky lg:top-6 lg:max-h-[calc(100dvh-3rem)] lg:self-start lg:overflow-y-auto lg:rounded-doc lg:border lg:border-line lg:bg-desk`}
    >
      {children}
    </aside>
  );
}

/** The Inbox indicators are hidden on mobile while a case is open. */
export function OnlyWithList({ children }: { children: ReactNode }) {
  const openDossier = useSelectedLayoutSegment() !== null;
  return <div className={openDossier ? "hidden lg:block" : undefined}>{children}</div>;
}
