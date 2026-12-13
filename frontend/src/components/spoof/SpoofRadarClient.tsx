"use client";

/**
 * T-F-47 / Phase 3.1 — Page Spoof Radar.
 *
 * - Banner alerte si > 1% du trafic est suspect.
 * - KPIs dont l'incertitude (hits indéterminés — timeout DNS, IP privée,
 *   ranges non chargées) affichée séparément du spoof avéré.
 * - Top IPs suspectes (DataTable virtualisée) avec score + raisons.
 * - Export "Block IPs" → liste IPs au format Cloudflare WAF / .htaccess
 *   (seuls les suspects à score fort sont proposés au blocage).
 */
import { useMemo, useState } from "react";

import { Button } from "@/components/ui";
import { TopSpoofIps } from "./TopSpoofIps";
import {
  isSpoofUnavailable,
  useSpoofRadar,
} from "@/hooks/queries/useSpoofs";
import { useStats } from "@/hooks/queries/useStats";

interface Props {
  sessionId: string;
}

type ExportFormat = "cloudflare" | "htaccess";

/** Score au-delà duquel on considère le spoof assez probable pour proposer
 * un blocage (signal fort = IP hors range officiel). */
const BLOCK_SCORE_THRESHOLD = 60;

function buildExport(ips: string[], format: ExportFormat): string {
  const unique = Array.from(new Set(ips.filter((ip) => ip)));
  if (format === "cloudflare") {
    // WAF expression list - one IP per line, Cloudflare accepts CIDR.
    return [
      "# Cloudflare WAF — IPs spoofantes détectées par logs-analyzer",
      "# Coller dans Security → WAF → Tools → IP Access Rules (1 par 1)",
      "# ou créer une expression : (ip.src in {" +
        unique.map((ip) => `${ip}`).join(" ") +
        "})",
      ...unique,
    ].join("\n");
  }
  // .htaccess Apache style.
  return [
    "# .htaccess — IPs spoofantes",
    "<RequireAll>",
    "  Require all granted",
    ...unique.map((ip) => `  Require not ip ${ip}`),
    "</RequireAll>",
  ].join("\n");
}

function copyToClipboard(text: string): Promise<void> | void {
  if (
    typeof navigator !== "undefined" &&
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === "function"
  ) {
    return navigator.clipboard.writeText(text);
  }
}

export function SpoofRadarClient({ sessionId }: Props) {
  const { data, isLoading } = useSpoofRadar(sessionId);
  const { data: stats } = useStats(sessionId);
  const [format, setFormat] = useState<ExportFormat>("cloudflare");
  const [copied, setCopied] = useState(false);

  const blockableIps = useMemo(() => {
    if (!data || isSpoofUnavailable(data)) return [] as string[];
    return (data.items ?? [])
      .filter((it) => it.score >= BLOCK_SCORE_THRESHOLD)
      .map((it) => it.client_ip);
  }, [data]);

  if (isLoading) {
    return <p className="text-[12px] italic text-text-3">Chargement…</p>;
  }
  if (!data || isSpoofUnavailable(data)) {
    return (
      <div className="rounded-md border border-line bg-bg-2 p-4 text-[13px] text-text-3">
        Analyse indisponible : l&apos;endpoint{" "}
        <code>/ai-bots/spoof-radar</code> n&apos;a pas répondu (session en
        cours de traitement ou backend injoignable).
      </div>
    );
  }

  const items = data.items ?? [];
  const totalSuspectHits = data.total_suspect_hits ?? 0;
  const totalInconclusive = items.reduce(
    (acc, it) => acc + (it.inconclusive_hits ?? 0),
    0,
  );
  const totalTraffic =
    (stats as { total_hits?: number } | undefined)?.total_hits ?? 0;
  const spoofRatio =
    totalTraffic > 0 ? (totalSuspectHits / totalTraffic) * 100 : 0;
  const showAlert = spoofRatio > 1;

  if (items.length === 0) {
    return (
      <p className="text-[13px] text-text-3">
        Aucune IP suspecte détectée. Tous les bots annoncés ont leur reverse
        DNS / IP range vérifiés.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      {showAlert && (
        <div
          role="alert"
          className="rounded-md border border-red/40 bg-red/10 px-4 py-3 text-[13px] text-red"
        >
          <strong className="text-red">Alerte spoof :</strong>{" "}
          {spoofRatio.toFixed(2)}% du trafic mesuré provient d&apos;IPs
          suspectes (User-Agent bot mais authenticité non confirmée).
          Vérifier les raisons par IP avant de bloquer au niveau CDN/serveur.
        </div>
      )}

      <section className="flex flex-col gap-3">
        <h2 className="text-[14px] font-bold text-text">KPIs</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-md border border-line bg-bg-2 p-3">
            <div className="text-[10px] uppercase tracking-wider text-text-4">
              IPs suspectes
            </div>
            <div className="mt-1 font-mono text-[18px] font-bold text-red">
              {items.length.toLocaleString("fr-FR")}
            </div>
          </div>
          <div className="rounded-md border border-line bg-bg-2 p-3">
            <div className="text-[10px] uppercase tracking-wider text-text-4">
              Hits suspects
            </div>
            <div className="mt-1 font-mono text-[18px] font-bold text-amber">
              {totalSuspectHits.toLocaleString("fr-FR")}
            </div>
          </div>
          <div className="rounded-md border border-line bg-bg-2 p-3">
            <div className="text-[10px] uppercase tracking-wider text-text-4">
              Ratio trafic
            </div>
            <div
              className={
                "mt-1 font-mono text-[18px] font-bold " +
                (spoofRatio > 1 ? "text-red" : "text-emerald")
              }
            >
              {spoofRatio.toFixed(2)}%
            </div>
          </div>
          <div
            className="rounded-md border border-line bg-bg-2 p-3"
            title="Hits dont l'authenticité n'a pas pu être tranchée (timeout DNS, IP privée, ranges non chargées). Ce n'est pas du spoof avéré."
          >
            <div className="text-[10px] uppercase tracking-wider text-text-4">
              Hits indéterminés
            </div>
            <div className="mt-1 font-mono text-[18px] font-bold text-sky-400">
              {totalInconclusive.toLocaleString("fr-FR")}
            </div>
          </div>
        </div>
      </section>

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-[14px] font-bold text-text">
            Top IPs suspectes
          </h2>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-2 text-[11px] text-text-3">
              <span>Export</span>
              <select
                value={format}
                onChange={(e) =>
                  setFormat(e.target.value as ExportFormat)
                }
                aria-label="Format d'export"
                className="rounded border border-line bg-bg-2 px-2 py-1 text-[12px] text-text"
              >
                <option value="cloudflare">Cloudflare</option>
                <option value="htaccess">.htaccess</option>
              </select>
            </label>
            <Button
              variant="subtle"
              size="sm"
              type="button"
              disabled={blockableIps.length === 0}
              onClick={async () => {
                const txt = buildExport(blockableIps, format);
                await copyToClipboard(txt);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
            >
              {copied ? "Copié !" : `Copier les IPs (score ≥ ${BLOCK_SCORE_THRESHOLD})`}
            </Button>
          </div>
        </div>
        <TopSpoofIps sessionId={sessionId} items={items} />
      </section>
    </div>
  );
}
