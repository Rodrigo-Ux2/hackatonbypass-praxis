"use client";

import { useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icon";

export function UpdateView() {
  const router = useRouter();
  const [pending, start] = useTransition();
  return <button type="button" disabled={pending} onClick={() => start(() => router.refresh())} className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-line bg-paper px-4 text-[13px] font-semibold text-ink-2 hover:bg-desk disabled:opacity-50"><Icon name="clock" size={16} />{pending ? "Actualizando…" : "Actualizar"}</button>;
}
