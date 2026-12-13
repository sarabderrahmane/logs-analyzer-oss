import Link from "next/link";
import { notFound } from "next/navigation";

import { PrintReportButton } from "@/components/sessions/PrintReportButton";
import { ReportClient } from "@/components/sessions/ReportClient";
import { ReportDocument } from "@/components/sessions/ReportDocument";
import { getSession } from "@/lib/api";

interface PageProps {
  params: Promise<{ id: string }>;
}

/**
 * Rapport client — refonte fidèle au design Claude Design.
 * Document imprimable (données réelles) + outils d'export existants
 * (HTML autonome, e-mail, exports planifiés) sous le document.
 */
export default async function ReportPage({ params }: PageProps) {
  const { id } = await params;
  let session;
  try {
    session = await getSession(id);
  } catch {
    notFound();
  }

  return (
    <div className="w-full">
      <div className="mx-auto max-w-[880px] px-[30px] pb-[60px] pt-5">
        <div className="mb-3.5 flex items-center justify-between print:hidden">
          <Link
            href={`/sessions/${id}`}
            className="text-[12px] font-semibold no-underline hover:underline"
          >
            ← Retour à la session
          </Link>
          <PrintReportButton />
        </div>

        <ReportDocument session={session} />

        <div className="mt-6 rounded-[10px] border border-line bg-bg-2 p-4 print:hidden">
          <div className="mb-2 text-[13px] font-bold text-text">
            Autres formats d&apos;export
          </div>
          <ReportClient sessionId={id} />
        </div>
      </div>
    </div>
  );
}
