"use client";

/**
 * T-F-59 — Consent dialog télémétrie opt-in.
 *
 * Affiché 1 fois (consent === "unset"). Persistance localStorage.
 */
import { useEffect, useState } from "react";

import { Button } from "@/components/ui";
import {
  getConsent,
  setConsent,
  type TelemetryConsent,
} from "@/lib/telemetry/telemetry";

export function TelemetryConsentDialog() {
  const [consent, setLocal] = useState<TelemetryConsent>("granted");
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    setLocal(getConsent());
    setHydrated(true);
  }, []);

  if (!hydrated || consent !== "unset") return null;

  const choose = (c: "granted" | "denied") => {
    setConsent(c);
    setLocal(c);
  };

  return (
    <div
      role="dialog"
      aria-label="Consentement télémétrie"
      className="fixed bottom-4 right-4 z-40 w-full max-w-sm rounded-md border border-line bg-bg-2 p-4 shadow-xl"
    >
      <h3 className="text-[14px] font-bold text-text">
        Aider Logs Analyzer ?
      </h3>
      <p className="mt-1 text-[12px] leading-relaxed text-text-3">
        Ce projet est OSS. Avec votre accord, nous collectons des données
        d'usage anonymes (région, version, événements) pour orienter le
        développement. Aucun identifiant utilisateur, aucune URL ni log
        n'est envoyé.
      </p>
      <div className="mt-3 flex gap-2">
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => choose("granted")}
        >
          Accepter
        </Button>
        <Button
          type="button"
          variant="subtle"
          size="sm"
          onClick={() => choose("denied")}
        >
          Refuser
        </Button>
      </div>
    </div>
  );
}
