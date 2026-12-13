"use client";

/**
 * T-B-57 / T-B-58 — Liste + création de log sources distantes (S3 / SFTP
 * / GCS / HTTP / Cloudflare Logpush) scopées au projet.
 *
 * UX :
 * - Table compacte : kind, name, last run, cursor, config keys (badges).
 * - Bouton "Pull now" déclenche ``ingest_remote_task`` immédiatement
 *   (sans attendre le scheduler beat).
 * - Bouton "Supprimer" demande confirmation (les secrets sont chiffrés,
 *   pas re-saisissables).
 * - Formulaire inline : ``kind`` (select), ``name``, ``config`` (textarea
 *   JSON avec validation côté client), ``default_session_id``.
 *
 * Secrets : on saisit la config en clair côté form, le backend la
 * chiffre Fernet avant INSERT. Une fois enregistrée, ``config_keys`` est
 * la seule info exposée — pas de moyen de relire les secrets depuis
 * l'UI (intentionnel).
 */

import { useState } from "react";

import { Button, Input, Select } from "@/components/ui";
import {
  type LogSource,
  type LogSourceKind,
  useCreateLogSource,
  useDeleteLogSource,
  useLogSources,
  useTriggerLogSource,
} from "@/hooks/queries/useLogSources";
import { isUnavailable } from "@/lib/queries";

interface Props {
  projectSlug: string;
}

const KIND_LABELS: Record<LogSourceKind, string> = {
  s3: "S3",
  sftp: "SFTP",
  gcs: "GCS",
  az: "Azure Blob",
  http: "HTTP manifest",
  cloudflare_logpush: "Cloudflare Logpush",
};

const KIND_HINTS: Record<LogSourceKind, string> = {
  s3: '{"bucket":"acme-logs","prefix":"nginx/","region":"eu-west-3","aws_access_key_id":"AKIA...","aws_secret_access_key":"...","suffix":".log.gz"}',
  sftp: '{"host":"edge.acme.com","port":22,"username":"logs","password":"...","remote_path":"/var/log/nginx","suffix":".log.gz"}',
  gcs: '{"bucket":"acme-logs","prefix":"access/","service_account_json":{"type":"service_account","...":"..."},"suffix":".log"}',
  az: '{"container":"logs","account_url":"https://acme.blob.core.windows.net","account_key":"...","prefix":"access/","suffix":".log"}',
  http: '{"manifest_url":"https://logs.example.com/manifest.json","bearer_token":"...","suffix":".log"}',
  cloudflare_logpush:
    '{"manifest_url":"https://api.cloudflare.com/.../jobs/<id>/files","bearer_token":"...","headers":{"CF-Access-Client-Id":"..."}}',
};

function formatDateShort(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("fr-FR");
}

