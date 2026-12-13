/**
 * T-F-23 — Détails session (métadonnées + provenance).
 *
 * Server component synchrone : la session est déjà fetched par le parent.
 */

import { Card } from "@/components/dashboard/components";
import { type Session } from "@/lib/api";

interface Props {
  session: Session;
}

export function MetaSection({ session }: Props) {
  return (
    <Card title="Détails session" sub="Métadonnées et provenance">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-4 text-[12px]">
        <Meta label="Session ID" value={session.id} mono />
        <Meta label="Fichier" value={session.file_name ?? "—"} mono />
        <Meta
          label="Créée"
          value={new Date(session.created_at).toLocaleString("fr-FR")}
        />
        <Meta
          label="Mise à jour"
          value={new Date(session.updated_at).toLocaleString("fr-FR")}
        />
      </div>
    </Card>
  );
}

function Meta({
  label,
  value,
  mono,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div>
      <div className="mb-1 text-[9.5px] font-bold uppercase tracking-[0.14em] text-text-5">
        {label}
      </div>
      <div
        className={
          "break-all font-semibold text-text " +
          (mono ? "ui-mono text-[12px]" : "text-[13px]")
        }
      >
        {value}
      </div>
    </div>
  );
}
