"use client";

/**
 * T-F-51 — Page /integrations (liste cards + form création).
 */
import { useState } from "react";

import { Button } from "@/components/ui";
import { IntegrationCard } from "./IntegrationCard";
import { NewIntegrationForm } from "./NewIntegrationForm";
import { useIntegrations } from "@/hooks/queries/useIntegrations";
import { isUnavailable } from "@/lib/queries";

export function IntegrationsClient() {
  const { data, isLoading, error } = useIntegrations();
  const [showForm, setShowForm] = useState(false);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (error) {
    return (
      <div
        role="alert"
        className="rounded-md border border-red/40 bg-red/10 p-4 text-[13px] text-red"
      >
        Erreur backend : {error.message}
      </div>
    );
  }
  if (!data || isUnavailable(data)) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
        Module Integrations pas encore livré (Phase 4 backend T-B-52). Slack
        webhook, email digest et webhook generic seront branchés sur les
        Alerts. Secrets stockés chiffrés côté backend (jamais renvoyés en
        clair).
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <p className="text-[12px] text-text-3">
          {data.items.length} intégration(s) configurée(s).
        </p>
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => setShowForm((v) => !v)}
        >
          {showForm ? "Fermer" : "Ajouter une intégration"}
        </Button>
      </div>
      {showForm && (
        <NewIntegrationForm onCreated={() => setShowForm(false)} />
      )}
      {data.items.length === 0 ? (
        <p className="text-[13px] text-text-3">
          Aucune intégration. Ajoutez Slack/Email/Webhook pour activer les
          notifications d'alertes.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {data.items.map((it) => (
            <IntegrationCard key={it.id} integration={it} />
          ))}
        </div>
      )}
    </div>
  );
}
