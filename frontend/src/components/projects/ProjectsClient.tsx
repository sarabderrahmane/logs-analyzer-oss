"use client";

import Link from "next/link";

import { Button } from "@/components/ui";
import { ProjectCard } from "./ProjectCard";
import { useProjects } from "@/hooks/queries/useProjects";
import { isUnavailable } from "@/lib/queries";

export function ProjectsClient() {
  const { data, isLoading, error } = useProjects();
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
        Multi-tenant pas encore livré (Phase 4 backend T-B-49). Un projet
        regroupera ses sessions, alertes et clés API. Le SidebarSwitcher
        sera branché une fois l'API exposée.
      </div>
    );
  }
  if (data.items.length === 0) {
    return (
      <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
        <p className="text-[13px] text-text-3">
          Aucun projet. Créez-en un pour scoper sessions et alertes par
          client / site.
        </p>
        <Button asChild variant="primary" size="sm" className="self-start">
          <Link href="/projects/new">Créer un projet</Link>
        </Button>
      </div>
    );
  }
  // Le bouton « + Nouveau projet » vit dans l'en-tête de page (design).
  return (
    <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
      {data.items.map((p) => (
        <ProjectCard key={p.id} project={p} />
      ))}
    </div>
  );
}
