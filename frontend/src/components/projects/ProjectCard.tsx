"use client";

import Link from "next/link";
import { useState } from "react";

import { useDeleteProject, type Project } from "@/hooks/queries/useProjects";

const DEFAULT_SLUG = "default";

export function ProjectCard({ project }: { project: Project }) {
  const [error, setError] = useState<string | null>(null);
  const del = useDeleteProject();
  const isDefault = project.slug === DEFAULT_SLUG;

  async function handleDelete(e: React.MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (del.isPending) return;
    const message = isDefault
      ? `Supprimer le projet "default" ?\n` +
        `Il sera recree automatiquement a la prochaine session creee.\n` +
        `Les sessions existantes deviendront orphelines (project_id=NULL).`
      : `Supprimer le projet "${project.name}" ?\n` +
        `Les sessions liees seront detachees du projet (non supprimees).`;
    if (!confirm(message)) {
      return;
    }
    setError(null);
    try {
      await del.mutateAsync({ slug: project.slug });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="group relative">
      <Link
        href={`/projects/${project.slug}`}
        className="block rounded-[10px] border border-line bg-bg-2 p-[18px] no-underline transition-colors hover:border-line-2"
      >
        <div className="flex items-center justify-between gap-2">
          <div className="text-[14.5px] font-bold text-text">{project.name}</div>
          <span
            className={
              isDefault
                ? "rounded-[5px] bg-[#EEF2F6] px-2 py-0.5 text-[10px] font-bold text-text-3"
                : "rounded-[5px] bg-[#E9F7F0] px-2 py-0.5 text-[10px] font-bold text-emerald"
            }
          >
            {isDefault ? "INTERNE" : "PROJET"}
          </span>
        </div>
        <div className="ui-mono mt-1 text-[12px] text-text-3">
          {project.domain || `/${project.slug}`}
        </div>
        <div className="mt-3.5 flex gap-[22px]">
          <div>
            <div className="ui-mono text-[16px] font-semibold text-text">
              {(project.sessions_count ?? 0).toLocaleString("fr-FR")}
            </div>
            <div className="text-[10.5px] text-text-4">
              session{(project.sessions_count ?? 0) > 1 ? "s" : ""}
            </div>
          </div>
          <div>
            <div className="ui-mono text-[16px] font-semibold text-text">
              {(project.alerts_count ?? 0).toLocaleString("fr-FR")}
            </div>
            <div className="text-[10.5px] text-text-4">
              alerte{(project.alerts_count ?? 0) > 1 ? "s" : ""}
            </div>
          </div>
          <div>
            <div className="ui-mono text-[16px] font-semibold text-text">
              /{project.slug}
            </div>
            <div className="text-[10.5px] text-text-4">slug</div>
          </div>
        </div>
      </Link>
      <button
        type="button"
        onClick={handleDelete}
        disabled={del.isPending}
        title={
          isDefault
            ? "Supprimer (sera recree automatiquement a la prochaine session)"
            : "Supprimer le projet"
        }
        aria-label={`Supprimer le projet ${project.name}`}
        className="absolute bottom-3 right-3 rounded border border-line bg-bg-2 px-2 py-1 font-mono text-[10px] text-text-5 opacity-0 shadow-sm transition hover:border-red/60 hover:text-red focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red group-hover:opacity-100"
      >
        {del.isPending ? "…" : "supprimer"}
      </button>
      {error && (
        <p className="mt-1 px-1 font-mono text-[10px] text-red">{error}</p>
      )}
    </div>
  );
}
