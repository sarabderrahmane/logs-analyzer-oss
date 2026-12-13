"use client";

/**
 * Phase E — Panneaux GSC × logs × crawl.
 *
 * - GscImportPanel : upload CSV (Pages ou Queries) + historique d'imports.
 * - GscOverlapKpis : 4 KPIs URLs GSC vs logs vs crawl.
 * - GscNoCrawlTable / GscNoClicksTable / GscHighPrLowImpressionsTable / GscTopQueriesTable.
 * - GscBoard : page-level wrapper avec sélecteur bot.
 */

import { useRef, useState } from "react";

import { ChartEmptyHint } from "@/components/charts/ChartEmptyHint";
import {
  Button,
  ErrorState,
  Input,
  KpiCard,
  SectionCard,
  Select,
  Skeleton,
} from "@/components/ui";
import {
  useGscConnect,
  useGscHighPrLowImpressions,
  useGscImports,
  useGscOverlap,
  useGscPagesNoClicks,
  useGscPagesNoCrawl,
  useGscProperties,
  useGscSync,
  useGscTopQueries,
  useGscUpload,
} from "@/hooks/queries/useGsc";
import { cn } from "@/lib/cn";

const BOT_OPTIONS = [
  { value: "googlebot", label: "Googlebot" },
  { value: "bingbot", label: "Bingbot" },
  { value: "all", label: "Tous bots" },
];

// ---------------------------------------------------------------------------
// Import panel
// ---------------------------------------------------------------------------

