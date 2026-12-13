import Link from "next/link";

import { LogSourcesPanel } from "@/components/projects/LogSourcesPanel";
import { ProjectDetailClient } from "@/components/projects/ProjectDetailClient";
import { ProjectMembersPanel } from "@/components/projects/ProjectMembersPanel";
import { Button, Eyebrow, SectionCard } from "@/components/ui";

interface PageProps {
  params: Promise<{ slug: string }>;
}

export default async function ProjectDetailPage({ params }: PageProps) {
  const { slug } = await params;
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Eyebrow>Projects · Détail</Eyebrow>
          <h1 className="m-0 text-[20px] font-bold tracking-tight text-text">
            Projet {slug}
          </h1>
        </div>
        <Button asChild variant="subtle" size="sm">
          <Link href="/projects">← Retour</Link>
        </Button>
      </header>
      <SectionCard eyebrow="Configuration" title="Détail du projet">
        <ProjectDetailClient slug={slug} />
      </SectionCard>
      <SectionCard
        eyebrow="Accès"
        title="Membres du projet"
      >
        <ProjectMembersPanel projectSlug={slug} />
      </SectionCard>
      <SectionCard
        eyebrow="Ingestion distante"
        title="Log sources (S3 / SFTP / GCS / Logpush)"
      >
        <LogSourcesPanel projectSlug={slug} />
      </SectionCard>
    </div>
  );
}
