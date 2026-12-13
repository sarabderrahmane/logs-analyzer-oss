"use client";

import { useState } from "react";

import { Button, Input } from "@/components/ui";
import { useCreateProject } from "@/hooks/queries/useProjects";

interface Props {
  onCreated?: (slug: string) => void;
}

export function ProjectForm({ onCreated }: Props) {
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const [bots, setBots] = useState("");
  const [error, setError] = useState<string | null>(null);
  const create = useCreateProject();

  const onSave = () => {
    if (!name.trim() || !domain.trim()) {
      setError("Nom et domaine sont requis.");
      return;
    }
    setError(null);
    const userAgents = bots
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);
    create.mutate(
      {
        name: name.trim(),
        domain: domain.trim(),
        bot_user_agents: userAgents.length ? userAgents : undefined,
      },
      {
        onSuccess: (res) => {
          if (res && "slug" in res) {
            onCreated?.((res as { slug: string }).slug);
          }
        },
      },
    );
  };

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Nom</span>
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="ex: agence-client-acme"
        />
      </label>
      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Domaine</span>
        <Input
          value={domain}
          onChange={(e) => setDomain(e.target.value)}
          placeholder="acme.com"
        />
      </label>
      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>User-Agents bots à tracker (1 par ligne, optionnel)</span>
        <textarea
          value={bots}
          onChange={(e) => setBots(e.target.value)}
          rows={3}
          placeholder="Googlebot&#10;GPTBot&#10;ClaudeBot"
          className="rounded-md border border-line bg-bg p-2 font-mono text-[12px] text-text focus-visible:border-blue focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/30"
        />
      </label>
      {error && (
        <div
          role="alert"
          className="rounded border border-red/40 bg-red/10 px-3 py-2 text-[12px] text-red"
        >
          {error}
        </div>
      )}
      <div>
        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={create.isPending}
          onClick={onSave}
        >
          {create.isPending ? "Création…" : "Créer le projet"}
        </Button>
      </div>
    </div>
  );
}
