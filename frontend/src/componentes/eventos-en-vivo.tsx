"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Chat } from "@/componentes/chat";
import { Icono } from "@/componentes/icono";
import { moduloDe } from "@/lib/secciones";

export type Aviso = { id: string; titulo: string; tipo: string; severidad: string; version: string };
const CLAVE = "centinela:notificaciones-leidas:v1";
const EVENTOS = ["alerta_creada", "alerta_estado", "alerta_fusionada", "resultado_verificado", "informe_actualizado", "notificacion_revisada"];
const claveAviso = (a: Aviso) => `${a.id}:${a.version}`;

export function EventosEnVivo({ iniciales, disponibles }: { iniciales: Aviso[]; disponibles: boolean }) {
  const router = useRouter();
  const ruta = usePathname();
  // El efecto de SSE no se reconecta al navegar: lee la ruta actual desde aquí.
  const rutaActual = useRef(ruta);
  const [conectado, setConectado] = useState(false);
  const [panel, setPanel] = useState<"chat" | "avisos" | null>(null);
  const [leidas, setLeidas] = useState<string[]>([]);
  const [montado, setMontado] = useState(false);
  const [contexto, setContexto] = useState<string>();
  const [chatIniciado, setChatIniciado] = useState(false);
  const chatBoton = useRef<HTMLButtonElement>(null);
  const avisosBoton = useRef<HTMLButtonElement>(null);
  const cerrarChat = useRef<HTMLButtonElement>(null);
  const cerrarAvisos = useRef<HTMLButtonElement>(null);

  const avisos = iniciales;
  const pendientes = avisos.filter((a) => !leidas.includes(claveAviso(a))).length;

  function marcar(items: Aviso[]) {
    const siguientes = [...new Set([...leidas, ...items.map(claveAviso)])].slice(-3000);
    setLeidas(siguientes);
    try { localStorage.setItem(CLAVE, JSON.stringify(siguientes)); } catch { /* Almacenamiento privado: conservar en memoria. */ }
  }

  function cerrar() {
    const boton = panel === "chat" ? chatBoton : avisosBoton;
    setPanel(null);
    boton.current?.focus();
  }

  useEffect(() => {
    function cargar() {
      setMontado(true);
      try {
        const guardadas: unknown = JSON.parse(localStorage.getItem(CLAVE) ?? "[]");
        if (Array.isArray(guardadas)) setLeidas(guardadas.filter((x): x is string => typeof x === "string"));
      } catch { /* Una preferencia corrupta no impide recibir notificaciones. */ }
    }
    queueMicrotask(cargar);
    const cambio = (e: StorageEvent) => { if (e.key === CLAVE) cargar(); };
    window.addEventListener("storage", cambio);
    return () => window.removeEventListener("storage", cambio);
  }, []);

  useEffect(() => { rutaActual.current = ruta; }, [ruta]);

  useEffect(() => {
    const fuente = new EventSource("/api/eventos");
    let refresco: ReturnType<typeof setTimeout> | undefined;
    const refrescar = () => {
      clearTimeout(refresco);
      refresco = setTimeout(() => router.refresh(), 400);
    };
    fuente.onopen = () => { setConectado(true); refrescar(); };
    fuente.onerror = () => setConectado(false);
    EVENTOS.forEach((evento) => fuente.addEventListener(evento, refrescar));
    // Cada llamada a un modelo emite consumo_ia (el chat, varias por pregunta). Refrescar cualquier otra página
    // vuelve a pedir sus controles y deja al chat esperando en la API: solo se refresca el panel de consumo.
    fuente.addEventListener("consumo_ia", () => { if (rutaActual.current.startsWith("/consumo-ia")) refrescar(); });
    fuente.addEventListener("notificacion", refrescar);
    return () => { clearTimeout(refresco); fuente.close(); };
  }, [router]);

  useEffect(() => {
    const abrir = (event: Event) => {
      const id = (event as CustomEvent<{ alertId?: string }>).detail?.alertId;
      setContexto(id);
      setChatIniciado(true);
      setPanel("chat");
    };
    window.addEventListener("centinela:abrir-chat", abrir);
    return () => window.removeEventListener("centinela:abrir-chat", abrir);
  }, []);

  useEffect(() => {
    if (!panel) return;
    (panel === "chat" ? cerrarChat : cerrarAvisos).current?.focus();
    const teclado = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      event.preventDefault();
      setPanel(null);
      (panel === "chat" ? chatBoton : avisosBoton).current?.focus();
    };
    window.addEventListener("keydown", teclado);
    return () => window.removeEventListener("keydown", teclado);
  }, [panel]);

  function alternarChat() {
    if (panel === "chat") { cerrar(); return; }
    if (!chatIniciado) {
      setContexto(ruta.startsWith("/bandeja/") ? decodeURIComponent(ruta.split("/")[2]) : undefined);
      setChatIniciado(true);
    }
    setPanel("chat");
  }

  return <>
    <p className="flex items-center gap-2 text-[12px] text-tinta-3" role="status"><span aria-hidden className={`size-1.5 rounded-full ${conectado ? "bg-acento" : "bg-tinta-3"}`} />{conectado ? "En vivo" : "Reconectando"}</p>
    {montado && createPortal(<div className="fixed right-4 bottom-[max(16px,env(safe-area-inset-bottom))] z-50 flex flex-col items-end gap-3 sm:right-6 sm:bottom-6">
      <section id="asistente-flotante" role="dialog" aria-label="Asistente Centinela" hidden={panel !== "chat"} className={`panel-flotante aparecer flex-col ${panel === "chat" ? "flex" : "hidden"}`}>
        <header className="flex shrink-0 items-center gap-3 border-b border-linea-suave p-4">
          <span className="grid size-10 place-items-center rounded-xl bg-acento-suave text-acento"><Icono nombre="chispa" size={23} /></span>
          <div className="flex-1"><h2 className="font-display text-[16px] font-semibold">Asistente Centinela</h2><p className="text-[11px] text-tinta-3">Respuestas con evidencia · Solo lectura</p></div>
          <button ref={cerrarChat} type="button" onClick={cerrar} aria-label="Minimizar chat" className="boton-util"><Icono nombre="abajo" size={19} /></button>
        </header>
        {contexto && <div className="flex items-center gap-2 bg-acento-suave px-4 py-2 text-[12px] text-acento"><span className="min-w-0 flex-1 truncate">Expediente {contexto}</span><button type="button" className="min-h-8 underline" onClick={() => setContexto(undefined)}>Quitar contexto</button></div>}
        <Chat compacto visible={panel === "chat"} alertId={contexto} />
      </section>
      <section id="notificaciones-flotantes" role="dialog" aria-label="Notificaciones" hidden={panel !== "avisos"} className={`panel-flotante aparecer flex-col ${panel === "avisos" ? "flex" : "hidden"}`}>
        <header className="flex shrink-0 items-center gap-3 border-b border-linea-suave p-4"><span className="grid size-10 place-items-center rounded-xl bg-escritorio text-tinta-2"><Icono nombre="campana" /></span><div className="flex-1"><h2 className="font-display text-[16px] font-semibold">Notificaciones</h2><p className="text-[12px] text-tinta-3">{pendientes} sin leer</p></div><button ref={cerrarAvisos} type="button" onClick={cerrar} aria-label="Contraer notificaciones" className="boton-util"><Icono nombre="abajo" /></button></header>
        {!!avisos.length && <div className="flex items-center justify-between border-b border-linea-suave px-4 py-2"><span className="text-[11px] text-tinta-3">Alertas y avisos del negocio</span><button type="button" disabled={!pendientes} onClick={() => marcar(avisos)} className="min-h-8 text-[12px] font-semibold text-acento disabled:text-tinta-3">Marcar como leídas</button></div>}
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
          {avisos.length ? <ul className="divide-y divide-linea-suave">{avisos.map((a) => {
            const leida = leidas.includes(claveAviso(a));
            return <li key={a.id}><Link href={`/bandeja/${encodeURIComponent(a.id)}`} onClick={() => { marcar([a]); setPanel(null); }} className={`flex items-start gap-3 p-4 hover:bg-escritorio ${leida ? "" : "bg-acento-suave/35"}`}><span className={`mt-1.5 size-2 shrink-0 rounded-full ${leida ? "bg-linea" : "bg-acento"}`} /><span className="min-w-0 flex-1"><span className="block text-[11px] font-semibold text-acento">{moduloDe(a.tipo)?.nombre ?? "Actividad"} · {a.severidad}</span><span className="mt-1 block text-[13px] leading-relaxed text-tinta">{a.titulo}</span><span className="mt-2 block text-[11px] text-tinta-3">Ver expediente →</span></span></Link></li>;
          })}</ul> : <div className="flex h-full flex-col items-center justify-center p-8 text-center"><Icono nombre="campana" size={32} className="text-tinta-3" /><p className="mt-4 font-semibold">{disponibles ? "No tienes notificaciones" : "Sin conexión con las alertas"}</p><p className="mt-2 text-[13px] text-tinta-3">{disponibles ? "Los nuevos avisos aparecerán aquí. Puedes seguir trabajando." : "Los avisos se cargarán cuando la API vuelva a estar disponible."}</p></div>}
        </div>
        <p className="border-t border-linea-suave px-4 py-3 text-[11px] text-tinta-3">Leer un aviso no aprueba ni cierra su expediente.</p>
      </section>
      <div className="flex items-center gap-3">
        <button ref={avisosBoton} type="button" className={`burbuja relative bg-papel text-tinta ${panel === "avisos" ? "ring-2 ring-acento/30" : ""}`} aria-label={`Notificaciones, ${pendientes} sin leer`} aria-controls="notificaciones-flotantes" aria-expanded={panel === "avisos"} onClick={() => panel === "avisos" ? cerrar() : setPanel("avisos")}>
          <Icono nombre={panel === "avisos" ? "abajo" : "campana"} size={21} />
          {pendientes > 0 && <span className="cifra absolute -top-1.5 -right-1.5 grid min-w-5 place-items-center rounded-full border-2 border-papel bg-rechazo px-1 py-0.5 text-[10px] font-bold text-white">{pendientes > 99 ? "99+" : pendientes}</span>}
        </button>
        <button ref={chatBoton} type="button" className="burbuja border-acento bg-acento px-4 text-white hover:bg-acento/90" aria-label={panel === "chat" ? "Contraer chat" : "Abrir chat"} aria-controls="asistente-flotante" aria-expanded={panel === "chat"} onClick={alternarChat}><Icono nombre={panel === "chat" ? "abajo" : "chat"} size={22} /><span className="hidden text-[13px] font-semibold sm:inline">Asistente</span></button>
      </div>
      <span className="sr-only" role="status" aria-live="polite">{pendientes > 0 ? `${pendientes} notificaciones sin leer` : ""}</span>
    </div>, document.body)}
  </>;
}
