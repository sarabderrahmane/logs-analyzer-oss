"use client";

/**
 * T-F-51 — Carte d'intégration (Slack/Email/Webhook).
 *
 * - Affichage status + config preview (masqué côté backend)
 * - Action "Tester" + "Supprimer"
 */
import { Button } from "@/components/ui";
import { IntegrationStatusBadge } from "./StatusBadge";
import { TestButton } from "./TestButton";
import {
  type Integration,
  useDeleteIntegration,
} from "@/hooks/queries/useIntegrations";

interface Props {
  integration: Integration;
}

const TITLE: Record<Integration["type"], string> = {
  slack: "Slack",
  email: "Email",
  webhook: "Webhook",
};

export function IntegrationCard({ integration }: Props) {
  const del = useDeleteIntegration();
  return (
    <article className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
      <header className="flex items-center justify-between gap-2">
        <div>
          <div className="text-[13px] font-bold text-text">
            {TITLE[integration.type]} · {integration.label}
          </div>
          <div className="text-[10px] text-text-4">
            {integration.last_test_at
              ? `Dernier test : ${integration.last_test_at.replace("T", " ").slice(0, 19)}`
              : "Jamais testé"}
          </div>
        </div>
        <IntegrationStatusBadge status={integration.status} />
      </header>
      <dl className="grid grid-cols-2 gap-2 text-[11px]">
        {Object.entries(integration.config_preview).map(([k, v]) => (
          <div key={k} className="rounded border border-line bg-bg-3 p-2">
            <dt className="text-[9px] uppercase tracking-wider text-text-4">
              {k}
            </dt>
            <dd className="font-mono text-text">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="flex items-center gap-2">
        <TestButton id={integration.id} />
        <Button
          type="button"
          variant="subtle"
          size="sm"
          onClick={() => {
            if (window.confirm(`Supprimer "${integration.label}" ?`)) {
              del.mutate(integration.id);
            }
          }}
        >
          Supprimer
        </Button>
      </div>
    </article>
  );
}
