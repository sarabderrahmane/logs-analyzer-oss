import { CompareClientLoader } from "@/components/compare/CompareClientLoader";

export const dynamic = "force-dynamic";

/** Page Comparer — refonte fidèle au design Claude Design. */
export default function ComparePage() {
  return (
    <div className="mx-auto w-full max-w-[1100px] px-[30px] py-[26px]">
      <h1 className="m-0 mb-1 text-[20px] font-bold tracking-[-0.02em] text-text">
        Comparer deux périodes
      </h1>
      <div className="mb-[18px] text-[12.5px] text-text-3">
        Deltas KPI et évolution du comportement des bots entre deux sessions
        — ou deux périodes d&apos;une même session.
      </div>
      <CompareClientLoader />
    </div>
  );
}