export function GscImportPanel({ sessionId }: { sessionId: string }) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [label, setLabel] = useState("");
  const [error, setError] = useState<string | null>(null);
  const upload = useGscUpload();
  const imports = useGscImports(sessionId);

  async function handleSubmit() {
    setError(null);
    const file = fileInput.current?.files?.[0];
    if (!file) {
      setError("Veuillez choisir un fichier CSV (Pages ou Queries).");
      return;
    }
    try {
      await upload.mutateAsync({
        sessionId,
        file,
        label: label || undefined,
      });
      if (fileInput.current) fileInput.current.value = "";
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <SectionCard
      eyebrow="Phase E"
      title="Importer un export Google Search Console"
      description={
        "Téléchargez l'export CSV depuis l'UI GSC (Performance → Pages " +
        "ou Performance → Queries) puis chargez-le ici. L'auto-détection " +
        "reconnaît le format Pages ou Queries (FR/EN)."
      }
    >
      <div className="flex flex-col gap-3">
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="gsc-file"
            className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
          >
            Fichier CSV
          </label>
          <input
            id="gsc-file"
            ref={fileInput}
            type="file"
            accept=".csv,text/csv,application/vnd.ms-excel"
            className="block w-full cursor-pointer rounded-md border border-line bg-bg px-3 py-2 text-[12px] text-text-2 file:mr-3 file:cursor-pointer file:rounded file:border-0 file:bg-line file:px-3 file:py-1 file:text-[11px] file:text-text"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="gsc-label"
            className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
          >
            Libellé (optionnel)
          </label>
          <Input
            id="gsc-label"
            placeholder="ex. GSC pages — avril 2026"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            maxLength={200}
          />
        </div>
        {error && <ErrorState title="Échec de l'import GSC" details={error} />}
        <div>
          <Button
            variant="primary"
            size="sm"
            onClick={handleSubmit}
            disabled={upload.isPending}
          >
            {upload.isPending ? "Import en cours…" : "Importer"}
          </Button>
        </div>

        {upload.data && (
          <div className="rounded-md border border-line bg-bg/40 p-3 text-[12px] text-text-2">
            <p className="m-0 font-semibold text-text">
              Import {upload.data.kind} réussi
            </p>
            <p className="m-0 mt-1 text-text-3">
              {upload.data.rows.toLocaleString("fr-FR")} lignes ·{" "}
              {upload.data.duration_ms} ms ·{" "}
              {upload.data.invalid_rows} invalides
            </p>
          </div>
        )}

        {imports.data && imports.data.length > 0 && (
          <table className="mt-2 w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-line text-text-5">
                <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                  Importé le
                </th>
                <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                  Type
                </th>
                <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                  Label
                </th>
                <th className="py-2 text-[10px] font-bold uppercase tracking-[0.14em]">
                  Fichier
                </th>
                <th className="py-2 text-right text-[10px] font-bold uppercase tracking-[0.14em]">
                  Lignes
                </th>
              </tr>
            </thead>
            <tbody>
              {imports.data.map((r) => (
                <tr key={r.id} className="border-b border-line">
                  <td className="py-2 font-mono text-[11px] text-text-3">
                    {new Date(r.imported_at).toLocaleString("fr-FR", {
                      day: "2-digit",
                      month: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </td>
                  <td className="py-2 font-mono text-[11px] text-text-2">
                    {r.kind}
                  </td>
                  <td className="py-2 text-[12px] text-text-2">
                    {r.label ?? "—"}
                  </td>
                  <td className="py-2 font-mono text-[11px] text-text-4">
                    {r.file_name ?? "—"}
                  </td>
                  <td className="py-2 text-right font-mono text-[12px] text-text-2">
                    {r.row_count.toLocaleString("fr-FR")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </SectionCard>
  );
}

// ---------------------------------------------------------------------------
// Overlap KPIs
// ---------------------------------------------------------------------------

interface BotProp {
  sessionId: string;
  bot: string;
}

export function GscOverlapKpis({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useGscOverlap(sessionId, { bot });
  if (isLoading || !data) {
    return (
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-[100px] rounded-lg" />
        ))}
      </div>
    );
  }
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <KpiCard
        label="URLs GSC"
        value={data.gsc_total.toLocaleString("fr-FR")}
        tone="info"
        sublabel={`${data.logs_total.toLocaleString("fr-FR")} dans logs · ${data.crawl_total.toLocaleString("fr-FR")} crawl`}
      />
      <KpiCard
        label="GSC ∩ Logs"
        value={data.gsc_and_logs.toLocaleString("fr-FR")}
        tone="success"
      />
      <KpiCard
        label="GSC ∩ Crawl"
        value={data.gsc_and_crawl.toLocaleString("fr-FR")}
        tone="violet"
      />
      <KpiCard
        label="GSC seul"
        value={data.gsc_only.toLocaleString("fr-FR")}
        tone="warning"
        sublabel="Ni logs, ni crawl"
      />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tables
// ---------------------------------------------------------------------------

export function GscNoCrawlTable({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useGscPagesNoCrawl(sessionId, {
    bot,
    minImpressions: 10,
    limit: 50,
  });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return <ChartEmptyHint subject="Les pages avec impressions sans crawl bot" />;
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL</Th>
          <Th align="right">Impressions</Th>
          <Th align="right">Clics</Th>
          <Th align="right">Position</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.page_url} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.page_url}>{r.page_url}</span>
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-2">
              {r.impressions.toLocaleString("fr-FR")}
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-3">
              {r.clicks.toLocaleString("fr-FR")}
            </Td>
            <Td align="right" className="font-mono text-[11px] text-text-4">
              {r.position !== null ? r.position.toFixed(1) : "—"}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function GscNoClicksTable({ sessionId, bot }: BotProp) {
  const { data, isLoading } = useGscPagesNoClicks(sessionId, {
    bot,
    minBotHits: 1,
    limit: 50,
  });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return <ChartEmptyHint subject="Les pages crawlées sans clic" />;
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL</Th>
          <Th align="right">Hits {bot}</Th>
          <Th align="right">Impressions</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.url} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.url}>{r.url}</span>
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-2">
              {r.hits.toLocaleString("fr-FR")}
            </Td>
            <Td align="right" className="font-mono text-[11px] text-text-3">
              {r.impressions.toLocaleString("fr-FR")}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function GscHighPrLowImpressionsTable({ sessionId }: { sessionId: string }) {
  const { data, isLoading } = useGscHighPrLowImpressions(sessionId, {
    quantile: 0.7,
    maxImpressions: 10,
    limit: 50,
  });
  if (isLoading) return <Skeleton className="h-[200px] rounded-md" />;
  if (!data || data.length === 0) {
    return (
      <p className="rounded-md border border-line bg-bg/40 p-4 text-[12px] text-text-3">
        Importez d'abord un crawl CrawlObserver et un export GSC pour voir les
        pages PageRank fort sans visibilité.
      </p>
    );
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="border-b border-line text-text-5">
          <Th>URL</Th>
          <Th align="right">PageRank</Th>
          <Th align="right">Impressions</Th>
          <Th align="right">Clics</Th>
        </tr>
      </thead>
      <tbody>
        {data.map((r) => (
          <tr key={r.url} className="border-b border-line">
            <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
              <span title={r.url}>{r.url}</span>
            </Td>
            <Td align="right" className="font-mono text-[11px] text-text-2">
              {r.pagerank !== null ? r.pagerank.toFixed(4) : "—"}
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-2">
              {r.impressions.toLocaleString("fr-FR")}
            </Td>
            <Td align="right" className="font-mono text-[12px] text-text-3">
              {r.clicks.toLocaleString("fr-FR")}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function GscTopQueriesTable({ sessionId }: { sessionId: string }) {
  const [sort, setSort] = useState<"clicks" | "impressions">("clicks");
  const { data, isLoading } = useGscTopQueries(sessionId, { sort, limit: 50 });
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <span className="text-[10px] uppercase tracking-wider text-text-4">Tri</span>
        <Button
          variant={sort === "clicks" ? "primary" : "subtle"}
          size="sm"
          onClick={() => setSort("clicks")}
        >
          Clics
        </Button>
        <Button
          variant={sort === "impressions" ? "primary" : "subtle"}
          size="sm"
          onClick={() => setSort("impressions")}
        >
          Impressions
        </Button>
      </div>
      {isLoading ? (
        <Skeleton className="h-[200px] rounded-md" />
      ) : !data || data.length === 0 ? (
        <ChartEmptyHint subject="Le top des requêtes GSC" />
      ) : (
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-line text-text-5">
              <Th>Requête</Th>
              <Th align="right">Clics</Th>
              <Th align="right">Impressions</Th>
              <Th align="right">CTR</Th>
              <Th align="right">Position</Th>
            </tr>
          </thead>
          <tbody>
            {data.map((r, i) => (
              <tr key={`${r.query}-${i}`} className="border-b border-line">
                <Td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap pr-3 text-[12px]">
                  <span title={r.query}>{r.query}</span>
                </Td>
                <Td align="right" className="font-mono text-[12px] text-text-2">
                  {r.clicks.toLocaleString("fr-FR")}
                </Td>
                <Td align="right" className="font-mono text-[11px] text-text-3">
                  {r.impressions.toLocaleString("fr-FR")}
                </Td>
                <Td align="right" className="font-mono text-[11px] text-text-3">
                  {r.ctr !== null ? `${(r.ctr * 100).toFixed(2)}%` : "—"}
                </Td>
                <Td align="right" className="font-mono text-[11px] text-text-4">
                  {r.position !== null ? r.position.toFixed(1) : "—"}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Connect & sync panel — Service Account API alternative au CSV upload
// ---------------------------------------------------------------------------

function defaultDateRange(): { from: string; to: string } {
  const today = new Date();
  const to = today.toISOString().slice(0, 10);
  const past = new Date(today);
  past.setDate(past.getDate() - 30);
  const from = past.toISOString().slice(0, 10);
  return { from, to };
}

export function GscConnectPanel({ sessionId }: { sessionId: string }) {
  const properties = useGscProperties(sessionId);
  const connect = useGscConnect();
  const sync = useGscSync();
  const [selected, setSelected] = useState("");
  const [{ from, to }, setRange] = useState(defaultDateRange);
  const [error, setError] = useState<string | null>(null);

  const items = properties.data?.items ?? [];
  const current = properties.data?.selected ?? null;
  const chosen = selected || current || "";

  async function handleConnect() {
    setError(null);
    if (!chosen) {
      setError("Choisis une propriete dans la liste.");
      return;
    }
    try {
      await connect.mutateAsync({ sessionId, property: chosen });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function handleSync() {
    setError(null);
    try {
      await sync.mutateAsync({ sessionId, from, to });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const propertiesError = properties.isError
    ? properties.error instanceof Error
      ? properties.error.message
      : String(properties.error)
    : null;

  return (
    <SectionCard
      eyebrow="Phase 2"
      title="Synchroniser depuis Search Console (Service Account)"
      description={
        "Alternative au CSV : si la propriete est autorisee pour le Service " +
        "Account de l'instance, on pull Pages + Queries directement depuis " +
        "l'API. Sinon, garde l'upload CSV en dessous."
      }
    >
      <div className="flex flex-col gap-3">
        {propertiesError && (
          <ErrorState
            title="Service Account non configure ou non joignable"
            details={propertiesError}
          />
        )}

        {!propertiesError && properties.isPending && (
          <Skeleton className="h-9 w-full" />
        )}

        {!propertiesError && !properties.isPending && items.length === 0 && (
          <p className="m-0 text-[12px] text-text-3">
            Aucune propriete accessible. Ajoute le Service Account dans
            Search Console &gt; Settings &gt; Users.
          </p>
        )}

        {items.length > 0 && (
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="gsc-property"
                className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
              >
                Propriete GSC
              </label>
              <Select
                id="gsc-property"
                value={chosen}
                onChange={(e) => setSelected(e.target.value)}
                className="min-w-[260px]"
              >
                <option value="">— Choisir —</option>
                {items.map((p) => (
                  <option key={p.siteUrl} value={p.siteUrl}>
                    {p.siteUrl} ({p.permissionLevel})
                  </option>
                ))}
              </Select>
            </div>
            <Button
              variant="subtle"
              size="sm"
              onClick={handleConnect}
              disabled={connect.isPending || !chosen || chosen === current}
            >
              {connect.isPending
                ? "Liaison…"
                : chosen === current
                  ? "Liee"
                  : "Lier a la session"}
            </Button>
          </div>
        )}

        {current && (
          <div className="flex flex-wrap items-end gap-3 border-t border-line pt-3">
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="gsc-from"
                className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
              >
                Du
              </label>
              <Input
                id="gsc-from"
                type="date"
                value={from}
                onChange={(e) => setRange((r) => ({ ...r, from: e.target.value }))}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor="gsc-to"
                className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-3"
              >
                Au
              </label>
              <Input
                id="gsc-to"
                type="date"
                value={to}
                onChange={(e) => setRange((r) => ({ ...r, to: e.target.value }))}
              />
            </div>
            <Button
              variant="primary"
              size="sm"
              onClick={handleSync}
              disabled={sync.isPending}
            >
              {sync.isPending ? "Sync en cours…" : "Sync depuis GSC"}
            </Button>
          </div>
        )}

        {error && <ErrorState title="Echec sync GSC" details={error} />}

        {sync.data && (
          <div className="rounded-md border border-line bg-bg/40 p-3 text-[12px] text-text-2">
            <p className="m-0 font-semibold text-text">
              Sync API reussi
            </p>
            <p className="m-0 mt-1 text-text-3">
              {sync.data.rows.toLocaleString("fr-FR")} lignes ·{" "}
              {sync.data.duration_ms} ms
            </p>
          </div>
        )}
      </div>
    </SectionCard>
  );
}

// ---------------------------------------------------------------------------
// Page-level wrapper
// ---------------------------------------------------------------------------

export function GscBoard({ sessionId }: { sessionId: string }) {
  const [bot, setBot] = useState("googlebot");
  return (
    <div className="flex flex-col gap-5">
      <GscConnectPanel sessionId={sessionId} />
      <GscImportPanel sessionId={sessionId} />

      <div className="flex items-center gap-3">
        <span className="text-[11px] font-semibold uppercase tracking-[0.1em] text-text-4">
          Bot
        </span>
        <Select
          value={bot}
          onChange={(e) => setBot(e.target.value)}
          className="max-w-[200px]"
        >
          {BOT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      </div>

      <GscOverlapKpis sessionId={sessionId} bot={bot} />

      <SectionCard
        eyebrow="Opportunité"
        title="Pages avec impressions GSC mais pas de crawl bot"
        description="Top trafic potentiel inexploité — Googlebot ne voit pas ces URLs."
      >
        <GscNoCrawlTable sessionId={sessionId} bot={bot} />
      </SectionCard>

      <SectionCard
        eyebrow="Waste"
        title="Pages crawlées par le bot mais 0 clic GSC"
        description="Budget crawl consommé sans aucune visibilité dans les SERPs."
      >
        <GscNoClicksTable sessionId={sessionId} bot={bot} />
      </SectionCard>

      <SectionCard
        eyebrow="Mismatch"
        title="PageRank fort, impressions faibles"
        description="Les pages les mieux maillées en interne devraient ranker — sinon : problème SEO on-page."
      >
        <GscHighPrLowImpressionsTable sessionId={sessionId} />
      </SectionCard>

      <SectionCard
        eyebrow="Performance"
        title="Top requêtes GSC"
      >
        <GscTopQueriesTable sessionId={sessionId} />
      </SectionCard>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tiny helpers
// ---------------------------------------------------------------------------

function Th({
  children,
  align = "left",
}: {
  children: React.ReactNode;
  align?: "left" | "right";
}) {
  return (
    <th
      scope="col"
      className={cn(
        "py-2 text-[10px] font-bold uppercase tracking-[0.14em]",
        align === "right" && "text-right",
      )}
    >
      {children}
    </th>
  );
}

function Td({
  children,
  align = "left",
  className,
}: {
  children: React.ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <td
      className={cn(
        "py-2",
        align === "right" && "text-right",
        className,
      )}
    >
      {children}
    </td>
  );
}
