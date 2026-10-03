import { CabeceraControl } from "@/componentes/control";
import { api } from "@/lib/api";
import type { components } from "@/lib/api-tipos";

export default async function Configuracion() {
  const config = await api<components["schemas"]["ConfiguracionDemo"]>("/config");
  const tarjeta = "rounded-doc border border-linea bg-papel p-5";
  return <main className="mx-auto max-w-[1080px] space-y-6 px-4 py-8 lg:px-8">
    <CabeceraControl titulo="Configuración de la demo" politicas={[`Perfil ${config.perfil}`, `Autonomía ${config.autonomia}`]}>
      {config.identidad} La aprobación habilita únicamente artefactos sandbox.
    </CabeceraControl>
    <section aria-labelledby="reglas" className={tarjeta}>
      <h2 id="reglas" className="font-display text-[20px] font-semibold">Reglas oficiales</h2>
      <dl className="mt-4 grid gap-4 sm:grid-cols-2">{Object.entries(config.reglas).map(([k, v]) => (
        <div key={k} className="rounded-doc bg-escritorio p-4">
          <dt className="font-semibold text-tinta first-letter:uppercase">{k.replaceAll("_", " ")}</dt>
          <dd className="mt-1 text-[15px] text-tinta-2">{v}</dd>
        </div>))}
      </dl>
    </section>
    <section aria-labelledby="autoridades" className={tarjeta}>
      <h2 id="autoridades" className="font-display text-[20px] font-semibold">Responsables y autoridades simuladas</h2>
      <dl className="mt-4 divide-y divide-linea-suave">{Object.entries(config.autoridades).map(([k, v]) => (
        <div key={k} className="grid gap-1 py-3 sm:grid-cols-[220px_1fr]">
          <dt className="font-semibold text-tinta first-letter:uppercase">{k.replaceAll("_", " ")}</dt>
          <dd className="text-[15px] text-tinta-2">{v}</dd>
        </div>))}
      </dl>
    </section>
    <section aria-labelledby="alcance" className={tarjeta}>
      <h2 id="alcance" className="font-display text-[20px] font-semibold">Alcance</h2>
      <ul className="mt-3 list-disc space-y-2 pl-5 text-[15px] text-tinta-2">{config.limitaciones.map((l) => <li key={l}>{l}</li>)}</ul>
    </section>
  </main>;
}
