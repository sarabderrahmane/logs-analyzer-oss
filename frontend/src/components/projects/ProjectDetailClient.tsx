"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui";
import { useDeleteProject, useProject } from "@/hooks/queries/useProjects";
import { isUnavailable } from "@/lib/queries";

interface Props {
  slug: string;
}

const DEFAULT_SLUG = "default";

export function ProjectDetailClient({ slug }: Props) {
  const router = useRouter();
  const { data, isLoading, error: queryError } = useProject(slug);
  const del = useDeleteProject();
  const [error, setError] = useState<string | null>(null);
  const isDefault = slug === DEFAULT_SLUG;

  async function handleDelete() {
    const message = isDefault
      ? `Supprimer le projet "default" ?\n` +
        `Il sera recree automatiquement a la prochaine session creee.\n` +
        `Les sessions existantes deviendront orphelines (project_id=NULL).`
      : `Supprimer le projet "${slug}" ?\n` +
        `Les sessions liees seront detachees du projet (non supprimees).`;
    if (!confirm(message)) {
      return;
    }
    setError(null);
    try {
      await del.mutateAsync({ slug });
      router.push("/projects");
      router.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (queryError) {
    return (
      <div
        role="alert"
        className="rounded-md border border-red/40 bg-red/10 p-4 text-[13px] text-red"
      >
        Erreur backend : {queryError.message}
      </div>
    );
  }
  if (!data || isUnavailable(data)) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
        Projet introuvable ou backend Phase 4 indisponible.
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-md border border-line bg-bg-2 p-4">
        <h2 className="text-[16px] font-bold text-text">{data.name}</h2>
        <p className="font-mono text-[12px] text-text-3">{data.domain}</p>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-[12px] sm:grid-cols-4">
        <div className="rounded border border-line bg-bg-2 p-3">
          <dt className="text-[10px] uppercase tracking-wider text-text-4">
            Slug
          </dt>
          <dd className="font-mono text-text">{data.slug}</dd>
        </div>
        <div className="rounded border border-line bg-bg-2 p-3">
          <dt className="text-[10px] uppercase tracking-wider text-text-4">
            Sessions
          </dt>
          <dd className="font-mono text-text">
            {(data.sessions_count ?? 0).toLocaleString("fr-FR")}
          </dd>
        </div>
        <div className="rounded border border-line bg-bg-2 p-3">
          <dt className="text-[10px] uppercase tracking-wider text-text-4">
            Alertes
          </dt>
          <dd className="font-mono text-text">
            {(data.alerts_count ?? 0).toLocaleString("fr-FR")}
          </dd>
        </div>
        <div className="rounded border border-line bg-bg-2 p-3">
          <dt className="text-[10px] uppercase tracking-wider text-text-4">
            Bots tracked
          </dt>
          <dd className="font-mono text-text">
            {(data.bot_user_agents ?? []).length || "—"}
          </dd>
        </div>
      </dl>
      {data.bot_user_agents && data.bot_user_agents.length > 0 && (
        <ul className="flex flex-wrap gap-2 text-[11px]">
          {data.bot_user_agents.map((b) => (
            <li
              key={b}
              className="rounded border border-line bg-bg-3 px-2 py-1 font-mono text-text-2"
            >
              {b}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <Button
          variant="subtle"
          size="sm"
          onClick={handleDelete}
          disabled={del.isPending}
          className="border-red-2/40 text-red hover:border-red-2/70 hover:text-red"
        >
          {del.isPending ? "Suppression…" : "Supprimer le projet"}
        </Button>
        {isDefault && (
          <p className="text-[11px] italic text-text-4">
            Le projet "default" sera recree automatiquement a la prochaine
            creation de session.
          </p>
        )}
        {error && (
          <p className="font-mono text-[11px] text-red">{error}</p>
        )}
      </div>
    </div>
  );
}
