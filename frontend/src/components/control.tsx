import type { ReactNode } from "react";

import { Note } from "@/components/labels";
import { Icon } from "@/components/icon";
import { MODULES } from "@/lib/sections";

/** Table container: scrolls horizontally inside itself, never the page. */
export const TABLE_FRAME = "overflow-x-auto rounded-doc border border-line bg-paper";
export const TABLE_HEADER = "border-b border-line bg-desk/70 text-left text-ink-2";
export const FIELD = "mt-1 block min-h-11 rounded-doc border border-line bg-paper px-3 py-2 text-ink";
export const PRIMARY_BUTTON =
  "min-h-11 rounded-doc bg-navy px-5 font-semibold text-paper transition-[background-color,transform] duration-150 ease-[var(--ease-exit)] hover:bg-navy-2 active:scale-[0.98]";

export function ControlHeader({ title, policies, note, area }: { title: string; policies: string[]; note?: string; area?: string }) {
  const areaModule = MODULES.find((m) => m.href === area);
  return (
    <header className="flex flex-wrap items-start gap-x-4 gap-y-3">
      {areaModule && <span className={`grid size-12 shrink-0 place-items-center rounded-2xl color-${areaModule.color}`}><Icon name={areaModule.icon} size={25} /></span>}
      <div className="min-w-0 flex-1 basis-56"><p className="eyebrow">{areaModule?.label ?? "Espacio de trabajo"}</p><h1 className="mt-1.5 font-display text-[30px] leading-tight font-semibold tracking-[-0.04em] sm:text-[34px]">{title}</h1>
      {note && <p className="mt-2 max-w-3xl text-[14px] leading-relaxed text-ink-3">{note}</p>}</div>
      <p className="flex flex-wrap gap-2 sm:ml-auto">
        {policies.map((p) => (
          <span key={p} className="rounded-doc border border-line bg-paper px-2 py-0.5 text-[13px] text-ink-2">{p}</span>
        ))}
      </p>
    </header>
  );
}

export type Indicator = { name: string; value: string; detail?: string; highlighted?: boolean; note?: string };

/** Indicator strip; the highlighted one (money at stake) is amber and takes the full width on mobile. */
export function Indicators({ items }: { items: Indicator[] }) {
  const columns = items.length >= 4 ? "lg:grid-cols-4" : items.length === 3 ? "lg:grid-cols-3" : "lg:grid-cols-2";
  return (
    <dl className={`grid grid-cols-1 gap-4 sm:grid-cols-2 ${columns}`}>
      {items.map((i) => (
        <div key={i.name} className={`surface min-w-0 px-4 py-5 sm:px-5 ${i.highlighted ? "border-amber/30" : ""}`}>
          <dt className="flex items-center gap-1 text-[14px] text-ink-2">{i.name}{i.note && <Note text={i.note} align="left" />}</dt>
          <dd className="figure mt-1 font-display text-[24px] leading-tight font-semibold tracking-[-0.02em] text-ink sm:text-[30px]">
            {i.highlighted ? <span className="text-amber-ink">{i.value}</span> : i.value}
          </dd>
          {i.detail && <dd className="mt-1 text-[13px] text-ink-3">{i.detail}</dd>}
        </div>
      ))}
    </dl>
  );
}

const TONES = {
  situation: { box: "border-line bg-paper", title: "text-ink", name: "Qué está pasando",
    icon: <><circle cx="10" cy="10" r="7" /><path d="M10 9v4.5M10 6.5v.1" strokeLinecap="round" /></> },
  unactioned: { box: "border-rejection/25 bg-rejection-soft", title: "text-rejection", name: "Si no se actúa",
    icon: <path d="M3 5.5 8 11l3-3 6 6.5M13 14.5h4v-4" strokeLinecap="round" strokeLinejoin="round" /> },
  action: { box: "border-success/25 bg-success-soft", title: "text-success", name: "Qué hacer",
    icon: <path d="m5 10.5 3.2 3L15 6.5" strokeLinecap="round" strokeLinejoin="round" /> },
};

function Panel({ tone, note, children }: { tone: keyof typeof TONES; note?: string; children: ReactNode }) {
  const t = TONES[tone];
  return (
    <section aria-label={t.name} className={`rounded-doc border p-5 ${t.box}`}>
      <h2 className={`flex items-center gap-2 text-[15px] font-semibold ${t.title}`}>
        <svg aria-hidden width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75">{t.icon}</svg>
        {t.name}
        {note && <Note text={note} className="ml-auto" align="right" />}
      </h2>
      <div className="mt-3 space-y-2 text-[15px] text-ink-2">{children}</div>
    </section>
  );
}

/** Screen reading in three parts: situation, consequence of not acting and actions the policy requires. */
export function Read({ situation, unactioned, action, unactionedNote }: {
  situation: ReactNode; unactioned: ReactNode; action: ReactNode; unactionedNote?: string;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Panel tone="situation">{situation}</Panel>
      <Panel tone="unactioned" note={unactionedNote}>{unactioned}</Panel>
      <Panel tone="action">{action}</Panel>
    </div>
  );
}

/** Highlighted figure inside a reading panel. */
export function Figure({ children, tone = "ink" }: { children: ReactNode; tone?: "ink" | "rejection" | "success" }) {
  const color = { ink: "text-ink", rejection: "text-rejection", success: "text-success" }[tone];
  return <span className={`figure block font-display text-[26px] leading-tight font-semibold tracking-[-0.02em] ${color}`}>{children}</span>;
}

export function ErrorNotice({ children }: { children: ReactNode }) {
  return <p role="alert" className="rounded-doc border border-rejection/40 bg-rejection-soft p-5 text-rejection">{children}</p>;
}

/** Collapsed calculation rules: available, but out of the way. */
export function Rules({ items }: { items: ReactNode[] }) {
  return (
    <details className="group rounded-doc border border-line bg-paper px-4 py-3 text-[14px] text-ink-2">
      <summary className="cursor-pointer list-none font-semibold text-ink">
        Reglas de cálculo
        <svg aria-hidden width="14" height="14" viewBox="0 0 20 20" className="ml-1 inline transition-transform duration-150 group-open:rotate-180">
          <path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
        </svg>
      </summary>
      <ul className="mt-2 list-disc space-y-1 pl-5">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
    </details>
  );
}

/** A panel datum: figure on the left, short label on the right. */
export function Data({ value, children, tone = "ink" }: { value: ReactNode; children: ReactNode; tone?: "ink" | "rejection" | "success" }) {
  const color = { ink: "text-ink", rejection: "text-rejection", success: "text-success" }[tone];
  return (
    <p className="flex items-baseline justify-between gap-3 border-t border-current/10 pt-2 first:border-0 first:pt-0">
      <span className="text-[14px]">{children}</span>
      <span className={`figure shrink-0 font-semibold ${color}`}>{value}</span>
    </p>
  );
}
