import Link from "next/link";

/** Page 404 — refonte claire (le défaut Next est noir, hors thème). */
export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] w-full flex-col items-center justify-center gap-3 bg-bg px-6 text-center">
      <div className="text-[11px] font-bold uppercase tracking-[0.18em] text-text-4">
        Erreur 404
      </div>
      <h1 className="m-0 text-[24px] font-bold tracking-[-0.02em] text-text">
        Cette page n&apos;existe pas.
      </h1>
      <p className="m-0 text-[13px] text-text-3">
        La session a peut-être été supprimée, ou l&apos;URL est erronée.
      </p>
      <Link
        href="/sessions"
        className="mt-2 rounded-[7px] bg-blue px-4 py-2 text-[13px] font-semibold text-white no-underline transition hover:brightness-110"
      >
        ← Retour aux sessions
      </Link>
    </div>
  );
}
