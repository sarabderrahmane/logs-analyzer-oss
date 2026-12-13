"use client";

/**
 * Phase G — Bouton "Sauvegarder côté serveur" pour le DashboardComposer.
 *
 * - Crée un dashboard serveur avec le layout courant
 * - Génère/affiche un lien public partageable
 * - Liste les dashboards déjà sauvegardés pour cette session
 *
 * N'écrase pas le localStorage existant — c'est un complément qui permet
 * d'archiver et de partager. L'éditeur continue d'auto-save en local.
 */

import { useState } from "react";

import { Button, Input } from "@/components/ui";
import {
  isUnavailable,
  useCreateServerDashboard,
  useDeleteServerDashboard,
  useRevokeShareToken,
  useRotateShareToken,
  useServerDashboards,
  type ServerDashboard,
} from "@/hooks/queries/useServerDashboards";

interface Props {
  sessionId: string;
  /** Layout courant, sérialisé pour la persistance. */
  layout: Record<string, unknown>;
}

export function SaveToServerPanel({ sessionId, layout }: Props) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const create = useCreateServerDashboard();
  const dashboards = useServerDashboards({ sessionId });

  async function handleSave() {
    setError(null);
    if (!name.trim()) {
      setError("Donnez un nom au dashboard.");
      return;
    }
    try {
      await create.mutateAsync({
        name: name.trim(),
        layout,
        session_id: sessionId,
      });
      setName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const items =
    dashboards.data && !isUnavailable(dashboards.data)
      ? dashboards.data.items
      : [];

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2/40 p-4">
      <div>
        <h3 className="m-0 text-[13px] font-bold text-text">
          Sauvegarder & partager
        </h3>
        <p className="m-0 mt-1 text-[11px] text-text-3">
          Persiste le layout côté serveur (en plus du brouillon local) et
          permet de générer un lien public en lecture seule.
        </p>
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <label className="flex flex-1 flex-col gap-1 text-[11px] text-text-3">
          <span>Nom du dashboard</span>
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="ex: Audit avril 2026"
            maxLength={200}
          />
        </label>
        <Button
          variant="primary"
          size="sm"
          onClick={handleSave}
          disabled={create.isPending}
        >
          {create.isPending ? "Sauvegarde…" : "Sauvegarder"}
        </Button>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded border border-red/40 bg-red/10 px-3 py-2 text-[12px] text-red"
        >
          {error}
        </p>
      )}

      {items.length > 0 && (
        <table className="w-full border-collapse text-left text-[12px]">
          <thead>
            <tr className="border-b border-line text-[10px] uppercase tracking-[0.14em] text-text-5">
              <th className="py-2">Nom</th>
              <th className="py-2">Mis à jour</th>
              <th className="py-2">Partage</th>
              <th className="py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.map((d) => (
              <DashboardRow key={d.id} dashboard={d} />
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function DashboardRow({ dashboard }: { dashboard: ServerDashboard }) {
  const rotate = useRotateShareToken();
  const revoke = useRevokeShareToken();
  const del = useDeleteServerDashboard();

  const shareUrl = dashboard.share_token
    ? `/public/dashboards/${dashboard.share_token}`
    : null;

  return (
    <tr className="border-b border-line/40 align-top">
      <td className="py-2 text-text-2">{dashboard.name}</td>
      <td className="py-2 font-mono text-[11px] text-text-4">
        {new Date(dashboard.updated_at).toLocaleString("fr-FR", {
          day: "2-digit",
          month: "short",
          hour: "2-digit",
          minute: "2-digit",
        })}
      </td>
      <td className="py-2">
        {shareUrl ? (
          <button
            type="button"
            className="cursor-pointer font-mono text-[11px] text-blue underline-offset-2 hover:underline"
            title="Cliquer pour copier"
            onClick={() => {
              if (typeof navigator !== "undefined" && navigator.clipboard) {
                void navigator.clipboard.writeText(
                  window.location.origin + shareUrl,
                );
              }
            }}
          >
            {shareUrl.slice(0, 32)}…
          </button>
        ) : (
          <span className="text-[11px] text-text-4">Privé</span>
        )}
      </td>
      <td className="py-2 text-right">
        <div className="flex justify-end gap-1.5">
          {dashboard.share_token ? (
            <Button
              variant="subtle"
              size="sm"
              disabled={revoke.isPending}
              onClick={() => revoke.mutate(dashboard.id)}
            >
              Révoquer
            </Button>
          ) : (
            <Button
              variant="subtle"
              size="sm"
              disabled={rotate.isPending}
              onClick={() => rotate.mutate(dashboard.id)}
            >
              Partager
            </Button>
          )}
          <Button
            variant="subtle"
            size="sm"
            disabled={del.isPending}
            onClick={() => {
              if (window.confirm(`Supprimer "${dashboard.name}" ?`)) {
                del.mutate(dashboard.id);
              }
            }}
          >
            Supprimer
          </Button>
        </div>
      </td>
    </tr>
  );
}
