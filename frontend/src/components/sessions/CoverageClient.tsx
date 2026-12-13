"use client";

/**
 * Phase 6.3 — Complétude temporelle des logs.
 *
 * KPIs de couverture, liste des jours totalement absents et détail des
 * jours à couverture horaire partielle (bande 0-23 h, heures manquantes
 * en rouge). Bords de fenêtre exclus côté backend (partiels par
 * construction).
 */

import {
  useCoverage,
  type ArrivalLag,
  type FormatDrift,
  type PartialDay,
} from "@/hooks/queries/useCoverage";
import { KpiCard, Skeleton } from "@/components/ui";
import { cn } from "@/lib/cn";

interface Props {
  sessionId: string;
}

/** ISO "2026-04-14T09:30:00" → "2026-04-14 09:30" (compact, lisible). */
function fmtDateTime(iso: string): string {
  return iso.replace("T", " ").slice(0, 16);
}

function ArrivalLagSection({ lag }: { lag: ArrivalLag }) {
  const medianTone =
    lag.median_lag_hours < 6
      ? ("success" as const)
      : lag.median_lag_hours <= lag.late_threshold_hours
        ? ("warning" as const)
        : ("danger" as const);
  return (
    <section aria-label="Retard d'arrivée des logs">
      <h2 className="m-0 mb-2 text-[13px] font-bold text-text">
        Retard d'arrivée des logs
        <span className="ml-2 font-normal text-text-4">
          {lag.files_measured.toLocaleString("fr-FR")} fichier
          {lag.files_measured > 1 ? "s" : ""} mesuré
          {lag.files_measured > 1 ? "s" : ""}
        </span>
      </h2>
      <p className="m-0 mb-3 max-w-prose text-[12px] text-text-3">
        Écart entre le dernier événement d'un fichier et son ingestion. Un
        retard élevé signifie que le « présent » du produit reflète en réalité
        des données plus anciennes — à savoir avant d'interpréter une tendance
        récente.
      </p>
      <div className="mb-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Retard médian"
          value={`${lag.median_lag_hours.toLocaleString("fr-FR")} h`}
          sublabel="moitié des fichiers en deçà"
          tone={medianTone}
        />
        <KpiCard
          label="Retard p90"
          value={`${lag.p90_lag_hours.toLocaleString("fr-FR")} h`}
          sublabel="90ᵉ centile"
        />
        <KpiCard
          label="Retard max"
          value={`${lag.max_lag_hours.toLocaleString("fr-FR")} h`}
          sublabel="fichier le plus tardif"
          tone={
            lag.max_lag_hours > lag.late_threshold_hours ? "warning" : "success"
          }
        />
        <KpiCard
          label="Fichiers en retard"
          value={`${lag.late_files}${
            lag.late_files ? ` (${lag.late_pct.toLocaleString("fr-FR")} %)` : ""
          }`}
          sublabel={`> ${lag.late_threshold_hours} h`}
          tone={lag.late_files ? "danger" : "success"}
        />
      </div>
      <p className="m-0 mb-2 text-[11px] text-text-4">
        Dernier événement observé{" "}
        <span className="font-mono text-text-3">
          {fmtDateTime(lag.most_recent_event)}
        </span>{" "}
        · dernière ingestion{" "}
        <span className="font-mono text-text-3">
          {fmtDateTime(lag.most_recent_ingest)}
        </span>
      </p>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-[12px]">
          <thead>
            <tr className="border-b border-line text-left text-[10px] uppercase tracking-[0.12em] text-text-4">
              <th className="py-1.5 pr-4 font-semibold">Fichier</th>
              <th className="py-1.5 pr-4 font-semibold">Dernier événement</th>
              <th className="py-1.5 pr-4 font-semibold">Ingéré</th>
              <th className="py-1.5 pr-4 font-semibold">Retard</th>
              <th className="py-1.5 font-semibold">Hits</th>
            </tr>
          </thead>
          <tbody>
            {lag.files.map((f) => {
              const late = f.lag_hours > lag.late_threshold_hours;
              return (
                <tr key={f.file_name} className="border-b border-line/50">
                  <td className="max-w-0 truncate py-1.5 pr-4 font-mono text-text">
                    {f.file_name}
                  </td>
                  <td className="py-1.5 pr-4 font-mono text-text-3">
                    {fmtDateTime(f.window_end)}
                  </td>
                  <td className="py-1.5 pr-4 font-mono text-text-3">
                    {fmtDateTime(f.ingested_at)}
                  </td>
                  <td
                    className={cn(
                      "py-1.5 pr-4 font-mono",
                      late ? "font-bold text-amber" : "text-text-3",
                    )}
                  >
                    {f.lag_hours.toLocaleString("fr-FR")} h
                  </td>
                  <td className="py-1.5 font-mono text-text-3">
                    {f.parsed_hits.toLocaleString("fr-FR")}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {lag.files_truncated && (
          <p className="mt-1 text-[10px] text-text-4">
            (20 fichiers les plus récemment ingérés)
          </p>
        )}
      </div>
    </section>
  );
}

function HourStrip({ day }: { day: PartialDay }) {
  const missing = new Set(day.missing_hours);
  return (
    <div
      className="flex gap-px"
      role="img"
      aria-label={`${day.date} : heures manquantes ${day.missing_hours.join(", ")}`}
    >
      {Array.from({ length: 24 }, (_, h) => (
        <span
          key={h}
          title={`${String(h).padStart(2, "0")}h — ${
            missing.has(h) ? "aucun hit" : "couvert"
          }`}
          className={cn(
            "h-4 w-2 rounded-[2px]",
            missing.has(h) ? "bg-red/70" : "bg-emerald-3/40",
          )}
        />
      ))}
    </div>
  );
}

function FormatDriftSection({ drift }: { drift: FormatDrift }) {
  const clean = !drift.multiple_formats && drift.high_rejection_files.length === 0;
  if (clean) return null;
  return (
    <section aria-label="Dérive de format">
      <h2 className="m-0 mb-2 text-[13px] font-bold text-text">
        Dérive de format
        {drift.multiple_formats && (
          <span className="ml-2 font-normal text-amber">
            {drift.formats.length} formats détectés
          </span>
        )}
      </h2>
      <p className="m-0 mb-2 max-w-prose text-[12px] text-text-3">
        Un changement de format en cours de collecte (ou un pic de lignes
        rejetées) casse silencieusement l&apos;extraction des champs — vérifiez
        que vos sources livrent un format homogène.
      </p>
      {drift.formats.length > 1 && (
        <ul className="m-0 mb-3 flex list-none flex-wrap gap-1.5 p-0">
          {drift.formats.map((f) => (
            <li
              key={f.detected_format}
              className="rounded border border-amber/40 bg-amber/10 px-2 py-0.5 font-mono text-[11px] text-amber"
            >
              {f.detected_format} · {f.parsed_hits.toLocaleString("fr-FR")} hits
            </li>
          ))}
        </ul>
      )}
      {drift.high_rejection_files.length > 0 && (
        <div className="overflow-x-auto">
          <p className="m-0 mb-1 text-[11px] text-text-4">
            Fichiers au taux de rejet &gt; {drift.rejection_threshold_pct} % (rejet
            global {drift.overall_rejected_pct.toLocaleString("fr-FR")} %)
          </p>
          <table className="w-full border-collapse text-[12px]">
            <thead>
              <tr className="border-b border-line text-left text-[10px] uppercase tracking-[0.12em] text-text-4">
                <th className="py-1.5 pr-4 font-semibold">Fichier</th>
                <th className="py-1.5 pr-4 font-semibold">Format</th>
                <th className="py-1.5 pr-4 font-semibold">Rejet</th>
                <th className="py-1.5 font-semibold">Lignes</th>
              </tr>
            </thead>
            <tbody>
              {drift.high_rejection_files.map((f) => (
                <tr key={f.file_name} className="border-b border-line/50">
                  <td className="max-w-0 truncate py-1.5 pr-4 font-mono text-text">
                    {f.file_name}
                  </td>
                  <td className="py-1.5 pr-4 font-mono text-text-3">
                    {f.detected_format || "—"}
                  </td>
                  <td className="py-1.5 pr-4 font-mono font-bold text-red">
                    {f.rejected_pct.toLocaleString("fr-FR")} %
                  </td>
                  <td className="py-1.5 font-mono text-text-3">
                    {f.rejected_lines.toLocaleString("fr-FR")}/
                    {f.total_lines.toLocaleString("fr-FR")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function CoverageClient({ sessionId }: Props) {
  const { data, isLoading } = useCoverage(sessionId);

  if (isLoading) {
    return <Skeleton className="h-40" />;
  }
  if (!data || data.state === "unavailable") {
    return (
      <p className="text-[13px] text-text-3" role="alert">
        Impossible de calculer la couverture pour le moment — réessayez plus
        tard.
      </p>
    );
  }
  if (data.state === "no-hits" || !data.report) {
    return (
      <p className="text-[13px] text-text-3">
        La session n'a pas encore de hits ingérés : la couverture sera
        calculée après la première ingestion.
      </p>
    );
  }

  const r = data.report;
  const complete =
    r.missing_days.length === 0 &&
    r.partial_days.length === 0 &&
    r.duplicate_hits === 0;
  const coverageTone =
    r.day_coverage_pct >= 99
      ? ("success" as const)
      : r.day_coverage_pct >= 90
        ? ("warning" as const)
        : ("danger" as const);

  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Couverture jours"
          value={`${r.day_coverage_pct.toLocaleString("fr-FR")} %`}
          sublabel={`${r.days_present}/${r.days_expected} jours avec hits`}
          tone={coverageTone}
        />
        <KpiCard
          label="Fenêtre observée"
          value={
            <span className="font-mono text-[15px]">
              {r.window_start} → {r.window_end}
            </span>
          }
          sublabel="premier → dernier hit"
        />
        <KpiCard
          label="Jours manquants"
          value={`${r.missing_days.length}${r.missing_days_truncated ? "+" : ""}`}
          sublabel="aucun hit sur 24 h"
          tone={r.missing_days.length ? "danger" : "success"}
        />
        <KpiCard
          label="Jours partiels"
          value={`${r.partial_days.length}${r.partial_days_truncated ? "+" : ""}`}
          sublabel="couverture horaire incomplète"
          tone={r.partial_days.length ? "warning" : "success"}
        />
      </div>

      {complete ? (
        <p className="text-[13px] text-text-2">
          ✓ Couverture complète : chaque jour de la fenêtre contient des hits
          sur les 24 heures et aucune ligne dupliquée n'a été détectée.
          Timelines et comparaisons sont fiables sur cette période.
        </p>
      ) : (
        <p className="max-w-prose text-[12px] text-text-3">
          Un jour absent, incomplet ou dupliqué fausse silencieusement les
          timelines, KPI et comparaisons : vérifiez la rotation/livraison des
          logs sur ces dates avant d'interpréter une « chute de crawl ».
        </p>
      )}

      {r.arrival_lag && <ArrivalLagSection lag={r.arrival_lag} />}

      {r.format_drift && <FormatDriftSection drift={r.format_drift} />}

      {r.missing_days.length > 0 && (
        <section aria-label="Jours sans aucun hit">
          <h2 className="m-0 mb-2 text-[13px] font-bold text-text">
            Jours sans aucun hit
            {r.missing_days_truncated && (
              <span className="ml-2 font-normal text-text-4">
                (liste plafonnée à 100)
              </span>
            )}
          </h2>
          <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
            {r.missing_days.map((d) => (
              <li
                key={d}
                className="rounded border border-red-2/40 bg-red/10 px-2 py-0.5 font-mono text-[11px] text-red"
              >
                {d}
              </li>
            ))}
          </ul>
        </section>
      )}

      {r.duplicate_hits > 0 && (
        <section aria-label="Hits dupliqués">
          <h2 className="m-0 mb-2 text-[13px] font-bold text-text">
            Hits dupliqués
            <span className="ml-2 font-normal text-text-4">
              {r.duplicate_hits.toLocaleString("fr-FR")} hits (
              {r.duplicate_pct.toLocaleString("fr-FR")} % du total)
            </span>
          </h2>
          <p className="m-0 mb-2 max-w-prose text-[12px] text-text-3">
            La même ligne (timestamp, IP, URL, user-agent, status) apparaît
            plusieurs fois : fichier uploadé deux fois ou rotation qui se
            chevauche. Les volumes et fréquences de crawl sont surestimés
            sur ces jours.
          </p>
          <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
            {r.duplicate_days.map((d) => (
              <li
                key={d.date}
                className="rounded border border-amber/40 bg-amber/10 px-2 py-0.5 font-mono text-[11px] text-amber"
              >
                {d.date} · +{d.duplicate_hits.toLocaleString("fr-FR")}
              </li>
            ))}
          </ul>
        </section>
      )}

      {r.hosts.length > 0 && (
        <section aria-label="Couverture par host">
          <h2 className="m-0 mb-2 text-[13px] font-bold text-text">
            Couverture par host
            {r.hosts_truncated && (
              <span className="ml-2 font-normal text-text-4">
                (top 20 par volume)
              </span>
            )}
          </h2>
          <p className="m-0 mb-2 max-w-prose text-[12px] text-text-3">
            Chaque vhost est évalué sur sa propre fenêtre : un host dont la
            livraison s'est arrêtée en cours de route apparaît en jours
            incomplets.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-[12px]">
              <thead>
                <tr className="border-b border-line text-left text-[10px] uppercase tracking-[0.12em] text-text-4">
                  <th className="py-1.5 pr-4 font-semibold">Host</th>
                  <th className="py-1.5 pr-4 font-semibold">Hits</th>
                  <th className="py-1.5 pr-4 font-semibold">Jours</th>
                  <th className="py-1.5 font-semibold">Fenêtre</th>
                </tr>
              </thead>
              <tbody>
                {r.hosts.map((h) => {
                  const gap = h.days_present < h.days_expected;
                  return (
                    <tr key={h.host} className="border-b border-line/50">
                      <td className="py-1.5 pr-4 font-mono text-text">
                        {h.host}
                      </td>
                      <td className="py-1.5 pr-4 font-mono text-text-3">
                        {h.hits.toLocaleString("fr-FR")}
                      </td>
                      <td
                        className={cn(
                          "py-1.5 pr-4 font-mono",
                          gap ? "font-bold text-amber" : "text-text-3",
                        )}
                      >
                        {h.days_present}/{h.days_expected}
                      </td>
                      <td className="py-1.5 font-mono text-text-3">
                        {h.first_day} → {h.last_day}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {r.partial_days.length > 0 && (
        <section aria-label="Jours à couverture horaire partielle">
          <h2 className="m-0 mb-2 text-[13px] font-bold text-text">
            Jours à couverture horaire partielle
            {r.partial_days_truncated && (
              <span className="ml-2 font-normal text-text-4">
                (liste plafonnée à 100)
              </span>
            )}
          </h2>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {r.partial_days.map((day) => (
              <li
                key={day.date}
                className="flex flex-wrap items-center gap-3 rounded-md border border-line bg-bg-2 px-3 py-2"
              >
                <span className="w-24 font-mono text-[12px] text-text">
                  {day.date}
                </span>
                <span className="w-16 font-mono text-[11px] text-text-3">
                  {day.hours_present}/24 h
                </span>
                <HourStrip day={day} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
