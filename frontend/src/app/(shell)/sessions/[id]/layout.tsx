/**
 * Layout persistant d'une session — refonte fidèle au design Claude Design.
 *
 * Structure : sidebar session (carte + groupes Piloter / Analyser /
 * Atelier & confiance) à gauche, colonne principale avec le header de page
 * (titre de section, actions, barre de filtres, onglets pilules) au-dessus
 * du contenu.
 *
 * Sessions non traitées (created/processing/failed) : la page racine
 * affiche PendingShell qui a son propre header — on rend alors les
 * enfants nus, sans chrome de session.
 */

import type { ReactNode } from "react";
import { notFound } from "next/navigation";

import { SessionPageHeader } from "@/components/sessions/SessionPageHeader";
import { SessionSidebar } from "@/components/sessions/SessionSidebar";
import { getSession } from "@/lib/api";

interface LayoutProps {
  children: ReactNode;
  params: Promise<{ id: string }>;
}

export default async function SessionLayout({ children, params }: LayoutProps) {
  const { id } = await params;
  let session;
  try {
    session = await getSession(id);
  } catch {
    notFound();
  }

  if (session.status !== "processed") {
    return <>{children}</>;
  }

  return (
    <div className="flex flex-1 flex-col lg:flex-row lg:items-stretch">
      <SessionSidebar session={session} />
      <div className="flex min-w-0 flex-1 flex-col">
        <SessionPageHeader session={session} />
        <div className="min-w-0 flex-1">{children}</div>
      </div>
    </div>
  );
}
