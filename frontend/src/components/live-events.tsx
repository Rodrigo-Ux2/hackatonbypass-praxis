"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Chat } from "@/components/chat";
import { Icon } from "@/components/icon";
import { moduleOf } from "@/lib/sections";

export type Notice = { id: string; title: string; type: string; severity: string; version: string };
const KEY = "centinela:notificaciones-leidas:v1";
const EVENTS = ["created_alert", "status_alert", "merged_alert", "verified_result", "updated_report", "reviewed_notification"];
const noticeKey = (a: Notice) => `${a.id}:${a.version}`;

export function LiveEvents({ initial, available }: { initial: Notice[]; available: boolean }) {
  const router = useRouter();
  const route = usePathname();
  // The SSE effect does not reconnect when navigating: it reads the current route from here.
  const currentRoute = useRef(route);
  const [connected, setConnected] = useState(false);
  const [panel, setPanel] = useState<"chat" | "avisos" | null>(null);
  const [read, setRead] = useState<string[]>([]);
  const [mounted, setMounted] = useState(false);
  const [context, setContext] = useState<string>();
  const [startedChat, setStartedChat] = useState(false);
  const buttonChat = useRef<HTMLButtonElement>(null);
  const buttonNotices = useRef<HTMLButtonElement>(null);
  const closeChat = useRef<HTMLButtonElement>(null);
  const closeNotices = useRef<HTMLButtonElement>(null);

  const notices = initial;
  const pending_items = notices.filter((a) => !read.includes(noticeKey(a))).length;

  function mark(items: Notice[]) {
    const next = [...new Set([...read, ...items.map(noticeKey)])].slice(-3000);
    setRead(next);
    try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* Private storage: keep in memory. */ }
  }

  function close() {
    const button = panel === "chat" ? buttonChat : buttonNotices;
    setPanel(null);
    button.current?.focus();
  }

  useEffect(() => {
    function load() {
      setMounted(true);
      try {
        const saved: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
        if (Array.isArray(saved)) setRead(saved.filter((x): x is string => typeof x === "string"));
      } catch { /* A corrupt preference does not prevent receiving notifications. */ }
    }
    queueMicrotask(load);
    const change = (e: StorageEvent) => { if (e.key === KEY) load(); };
    window.addEventListener("storage", change);
    return () => window.removeEventListener("storage", change);
  }, []);

  useEffect(() => { currentRoute.current = route; }, [route]);

  useEffect(() => {
    const source = new EventSource("/api/events");
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = () => {
      clearTimeout(timer);
      timer = setTimeout(() => router.refresh(), 400);
    };
    source.onopen = () => { setConnected(true); refresh(); };
    source.onerror = () => setConnected(false);
    EVENTS.forEach((event) => source.addEventListener(event, refresh));
    // Every model call emits ai_usage (the chat, several per question). Refreshing any other page asks again for its
    // controls and leaves the chat waiting on the API: only the usage panel is refreshed.
    source.addEventListener("ai_usage", () => { if (currentRoute.current.startsWith("/consumo-ia")) refresh(); });
    source.addEventListener("notification", refresh);
    return () => { clearTimeout(timer); source.close(); };
  }, [router]);

  useEffect(() => {
    const open = (event: Event) => {
      const id = (event as CustomEvent<{ alertId?: string }>).detail?.alertId;
      setContext(id);
      setStartedChat(true);
      setPanel("chat");
    };
    window.addEventListener("centinela:abrir-chat", open);
    return () => window.removeEventListener("centinela:abrir-chat", open);
  }, []);

  useEffect(() => {
    if (!panel) return;
    (panel === "chat" ? closeChat : closeNotices).current?.focus();
    const keyboard = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      setPanel(null);
      (panel === "chat" ? buttonChat : buttonNotices).current?.focus();
    };
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  }, [panel]);

  function toggleChat() {
    if (panel === "chat") { close(); return; }
    if (!startedChat) {
      setContext(route.startsWith("/bandeja/") ? decodeURIComponent(route.split("/")[2]) : undefined);
      setStartedChat(true);
    }
    setPanel("chat");
  }

  return <>
    <p className="flex items-center gap-2 text-[12px] text-ink-3" role="status"><span aria-hidden className={`size-1.5 rounded-full ${connected ? "bg-accent" : "bg-ink-3"}`} />{connected ? "En vivo" : "Reconectando"}</p>
    {mounted && createPortal(<div className="fixed right-4 bottom-[max(16px,env(safe-area-inset-bottom))] z-50 flex flex-col items-end gap-3 sm:right-6 sm:bottom-6">
      <section id="asistente-flotante" role="dialog" aria-label="Asistente Centinela" hidden={panel !== "chat"} className={`floating-panel appear flex-col ${panel === "chat" ? "flex" : "hidden"}`}>
        <header className="flex shrink-0 items-center gap-3 border-b border-line-soft p-4">
          <span className="grid size-10 place-items-center rounded-xl bg-accent-soft text-accent"><Icon name="chispa" size={23} /></span>
          <div className="flex-1"><h2 className="font-display text-[16px] font-semibold">Asistente Centinela</h2><p className="text-[11px] text-ink-3">Respuestas con evidencia · Solo lectura</p></div>
          <button ref={closeChat} type="button" onClick={close} aria-label="Minimizar chat" className="utility-button"><Icon name="below" size={19} /></button>
        </header>
        {context && <div className="flex items-center gap-2 bg-accent-soft px-4 py-2 text-[12px] text-accent"><span className="min-w-0 flex-1 truncate">Expediente {context}</span><button type="button" className="min-h-8 underline" onClick={() => setContext(undefined)}>Quitar contexto</button></div>}
        <Chat compact visible={panel === "chat"} alertId={context} />
      </section>
      <section id="notificaciones-flotantes" role="dialog" aria-label="Notificaciones" hidden={panel !== "avisos"} className={`floating-panel appear flex-col ${panel === "avisos" ? "flex" : "hidden"}`}>
        <header className="flex shrink-0 items-center gap-3 border-b border-line-soft p-4"><span className="grid size-10 place-items-center rounded-xl bg-desk text-ink-2"><Icon name="campaign" /></span><div className="flex-1"><h2 className="font-display text-[16px] font-semibold">Notificaciones</h2><p className="text-[12px] text-ink-3">{pending_items} sin leer</p></div><button ref={closeNotices} type="button" onClick={close} aria-label="Contraer notificaciones" className="utility-button"><Icon name="below" /></button></header>
        {!!notices.length && <div className="flex items-center justify-between border-b border-line-soft px-4 py-2"><span className="text-[11px] text-ink-3">Alertas y avisos del negocio</span><button type="button" disabled={!pending_items} onClick={() => mark(notices)} className="min-h-8 text-[12px] font-semibold text-accent disabled:text-ink-3">Marcar como leídas</button></div>}
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
          {notices.length ? <ul className="divide-y divide-line-soft">{notices.map((a) => {
            const isRead = read.includes(noticeKey(a));
            return <li key={a.id}><Link href={`/bandeja/${encodeURIComponent(a.id)}`} onClick={() => { mark([a]); setPanel(null); }} className={`flex items-start gap-3 p-4 hover:bg-desk ${isRead ? "" : "bg-accent-soft/35"}`}><span className={`mt-1.5 size-2 shrink-0 rounded-full ${isRead ? "bg-line" : "bg-accent"}`} /><span className="min-w-0 flex-1"><span className="block text-[11px] font-semibold text-accent">{moduleOf(a.type)?.name ?? "Actividad"} · {a.severity}</span><span className="mt-1 block text-[13px] leading-relaxed text-ink">{a.title}</span><span className="mt-2 block text-[11px] text-ink-3">Ver expediente →</span></span></Link></li>;
          })}</ul> : <div className="flex h-full flex-col items-center justify-center p-8 text-center"><Icon name="campaign" size={32} className="text-ink-3" /><p className="mt-4 font-semibold">{available ? "No tienes notificaciones" : "Sin conexión con las alertas"}</p><p className="mt-2 text-[13px] text-ink-3">{available ? "Los nuevos avisos aparecerán aquí. Puedes seguir trabajando." : "Los avisos se cargarán cuando la API vuelva a estar disponible."}</p></div>}
        </div>
        <p className="border-t border-line-soft px-4 py-3 text-[11px] text-ink-3">Leer un aviso no aprueba ni cierra su expediente.</p>
      </section>
      <div className="flex items-center gap-3">
        <button ref={buttonNotices} type="button" className={`bubble relative bg-paper text-ink ${panel === "avisos" ? "ring-2 ring-accent/30" : ""}`} aria-label={`Notificaciones, ${pending_items} sin leer`} aria-controls="notificaciones-flotantes" aria-expanded={panel === "avisos"} onClick={() => panel === "avisos" ? close() : setPanel("avisos")}>
          <Icon name={panel === "avisos" ? "below" : "campaign"} size={21} />
          {pending_items > 0 && <span className="figure absolute -top-1.5 -right-1.5 grid min-w-5 place-items-center rounded-full border-2 border-paper bg-rejection px-1 py-0.5 text-[10px] font-bold text-white">{pending_items > 99 ? "99+" : pending_items}</span>}
        </button>
        <button ref={buttonChat} type="button" className="bubble border-accent bg-accent px-4 text-white hover:bg-accent/90" aria-label={panel === "chat" ? "Contraer chat" : "Abrir chat"} aria-controls="asistente-flotante" aria-expanded={panel === "chat"} onClick={toggleChat}><Icon name={panel === "chat" ? "below" : "chat"} size={22} /><span className="hidden text-[13px] font-semibold sm:inline">Asistente</span></button>
      </div>
      <span className="sr-only" role="status" aria-live="polite">{pending_items > 0 ? `${pending_items} notificaciones sin leer` : ""}</span>
    </div>, document.body)}
  </>;
}
