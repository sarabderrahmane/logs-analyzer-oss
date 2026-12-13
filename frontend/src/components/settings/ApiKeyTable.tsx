"use client";

/**
 * T-F-52 — Table des clés API + génération copy-once.
 *
 * Le secret n'est renvoyé qu'à la création — copy-once display.
 */
import { useState } from "react";

import { Button, Input } from "@/components/ui";
import {
  useApiKeys,
  useCreateApiKey,
  useRevokeApiKey,
  type ApiKey,
} from "@/hooks/queries/useApiKeys";
import { isUnavailable } from "@/lib/queries";

const SCOPES = ["read:sessions", "write:sessions", "admin"] as const;

function CopyOnceDialog({
  secret,
  onClose,
}: {
  secret: string;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <div
      role="dialog"
      aria-label="Clé API générée"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
    >
      <div className="w-full max-w-md rounded-md border border-line bg-bg-2 p-5">
        <h3 className="mb-2 text-[16px] font-bold text-text">
          Clé API générée
        </h3>
        <p className="mb-3 text-[12px] text-text-3">
          Copiez cette clé MAINTENANT. Elle ne sera plus jamais affichée.
        </p>
        <pre className="overflow-x-auto rounded border border-line bg-bg p-3 font-mono text-[11px] text-emerald">
          {secret}
        </pre>
        <div className="mt-4 flex justify-end gap-2">
          <Button
            type="button"
            variant="subtle"
            size="sm"
            onClick={async () => {
              if (
                typeof navigator !== "undefined" &&
                navigator.clipboard?.writeText
              ) {
                await navigator.clipboard.writeText(secret);
                setCopied(true);
              }
            }}
          >
            {copied ? "Copiée !" : "Copier"}
          </Button>
          <Button type="button" variant="primary" size="sm" onClick={onClose}>
            Fermer
          </Button>
        </div>
      </div>
    </div>
  );
}

function NewKeyForm({
  onCreated,
}: {
  onCreated: (secret: string) => void;
}) {
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<string[]>(["read:sessions"]);
  const [error, setError] = useState<string | null>(null);
  const create = useCreateApiKey();

  const toggleScope = (s: string) =>
    setScopes((prev) =>
      prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s],
    );

  return (
    <div className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4">
      <label className="flex flex-col gap-1 text-[11px] text-text-3">
        <span>Nom</span>
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="ex: audit-seo-prod"
        />
      </label>
      <fieldset>
        <legend className="text-[11px] uppercase tracking-wider text-text-4">
          Scopes
        </legend>
        <div className="mt-1 flex flex-wrap gap-2">
          {SCOPES.map((s) => (
            <label
              key={s}
              className="flex items-center gap-2 rounded border border-line bg-bg px-3 py-1.5 text-[12px] text-text-2"
            >
              <input
                type="checkbox"
                checked={scopes.includes(s)}
                onChange={() => toggleScope(s)}
                className="h-3 w-3"
              />
              <span className="font-mono">{s}</span>
            </label>
          ))}
        </div>
      </fieldset>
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
          onClick={() => {
            if (!name.trim()) {
              setError("Nom requis.");
              return;
            }
            if (scopes.length === 0) {
              setError("Au moins un scope.");
              return;
            }
            setError(null);
            create.mutate(
              { name: name.trim(), scopes },
              {
                onSuccess: (res) => {
                  if (res && "secret" in res) {
                    onCreated((res as { secret: string }).secret);
                    setName("");
                  }
                },
              },
            );
          }}
        >
          {create.isPending ? "Génération…" : "Générer la clé"}
        </Button>
      </div>
    </div>
  );
}

function KeyRow({ k }: { k: ApiKey }) {
  const revoke = useRevokeApiKey();
  return (
    <tr className="border-b border-line/40">
      <td className="px-2 py-2 text-[13px] font-bold text-text">{k.name}</td>
      <td className="px-2 py-2 font-mono text-[11px] text-text-2">
        {k.prefix}…
      </td>
      <td className="px-2 py-2 font-mono text-[11px] text-text-3">
        {k.scopes.join(", ")}
      </td>
      <td className="px-2 py-2 font-mono text-[11px] text-text-3">
        {k.created_at.replace("T", " ").slice(0, 10)}
      </td>
      <td className="px-2 py-2 font-mono text-[11px] text-text-3">
        {k.last_used_at
          ? k.last_used_at.replace("T", " ").slice(0, 19)
          : "Jamais"}
      </td>
      <td className="px-2 py-2 text-right">
        <Button
          type="button"
          variant="subtle"
          size="sm"
          onClick={() => {
            if (window.confirm(`Révoquer la clé "${k.name}" ?`)) {
              revoke.mutate(k.id);
            }
          }}
        >
          Révoquer
        </Button>
      </td>
    </tr>
  );
}

export function ApiKeyTable() {
  const { data, isLoading, error } = useApiKeys();
  const [showForm, setShowForm] = useState(false);
  const [newSecret, setNewSecret] = useState<string | null>(null);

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
        Module API keys pas encore livré (Phase 4 backend T-B-50). Les clés
        seront utilisées par audit-seo et les intégrations externes.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <p className="text-[12px] text-text-3">
          {data.items.length} clé(s) active(s).
        </p>
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => setShowForm((v) => !v)}
        >
          {showForm ? "Fermer" : "Nouvelle clé"}
        </Button>
      </div>
      {showForm && <NewKeyForm onCreated={(s) => setNewSecret(s)} />}
      {newSecret && (
        <CopyOnceDialog
          secret={newSecret}
          onClose={() => {
            setNewSecret(null);
            setShowForm(false);
          }}
        />
      )}
      {data.items.length === 0 ? (
        <p className="text-[13px] text-text-3">Aucune clé active.</p>
      ) : (
        <div className="overflow-x-auto rounded-md border border-line bg-bg-2">
          <table className="w-full text-[12px]">
            <thead>
              <tr className="border-b border-line text-left text-[10px] uppercase tracking-wider text-text-4">
                <th className="px-2 py-2">Nom</th>
                <th className="px-2 py-2">Préfixe</th>
                <th className="px-2 py-2">Scopes</th>
                <th className="px-2 py-2">Créée</th>
                <th className="px-2 py-2">Dernière utilisation</th>
                <th className="px-2 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((k) => (
                <KeyRow key={k.id} k={k} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
