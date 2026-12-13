"use client";

/**
 * Phase 4.3 étape 1 — gestion des membres d'un projet (admin-only).
 *
 * Un membre (email d'un user JWT) ne voit que les sessions/projets de
 * ses projets. Un user sans aucun membership garde l'accès global
 * historique (compat single-admin).
 */
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui";

interface Member {
  id: string;
  user_email: string;
  project_id: string;
  role: "viewer" | "editor";
  created_at: string;
}

interface Props {
  projectSlug: string;
}

export function ProjectMembersPanel({ projectSlug }: Props) {
  const [members, setMembers] = useState<Member[] | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"viewer" | "editor">("viewer");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`/api/v1/projects/${projectSlug}/members`, {
        cache: "no-store",
      });
      if (res.status === 403) {
        setForbidden(true);
        return;
      }
      if (!res.ok) {
        setError(`Erreur backend (${res.status}).`);
        return;
      }
      setMembers((await res.json()) as Member[]);
    } catch {
      setError("Backend injoignable.");
    }
  }, [projectSlug]);

  useEffect(() => {
    void load();
  }, [load]);

  const addMember = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/v1/projects/${projectSlug}/members`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, role }),
      });
      if (!res.ok) {
        const detail = (await res.json().catch(() => null)) as {
          detail?: string;
        } | null;
        setError(detail?.detail ?? `Ajout refusé (${res.status}).`);
        return;
      }
      setEmail("");
      await load();
    } finally {
      setBusy(false);
    }
  };

  const removeMember = async (memberEmail: string) => {
    setBusy(true);
    try {
      await fetch(
        `/api/v1/projects/${projectSlug}/members/${encodeURIComponent(memberEmail)}`,
        { method: "DELETE" },
      );
      await load();
    } finally {
      setBusy(false);
    }
  };

  if (forbidden) {
    return (
      <p className="text-[13px] text-text-3">
        Gestion des membres réservée aux administrateurs.
      </p>
    );
  }
  if (error && members === null) {
    return <p className="text-[13px] text-red">{error}</p>;
  }
  if (members === null) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[12px] text-text-3">
        Un membre ne voit que les sessions de ses projets. Un utilisateur
        sans aucun membership conserve l&apos;accès global historique.
      </p>

      {members.length === 0 ? (
        <p className="text-[13px] text-text-3">
          Aucun membre — le projet est visible de tous les utilisateurs
          non restreints.
        </p>
      ) : (
        <ul className="flex flex-col gap-2" aria-label="Membres du projet">
          {members.map((m) => (
            <li
              key={m.id}
              className="flex items-center justify-between gap-3 rounded-md border border-line bg-bg-2 px-3 py-2"
            >
              <span className="font-mono text-[12px] text-text-2">
                {m.user_email}
              </span>
              <span className="flex items-center gap-2">
                <span className="rounded bg-bg-3 px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-text-3">
                  {m.role}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  disabled={busy}
                  aria-label={`Retirer ${m.user_email}`}
                  onClick={() => void removeMember(m.user_email)}
                >
                  Retirer
                </Button>
              </span>
            </li>
          ))}
        </ul>
      )}

      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void addMember();
        }}
      >
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          Email du membre
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="seo@exemple.com"
            className="w-64 rounded border border-line bg-bg-2 px-2 py-1.5 text-[13px] text-text"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          Rôle
          <select
            value={role}
            onChange={(e) => setRole(e.target.value as "viewer" | "editor")}
            className="rounded border border-line bg-bg-2 px-2 py-1.5 text-[13px] text-text"
          >
            <option value="viewer">viewer</option>
            <option value="editor">editor</option>
          </select>
        </label>
        <Button type="submit" variant="primary" size="sm" disabled={busy || !email}>
          Ajouter
        </Button>
      </form>
      {error && members !== null && (
        <p role="alert" className="text-[12px] text-red">
          {error}
        </p>
      )}
    </div>
  );
}
