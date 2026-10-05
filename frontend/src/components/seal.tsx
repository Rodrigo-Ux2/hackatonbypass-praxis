"use client";

import { useEffect, useRef } from "react";

import { dateTimeFormat } from "@/lib/format";

const RECENT_MS = 5000;

/** Record of the decision. It only animates in if the decision has just been made. */
export function Seal({ approved, actor, at }: { approved: boolean; actor: string; at: string }) {
  const record = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (Date.now() - new Date(at).getTime() < RECENT_MS) record.current?.classList.add("appear");
  }, [at]);

  const tone = approved ? "border-success/30 bg-success-soft text-success" : "border-rejection/30 bg-rejection-soft text-rejection";
  return (
    <div ref={record} role="status" className={`flex items-center gap-3 rounded-doc border px-4 py-3 ${tone}`}>
      <svg aria-hidden width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">
        {approved
          ? <path d="m5 10.5 3.2 3L15 6.5" strokeLinecap="round" strokeLinejoin="round" />
          : <path d="m6 6 8 8M14 6l-8 8" strokeLinecap="round" />}
      </svg>
      <p className="text-[15px]">
        <span className="font-semibold">{approved ? "Aprobado" : "Rechazado"}</span>
        <span className="text-ink-2"> por {actor} · {dateTimeFormat(at)}</span>
      </p>
    </div>
  );
}
