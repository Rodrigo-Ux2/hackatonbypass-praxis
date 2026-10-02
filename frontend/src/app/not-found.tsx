import Link from "next/link";

export default function NoEncontrado() {
  return (
    <main className="mx-auto max-w-[68ch] px-4 py-16">
      <h1 className="text-[24px] font-semibold">Ese expediente no existe</h1>
      <p className="mt-2 text-[16px] text-tinta-2">Puede que el número esté mal escrito o que la simulación se haya reiniciado.</p>
      <Link href="/bandeja" className="mt-6 inline-block text-[16px]">
        Volver a la bandeja
      </Link>
    </main>
  );
}
