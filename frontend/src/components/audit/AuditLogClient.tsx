"use client";

/**
 * T-F-54 — Audit log viewer.
 *
 * Filtres : action, target_type, plage de dates. Table simple.
 * Fallback gracieux si endpoint Phase 4 pas livré.
 */
import { useState } from "react";

import { useAuditLog, type AuditEntry } from "@/hooks/queries/useAuditLog";
import { isUnavailable } from "@/lib/queries";

interface Props {
  sessionId: string;
}

function ActionBadge({ action }: { action: string }) {
  const cls = action.includes("delete")
    ? "bg-red/20 text-red"
    : action.includes("create")
      ? "bg-emerald/20 text-emerald"
      : action.includes("update")
        ? "bg-amber/20 text-amber"
        : "bg-line/70 text-text-3";
  return (
    <span
      className={`rounded px-2 py-0.5 font-mono text-[10px] font-bold ${cls}`}
    >
      {action}
    </span>
  );
}

function Row({ entry }: { entry: AuditEntry }) {
  return (
    <tr className="border-b border-line/40 align-top">
      <td className="py-2 font-mono text-[11px] text-text-3">
        {entry.timestamp.replace("T", " ").slice(0, 19)}
      </td>
      <td className="py-2">
        <ActionBadge action={entry.action} />
      </td>
      <td className="py-2 font-mono text-[11px] text-text-2">
        {entry.target_type}
        {entry.target_id && (
          <span className="text-text-4"> · {entry.target_id.slice(0, 12)}</span>
        )}
      </td>
      <td className="py-2 font-mono text-[11px] text-text-3">
        {entry.actor ?? "system"}
      </td>
      <td className="py-2">
        {entry.detail && Object.keys(entry.detail).length > 0 && (
          <details>
            <summary className="cursor-pointer text-[10px] text-text-4 hover:text-text">
              Détail
            </summary>
            <pre className="mt-1 overflow-x-auto rounded bg-bg-3 p-2 font-mono text-[10px] text-text-2">
              {JSON.stringify(entry.detail, null, 2)}
            </pre>
          </details>
        )}
      </td>
    </tr>
  );
}

export function AuditLogClient({ sessionId }: Props) {
  const [action, setAction] = useState("");
  const [targetType, setTargetType] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");

  const { data, isLoading, error } = useAuditLog(sessionId, {
    action: action || undefined,
    target_type: targetType || undefined,
    since: since || undefined,
    until: until || undefined,
  });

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
        Audit log pas encore exposé (endpoint <code>/audit</code> Phase 4
        backend en cours). Les événements sont déjà persistés côté serveur
        via <code>audit.record()</code> ; cette vue les listera dès que
        l'API de lecture sera livrée.
      </div>
    );
  }
  if (data.total === 0) {
    return (
      <p className="text-[13px] text-text-3">
        Aucun événement d'audit pour cette session avec ces filtres.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Action</span>
          <input
            value={action}
            onChange={(e) => setAction(e.target.value)}
            placeholder="ex: session.update"
            className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Type cible</span>
          <input
            value={targetType}
            onChange={(e) => setTargetType(e.target.value)}
            placeholder="ex: session, view"
            className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Depuis</span>
          <input
            type="date"
            value={since}
            onChange={(e) => setSince(e.target.value)}
            className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
          />
        </label>
        <label className="flex flex-col gap-1 text-[11px] text-text-3">
          <span>Jusqu'à</span>
          <input
            type="date"
            value={until}
            onChange={(e) => setUntil(e.target.value)}
            className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
          />
        </label>
      </div>
      <p className="text-[11px] text-text-4">
        {data.items.length} / {data.total} événements
      </p>
      <div className="overflow-x-auto rounded-md border border-line bg-bg-2">
        <table className="w-full text-[12px]">
          <thead>
            <tr className="border-b border-line text-left text-[10px] uppercase tracking-wider text-text-4">
              <th className="px-2 py-2">Timestamp</th>
              <th className="px-2 py-2">Action</th>
              <th className="px-2 py-2">Cible</th>
              <th className="px-2 py-2">Acteur</th>
              <th className="px-2 py-2">Détail</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((e) => (
              <Row key={e.id} entry={e} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