export function LogSourcesPanel({ projectSlug }: Props) {
  const { data, isLoading, error } = useLogSources(projectSlug);
  const create = useCreateLogSource(projectSlug);
  const trigger = useTriggerLogSource(projectSlug);
  const del = useDeleteLogSource(projectSlug);

  const [formOpen, setFormOpen] = useState(false);
  const [kind, setKind] = useState<LogSourceKind>("s3");
  const [name, setName] = useState("");
  const [configJson, setConfigJson] = useState("");
  const [defaultSessionId, setDefaultSessionId] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  function resetForm() {
    setKind("s3");
    setName("");
    setConfigJson("");
    setDefaultSessionId("");
    setFormError(null);
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    let config: Record<string, unknown>;
    try {
      config = JSON.parse(configJson || "{}");
      if (config === null || Array.isArray(config) || typeof config !== "object") {
        throw new Error("config doit être un objet JSON");
      }
    } catch (err) {
      setFormError(
        err instanceof Error
          ? `JSON invalide : ${err.message}`
          : "Config JSON invalide",
      );
      return;
    }
    try {
      await create.mutateAsync({
        kind,
        name: name.trim(),
        config,
        default_session_id: defaultSessionId.trim() || null,
      });
      resetForm();
      setFormOpen(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleTrigger(source: LogSource) {
    setActionError(null);
    try {
      await trigger.mutateAsync(source.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleDelete(source: LogSource) {
    if (
      !confirm(
        `Supprimer la log source "${source.name}" (${source.kind}) ?\n` +
          `Les secrets chiffrés seront perdus — il faudra les ressaisir pour recréer la source.`,
      )
    ) {
      return;
    }
    setActionError(null);
    try {
      await del.mutateAsync(source.id);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : String(err));
    }
  }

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
        Backend log-sources indisponible (T-B-57 non câblé ou clé Fernet
        manquante côté serveur ?). Vérifier{" "}
        <code className="rounded bg-bg-3 px-1 py-0.5 font-mono text-[11px]">
          LOG_SOURCES_ENCRYPTION_KEY
        </code>{" "}
        dans la conf.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <p className="text-[12px] text-text-3">
          {data.length} source{data.length > 1 ? "s" : ""} enregistrée
          {data.length > 1 ? "s" : ""}. Le scheduler tourne quotidiennement
          ; le bouton « Pull » force un cycle immédiat.
        </p>
        <Button
          variant="primary"
          size="sm"
          onClick={() => setFormOpen((v) => !v)}
        >
          {formOpen ? "Annuler" : "+ Nouvelle source"}
        </Button>
      </div>

      {formOpen && (
        <form
          onSubmit={handleCreate}
          className="flex flex-col gap-3 rounded-md border border-line bg-bg-2 p-4"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-[12px] text-text-3">
              Kind
              <Select
                value={kind}
                onChange={(e) => setKind(e.target.value as LogSourceKind)}
              >
                {(Object.keys(KIND_LABELS) as LogSourceKind[]).map((k) => (
                  <option key={k} value={k}>
                    {KIND_LABELS[k]}
                  </option>
                ))}
              </Select>
            </label>
            <label className="flex flex-col gap-1 text-[12px] text-text-3">
              Name
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                placeholder="acme prod nginx"
                maxLength={200}
              />
            </label>
          </div>

          <label className="flex flex-col gap-1 text-[12px] text-text-3">
            Default session ID (optionnel)
            <Input
              value={defaultSessionId}
              onChange={(e) => setDefaultSessionId(e.target.value)}
              placeholder="UUID — laisse vide pour piloter via /trigger"
            />
          </label>

          <label className="flex flex-col gap-1 text-[12px] text-text-3">
            Config (JSON) — les secrets seront chiffrés côté serveur
            <textarea
              value={configJson}
              onChange={(e) => setConfigJson(e.target.value)}
              required
              rows={6}
              spellCheck={false}
              placeholder={KIND_HINTS[kind]}
              className="rounded-md border border-line bg-bg px-3 py-2 font-mono text-[12px] text-text focus-visible:border-blue focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue/30"
            />
          </label>

          {formError && (
            <p role="alert" className="font-mono text-[11px] text-red">
              {formError}
            </p>
          )}

          <div className="flex items-center gap-2">
            <Button type="submit" variant="primary" size="sm" disabled={create.isPending}>
              {create.isPending ? "Création…" : "Enregistrer"}
            </Button>
            <Button
              type="button"
              variant="subtle"
              size="sm"
              onClick={() => {
                resetForm();
                setFormOpen(false);
              }}
            >
              Annuler
            </Button>
          </div>
        </form>
      )}

      {actionError && (
        <p role="alert" className="font-mono text-[11px] text-red">
          {actionError}
        </p>
      )}

      {data.length === 0 ? (
        <p className="rounded-md border border-line bg-bg-2 p-4 text-[12px] italic text-text-3">
          Aucune source enregistrée. Crée-en une pour ingérer S3 / SFTP /
          GCS / Cloudflare Logpush au fil de l'eau.
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {data.map((s) => (
            <li
              key={s.id}
              className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-line bg-bg-2 p-3"
            >
              <div className="flex min-w-0 flex-col gap-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-bg-3 px-2 py-0.5 font-mono text-[11px] uppercase text-text-2">
                    {s.kind}
                  </span>
                  <span className="text-[14px] font-semibold text-text">
                    {s.name}
                  </span>
                  {!s.enabled && (
                    <span className="rounded bg-yellow-500/20 px-2 py-0.5 text-[11px] text-yellow-300">
                      disabled
                    </span>
                  )}
                </div>
                <dl className="grid grid-cols-1 gap-x-4 gap-y-0.5 text-[11px] sm:grid-cols-3">
                  <div className="flex gap-2">
                    <dt className="text-text-4">Last run</dt>
                    <dd className="font-mono text-text-2">
                      {formatDateShort(s.last_run_at)}
                    </dd>
                  </div>
                  <div className="flex gap-2 sm:col-span-2">
                    <dt className="text-text-4">Cursor</dt>
                    <dd className="truncate font-mono text-text-2">
                      {s.cursor ?? "—"}
                    </dd>
                  </div>
                </dl>
                {s.config_keys.length > 0 && (
                  <ul className="mt-1 flex flex-wrap gap-1">
                    {s.config_keys.map((k) => (
                      <li
                        key={k}
                        className="rounded border border-line bg-bg-3 px-1.5 py-0.5 font-mono text-[10px] text-text-3"
                      >
                        {k}
                      </li>
                    ))}
                  </ul>
                )}
                {s.last_error && (
                  <p className="mt-1 font-mono text-[11px] text-red">
                    {s.last_error}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={() => handleTrigger(s)}
                  disabled={trigger.isPending}
                >
                  Pull now
                </Button>
                <Button
                  variant="subtle"
                  size="sm"
                  onClick={() => handleDelete(s)}
                  disabled={del.isPending}
                  className="border-red-2/40 text-red hover:border-red-2/70 hover:text-red"
                >
                  Supprimer
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
