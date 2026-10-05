"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** Collapsible evidence that opens by itself when an annex mark points inside. */
export function Evidence({ number, summary, children }: { number: number; summary: ReactNode; children: ReactNode }) {
  const details = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const open = () => {
      if (!location.hash.startsWith("#anexo-") || !details.current) return;
      details.current.open = true;
      document.getElementById(location.hash.slice(1))?.scrollIntoView({ block: "start" });
    };
    open();
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, []);

  return (
    <details id="evidence" ref={details} className="group scroll-mt-6 border-t border-line-soft">
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 px-5 py-4 hover:bg-desk/60 sm:px-8">
        <span aria-hidden className="figure grid size-7 place-items-center rounded-doc bg-navy-soft text-[14px] text-navy">{number}</span>
        <span className="text-[18px] font-semibold text-ink">Evidencia y trazabilidad</span>
        <span className="hidden text-[14px] text-ink-3 sm:inline">{summary}</span>
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" className="ml-auto text-ink-2 transition-transform duration-200 ease-[var(--ease-exit)] group-open:rotate-180">
          <path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
        </svg>
      </summary>
      <div className="px-5 pb-8 sm:px-8">{children}</div>
    </details>
  );
}
