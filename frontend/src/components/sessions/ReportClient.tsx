"use client";

/**
 * Phase 6.6 — Point d'accès au rapport imprimable d'une session + envoi
 * par e-mail.
 *
 * Le rapport est un document HTML autonome servi par le backend
 * (GET /sessions/{id}/report.html, via le proxy BFF authentifié) :
 * l'ouvrir dans un onglet puis « Imprimer → Enregistrer en PDF ».
 * L'envoi e-mail passe par POST /report/email (SMTP côté serveur).
 */

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

interface Props {
  sessionId: string;
}

interface ShareResult {
  id: string;
  url: string;
  expires_at: string | null;
}

export function ReportClient({ sessionId }: Props) {
  const reportUrl = `/api/v1/sessions/${encodeURIComponent(sessionId)}/report.html`;
  const [to, setTo] = useState("");
  const [ttlDays, setTtlDays] = useState<string>("30");
  const [copied, setCopied] = useState(false);

  const share = useMutation({
    mutationFn: async (ttl: number | null): Promise<ShareResult> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/report/share`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ttl_days: ttl }),
        },
      );
      if (!res.ok) throw new Error(`partage ${res.status}`);
      return (await res.json()) as ShareResult;
    },
  });

  const email = useMutation({
    mutationFn: async (recipient: string): Promise<{ to: string }> => {
      const res = await fetch(
        `/api/v1/sessions/${encodeURIComponent(sessionId)}/report/email`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ to: recipient }),
        },
      );
      if (!res.ok) {
        let detail = `email ${res.status}`;
        if (res.status === 503) {
          detail =
            "Diffusion e-mail non configurée (SMTP absent côté serveur).";
        } else {
          try {
            const body = (await res.json()) as {
              error?: { message?: string };
              detail?: string;
            };
            detail = body.error?.message ?? body.detail ?? detail;
          } catch {
            // corps non JSON.
          }
        }
        throw new Error(detail);
      }
      return (await res.json()) as { to: string };
    },
  });

  return (
    <div className="flex flex-col gap-4">
      <p className="m-0 max-w-prose text-[13px] text-text-3">
        Le rapport reprend la synthèse exécutive de la session — KPIs,
        activité des bots, gaspillage du crawl, codes de statut et top URLs.
        Ouvrez-le, puis <span className="text-text-2">Imprimer →
        Enregistrer en PDF</span> dans votre navigateur.
      </p>
      <div className="flex flex-wrap gap-2.5">
        <a
          href={reportUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex h-9 items-center rounded-md border border-blue/50 bg-blue/10 px-4 text-[13px] font-semibold text-blue no-underline hover:bg-blue/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue"
        >
          Ouvrir le rapport imprimable
        </a>
        <a
          href={`${reportUrl}?download=1`}
          className="inline-flex h-9 items-center rounded-md border border-line bg-bg-2 px-4 text-[13px] font-semibold text-text-2 no-underline hover:text-text"
        >
          Télécharger le HTML
        </a>
      </div>

      <form
        className="flex flex-wrap items-end gap-2 border-t border-line pt-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (to.trim()) email.mutate(to.trim());
        }}
      >
        <label className="flex flex-col gap-1 text-[11px] text-text-4">
          <span>Envoyer par e-mail</span>
          <input
            type="email"
            value={to}
            onChange={(e) => setTo(e.target.value)}
            placeholder="destinataire@exemple.com"
            aria-label="Destinataire du rapport"
            className="h-9 w-64 rounded-md border border-line bg-bg-2 px-2 text-[13px] text-text outline-none focus:border-cyan"
          />
        </label>
        <button
          type="submit"
          disabled={!to.trim() || email.isPending}
          className="h-9 rounded-md border border-line bg-bg-2 px-4 text-[13px] font-semibold text-text-2 hover:text-text disabled:opacity-50"
        >
          {email.isPending ? "Envoi…" : "Envoyer"}
        </button>
        {email.isSuccess && (
          <span role="status" className="text-[12px] text-emerald">
            ✓ Rapport envoyé à {email.data.to}.
          </span>
        )}
        {email.isError && (
          <span role="alert" className="text-[12px] text-red">
            {email.error.message}
          </span>
        )}
      </form>

      <div className="flex flex-col gap-2 border-t border-line pt-4">
        <div className="flex flex-wrap items-end gap-2">
          <label className="flex flex-col gap-1 text-[11px] text-text-4">
            <span>Lien de partage (snapshot figé)</span>
            <select
              value={ttlDays}
              onChange={(e) => setTtlDays(e.target.value)}
              aria-label="Expiration du lien"
              className="h-9 rounded-md border border-line bg-bg-2 px-2 text-[13px] text-text outline-none focus:border-cyan"
            >
              <option value="7">Expire dans 7 j</option>
              <option value="30">Expire dans 30 j</option>
              <option value="90">Expire dans 90 j</option>
              <option value="none">Sans expiration</option>
            </select>
          </label>
          <button
            type="button"
            disabled={share.isPending}
            onClick={() => {
              setCopied(false);
              share.mutate(ttlDays === "none" ? null : Number(ttlDays));
            }}
            className="h-9 rounded-md border border-line bg-bg-2 px-4 text-[13px] font-semibold text-text-2 hover:text-text disabled:opacity-50"
          >
            {share.isPending ? "Création…" : "Créer un lien"}
          </button>
        </div>
        {share.isSuccess && (
          <div className="flex flex-wrap items-center gap-2">
            <input
              readOnly
              value={
                typeof window !== "undefined"
                  ? window.location.origin + share.data.url
                  : share.data.url
              }
              aria-label="Lien de partage"
              onFocus={(e) => e.currentTarget.select()}
              className="h-8 w-80 rounded-md border border-line bg-bg px-2 font-mono text-[11px] text-text-2 outline-none"
            />
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard
                  ?.writeText(window.location.origin + share.data.url)
                  .then(() => setCopied(true));
              }}
              className="h-8 rounded-md border border-line bg-bg-2 px-3 text-[12px] font-semibold text-text-2 hover:text-text"
            >
              {copied ? "Copié ✓" : "Copier"}
            </button>
            <span className="text-[11px] text-text-4">
              {share.data.expires_at
                ? `expire le ${share.data.expires_at.slice(0, 10)}`
                : "sans expiration"}
            </span>
          </div>
        )}
        {share.isError && (
          <span role="alert" className="text-[12px] text-red">
            {share.error.message}
          </span>
        )}
      </div>
    </div>
  );
}
