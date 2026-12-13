"use client";

/**
 * T-F-51 — Bouton "Tester" qui appelle POST /integrations/{id}/test.
 */
import { useState } from "react";

import { Button } from "@/components/ui";
import {
  isIntegrationsUnavailable,
  useTestIntegration,
} from "@/hooks/queries/useIntegrations";

interface Props {
  id: string;
}

export function TestButton({ id }: Props) {
  const test = useTestIntegration(id);
  const [toast, setToast] = useState<{ ok: boolean; msg: string } | null>(null);

  return (
    <div className="flex flex-col gap-1">
      <Button
        type="button"
        variant="subtle"
        size="sm"
        disabled={test.isPending}
        onClick={() => {
          test.mutate(undefined, {
            onSuccess: (res) => {
              if (isIntegrationsUnavailable(res)) {
                setToast({ ok: false, msg: "Endpoint indisponible" });
              } else {
                setToast({
                  ok: res.ok,
                  msg: res.ok ? "Test OK" : res.detail ?? "Échec",
                });
              }
              setTimeout(() => setToast(null), 3000);
            },
            onError: () =>
              setToast({ ok: false, msg: "Erreur réseau" }),
          });
        }}
      >
        {test.isPending ? "Test…" : "Tester"}
      </Button>
      {toast && (
        <span
          role="status"
          className={
            "text-[11px] " + (toast.ok ? "text-emerald" : "text-red")
          }
        >
          {toast.msg}
        </span>
      )}
    </div>
  );
}
