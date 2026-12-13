"use client";

/** Bouton « Exporter en PDF » du rapport client (impression navigateur). */
export function PrintReportButton() {
  return (
    <button
      type="button"
      onClick={() => window.print()}
      className="whitespace-nowrap rounded-[7px] bg-blue px-3.5 py-[7px] text-[12.5px] font-semibold text-white transition hover:brightness-110 print:hidden"
    >
      Exporter en PDF
    </button>
  );
}
