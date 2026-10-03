import { api } from "@/lib/api";
import type { components } from "@/lib/api-tipos";

export default async function Configuracion() {
  const config = await api<components["schemas"]["ConfiguracionDemo"]>("/config");
  return <main className="mx-auto max-w-4xl space-y-7 p-6 lg:p-10">
    <h1 className="text-3xl font-semibold">Configuración de la demo</h1>
    <p>Perfil: <strong>{config.perfil}</strong> · Autonomía: <strong>{config.autonomia}</strong></p>
    <p className="border-l-4 border-marino pl-4">{config.identidad} La aprobación habilita únicamente artefactos sandbox.</p>
    <section><h2 className="text-xl font-semibold">Reglas oficiales</h2>
      <dl className="mt-3 space-y-3">{Object.entries(config.reglas).map(([k, v]) => <div key={k}><dt className="font-semibold capitalize">{k}</dt><dd>{v}</dd></div>)}</dl>
    </section>
    <section><h2 className="text-xl font-semibold">Responsables y autoridades simuladas</h2>
      <dl className="mt-3 space-y-3">{Object.entries(config.autoridades).map(([k, v]) => <div key={k}><dt className="font-semibold">{k.replaceAll("_", " ")}</dt><dd>{v}</dd></div>)}</dl>
    </section>
    <section><h2 className="text-xl font-semibold">Alcance</h2><ul className="mt-3 list-disc space-y-2 pl-5">{config.limitaciones.map((l) => <li key={l}>{l}</li>)}</ul></section>
  </main>;
}
