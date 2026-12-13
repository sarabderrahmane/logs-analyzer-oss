import dynamic from "next/dynamic";

import { Card, Tag, type TagTone } from "@/components/dashboard/components";
import { getTopUrls } from "@/lib/api";
import { getCachedDashboardSummary } from "@/lib/server/dashboardSummary";
import { hasSegmentParams, type SegmentBackendParams } from "@/lib/segments";

const ExportButton = dynamic(() =>
  import("@/components/ui/ExportButton").then((mod) => mod.ExportButton),
);

interface Props {
  sessionId: string;
  segmentParams?: SegmentBackendParams;
}

function heatTone(days: number): TagTone {
  if (days >= 24) return "emerald";
  if (days >= 15) return "blue";
  if (days >= 8) return "amber";
  return "red";
}

export async function TopUrlsSection({ sessionId, segmentParams = {} }: Props) {
  const segmented = hasSegmentParams(segmentParams);
  const topUrls = segmented
    ? await getTopUrls(sessionId, 25, { params: segmentParams })
        .then((page) => page.items)
        .catch(() => [])
    : await getCachedDashboardSummary(sessionId)
        .then((summary) => summary.top_urls)
        .catch(() => []);

  return (
    <Card
      title="Top URLs crawlees"
      sub={
        segmented
          ? "Les pages les plus sollicitees dans le segment"
          : "Les pages les plus sollicitees par Googlebot"
      }
      action={
        <div className="flex items-center gap-2">
          <span className="ui-mono text-[11px] text-text-4">
            {topUrls.length}/25
          </span>
          <ExportButton
            sessionId={sessionId}
            params={segmentParams}
            filenameBase="top-urls"
            endpoint="/top-urls"
          />
        </div>
      }
    >
      {topUrls.length === 0 ? (
        <p className="text-[13px] text-text-3">Aucune URL dans le top.</p>
      ) : (
        <table
          className="w-full border-collapse text-left"
          aria-label="Top 25 URLs crawlees"
        >
          <caption className="sr-only">
            Top 25 des URLs les plus crawlees, triees par nombre de hits
            decroissant.
          </caption>
          <thead>
            <tr className="border-b border-line text-text-5">
              <th
                scope="col"
                className="w-[30px] py-2 text-[9.5px] font-bold uppercase tracking-[0.14em]"
              >
                #
              </th>
              <th
                scope="col"
                className="py-2 text-[9.5px] font-bold uppercase tracking-[0.14em]"
              >
                URL
              </th>
              <th
                scope="col"
                className="w-[90px] py-2 text-right text-[9.5px] font-bold uppercase tracking-[0.14em]"
              >
                Hits
              </th>
              <th
                scope="col"
                className="w-[70px] py-2 text-right text-[9.5px] font-bold uppercase tracking-[0.14em]"
              >
                Couverture
              </th>
            </tr>
          </thead>
          <tbody>
            {topUrls.map((row, i) => {
              const url = row.url_path;
              const hits = row.hits;
              const days = row.days_crawled;
              return (
                <tr
                  key={`${url}-${i}`}
                  className={
                    i < topUrls.length - 1 ? "border-b border-line" : undefined
                  }
                >
                  <td className="ui-mono py-2.5 text-[11px] font-bold text-text-5">
                    {String(i + 1).padStart(2, "0")}
                  </td>
                  <td className="ui-mono max-w-0 overflow-hidden text-ellipsis whitespace-nowrap py-2.5 text-[12px] text-text-2">
                    <span title={url}>{url}</span>
                  </td>
                  <td className="ui-mono py-2.5 text-right text-[13px] font-bold text-text">
                    {hits.toLocaleString("fr-FR")}
                  </td>
                  <td className="py-2.5 text-right">
                    <Tag tone={heatTone(days)} aria-label={`Crawlee ${days} jours sur 30`}>
                      {days}j/30
                    </Tag>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </Card>
  );
}
