"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { ProjectForm } from "@/components/projects/ProjectForm";
import { Button, Eyebrow, SectionCard } from "@/components/ui";

export default function NewProjectPage() {
  const router = useRouter();
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Eyebrow>Projects · Nouveau</Eyebrow>
          <h1 className="m-0 text-[20px] font-bold tracking-tight text-text">
            Créer un projet
          </h1>
        </div>
        <Button asChild variant="subtle" size="sm">
          <Link href="/projects">← Annuler</Link>
        </Button>
      </header>

      <SectionCard eyebrow="Configuration" title="Nom + domaine + bots">
        <ProjectForm
          onCreated={(slug) => router.push(`/projects/${slug}`)}
        />
      </SectionCard>
    </div>
  );
}
