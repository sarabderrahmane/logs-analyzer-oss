"use client";

/**
 * Page /alerts — refonte fidèle au design Claude Design.
 * En-tête (titre + « + Nouvelle alerte »), bandeau d'information sur
 * l'évaluation planifiée, puis la carte des règles (AlertsList).
 */
import { useState } from "react";

import { AlertForm } from "./AlertForm";
import { AlertsList } from "./AlertsList";
import { useAlerts, useCreateAlert } from "@/hooks/queries/useAlerts";
import { isUnavailable } from "@/lib/queries";

export function AlertsClient() {
  const { data, isLoading, error } = useAlerts();
  const create = useCreateAlert();
  const [showForm, setShowForm] = useState(false);

  return (
    <>
      <div className="mb-[18px] flex items-end justify-between gap-4">
        <div>
          <h1 className="m-0 text-[20px] font-bold tracking-[-0.02em] text-text">
            Alertes
          </h1>
          <div className="mt-1 text-[12.5px] text-text-3">
            Surveillance continue — notification Slack, e-mail ou webhook au
            déclenchement.
          </div>
        </div>
        <button
          type="button"
          onClick={() => setShowForm((v) => !v)}
          className="whitespace-nowrap rounded-[7px] bg-blue px-[13px] py-[7px] text-[12.5px] font-semibold text-white transition hover:brightness-110"
        >
          {showForm ? "Fermer" : "+ Nouvelle alerte"}
        </button>
      </div>

      <div className="mb-3.5 rounded-[10px] border border-[#DCE4F5] bg-[#F6F8FD] px-4 py-3 text-[12.5px] text-text-2 [text-wrap:pretty]">
        Chaque règle compare sa métrique à un <b>seuil</b> sur une fenêtre
        glissante — le scheduler ré-évalue toutes les règles actives à
        intervalle régulier et notifie au premier déclenchement.
      </div>

      {showForm && (
        <div className="mb-3.5">
          <AlertForm
            onSubmit={(rule) => {
              create.mutate(rule, { onSuccess: () => setShowForm(false) });
            }}
            onCancel={() => setShowForm(false)}
            submitting={create.isPending}
          />
        </div>
      )}

      {isLoading && (
        <p className="text-[12px] italic text-text-3">Chargement…</p>
      )}
      {error && (
        <div
          role="alert"
          className="rounded-[10px] border border-red/40 bg-red/10 p-4 text-[13px] text-red"
        >
          Erreur backend : {error.message}
        </div>
      )}
      {!isLoading && !error && data && isUnavailable(data) && (
        <div className="rounded-[10px] border border-amber/40 bg-amber/5 p-4 text-[13px] text-text-3">
          L&apos;API <code>/alerts</code> n&apos;est pas disponible (
          {data.reason === "not_found"
            ? "endpoint absent — migration meta 0007 non appliquée"
            : "backend hors-ligne ou injoignable"}
          ).
        </div>
      )}
      {!isLoading && !error && data && !isUnavailable(data) && (
        <AlertsList rules={data.items} />
      )}
    </>
  );
}
