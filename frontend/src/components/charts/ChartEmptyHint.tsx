/**
 * UX-pass — Empty state unifié pour les panels qui dépendent d'un
 * endpoint analytics pas encore branché.
 *
 * Remplace les messages techniques type « Endpoint xyz pas encore
 * disponible (Phase 5 backend) » par un texte user-friendly avec
 * icône et hauteur fixe (évite le layout shift quand les vrais
 * widgets se chargent à la place).
 */

import { cn } from "@/lib/cn";

export interface ChartEmptyHintProps {
  /** Sujet de l'analyse (ex. « la timeline crawl par bot »). */
  subject?: string;
  /** Hauteur fixe pour matcher le widget (défaut h-40). */
  className?: string;
}

export function ChartEmptyHint({
  subject,
  className,
}: ChartEmptyHintProps) {
  return (
    <div
      role="status"
      className={cn(
        "flex h-40 flex-col items-center justify-center gap-1.5 rounded-md border border-dashed border-line bg-bg-2/40 p-6 text-center",
        className,
      )}
    >
      <ClockIcon />
      <p className="text-[12px] font-semibold text-text-2">
        Données bientôt disponibles
      </p>
      {subject && (
        <p className="text-[11px] text-text-3">
          {subject} sera affichée dès la prochaine ingestion enrichie.
        </p>
      )}
    </div>
  );
}

function ClockIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="text-text-4"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  );
}
