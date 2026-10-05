import { ControlHeader } from "@/components/control";
import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { legible, original } from "@/lib/display";

export default async function Config() {
  const config = await api<components["schemas"]["DemoConfig"]>("/config");
  const card = "rounded-doc border border-line bg-paper p-5";
  return <main className="mx-auto max-w-[1080px] space-y-6 px-4 py-8 lg:px-8">
    <ControlHeader title="Configuración" policies={[`Perfil ${original(config.profile)}`, `Autonomía ${config.autonomy}`]}
      note={`${config.identity} La aprobación genera tareas y borradores para ejecutar.`} />
    <section aria-labelledby="rules" className={card}>
      <h2 id="rules" className="font-display text-[20px] font-semibold">Reglas oficiales</h2>
      <dl className="mt-4 grid gap-4 sm:grid-cols-2">{Object.entries(config.rules).map(([k, v]) => (
        <div key={k} className="rounded-doc bg-desk p-4">
          <dt className="font-semibold text-ink first-letter:uppercase">{legible(k)}</dt>
          <dd className="mt-1 text-[15px] text-ink-2">{v}</dd>
        </div>))}
      </dl>
    </section>
    <section aria-labelledby="authorities" className={card}>
      <h2 id="authorities" className="font-display text-[20px] font-semibold">Responsables y autoridades</h2>
      <dl className="mt-4 divide-y divide-line-soft">{Object.entries(config.authorities).map(([k, v]) => (
        <div key={k} className="grid gap-1 py-3 sm:grid-cols-[220px_1fr]">
          <dt className="font-semibold text-ink first-letter:uppercase">{legible(k)}</dt>
          <dd className="text-[15px] text-ink-2">{v}</dd>
        </div>))}
      </dl>
    </section>
    <section aria-labelledby="scope" className={card}>
      <h2 id="scope" className="font-display text-[20px] font-semibold">Alcance</h2>
      <ul className="mt-3 list-disc space-y-2 pl-5 text-[15px] text-ink-2">{config.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
    </section>
  </main>;
}
