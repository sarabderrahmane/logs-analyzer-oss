"use client";

/**
 * T-F-59 — Toggle télémétrie depuis les Settings.
 */
import { useEffect, useState } from "react";

import { Button } from "@/components/ui";
import {
  getConsent,
  rotateInstallId,
  setConsent,
  type TelemetryConsent,
} from "@/lib/telemetry/telemetry";

export function TelemetrySettings() {
  const [consent, setLocal] = useState<TelemetryConsent>("unset");

  useEffect(() => {
    setLocal(getConsent());
  }, []);

  const choose = (c: TelemetryConsent) => {
    setConsent(c);
    setLocal(c);
    if (c === "denied") {
      // Tourne l'install id pour anonymiser le passé.
      rotateInstallId();
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <p className="text-[12px] text-text-3">
        Statut actuel :{" "}
        <span
          className={
            "font-mono " +
            (consent === "granted"
              ? "text-emerald"
              : consent === "denied"
                ? "text-red"
                : "text-amber")
          }
        >
          {consent}
        </span>
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant={consent === "granted" ? "primary" : "subtle"}
          size="sm"
          onClick={() => choose("granted")}
        >
          Accepter
        </Button>
        <Button
          type="button"
          variant={consent === "denied" ? "danger" : "subtle"}
          size="sm"
          onClick={() => choose("denied")}
        >
          Refuser
        </Button>
      </div>
    </div>
  );
}
