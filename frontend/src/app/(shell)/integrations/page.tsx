import Link from "next/link";

import { IntegrationsClient } from "@/components/integrations/IntegrationsClient";

export const dynamic = "force-dynamic";

interface IntegCard {
  name: string;
  state: string;
  tone: "ok" | "mut";
  desc: string;
  cta: { label: string; href: string };
}

/**
 * Page Intégrations — refonte fidèle au design Claude Design.
 *
 * Les intégrations réelles de l'app se configurent par session (panneaux
 * GSC / GA4 / Matomo / BigQuery / Splunk / CrawlObserver de l'onglet
 * Données & confiance) ou via les webhooks d'alertes — les cartes pointent
 * vers ces emplacements réels.
 */
const INTEGRATIONS: IntegCard[] = [
  {
    name: "Google Search Console",
    state: "PAR SESSION",
    tone: "ok",
    desc: "Impressions, clics et positions croisés avec les hits Googlebot.",
    cta: { label: "Gérer par session", href: "/sessions" },
  },
  {
    name: "CrawlObserver",
    state: "PAR SESSION",
    tone: "ok",
    desc: "Crawl de référence pour les analyses structure × logs.",
    cta: { label: "Gérer par session", href: "/sessions" },
  },
  {
    name: "Webhooks d'alertes",
    state: "DISPONIBLE",
    tone: "ok",
    desc: "Notification Slack / webhook au déclenchement des alertes.",
    cta: { label: "Configurer une alerte", href: "/alerts" },
  },
  {
    name: "GA4",
    state: "PAR SESSION",
    tone: "mut",
    desc: "Sessions organiques par URL, croisées avec le crawl.",
    cta: { label: "Configurer par session", href: "/sessions" },
  },
  {
    name: "BigQuery",
    state: "PAR SESSION",
    tone: "mut",
    desc: "Synchronisation des hits enrichis vers votre entrepôt.",
    cta: { label: "Configurer par session", href: "/sessions" },
  },
  {
    name: "Matomo / Splunk",
    state: "PAR SESSION",
    tone: "mut",
    desc: "Sources de logs alternatives et analytics self-hosted.",
    cta: { label: "Configurer par session", href: "/sessions" },
  },
];

export default function IntegrationsPage() {
  return (
    <div className="mx-auto w-full max-w-[1100px] px-[30px] py-[26px]">
      <h1 className="m-0 mb-1 text-[20px] font-bold tracking-[-0.02em] text-text">
        Intégrations
      </h1>
      <div className="mb-[18px] text-[12.5px] text-text-3">
        Sources croisées avec les logs et destinations d&apos;export.
      </div>
      <div className="grid gap-3.5 md:grid-cols-2 lg:grid-cols-3">
        {INTEGRATIONS.map((i) => (
          <div
            key={i.name}
            className="rounded-[10px] border border-line bg-bg-2 p-4"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="text-[13.5px] font-bold text-text">{i.name}</div>
              <span
                className={
                  i.tone === "ok"
                    ? "whitespace-nowrap rounded-[5px] bg-[#E9F7F0] px-2 py-0.5 text-[10px] font-bold text-emerald"
                    : "whitespace-nowrap rounded-[5px] bg-[#EEF2F6] px-2 py-0.5 text-[10px] font-bold text-text-3"
                }
              >
                {i.state}
              </span>
            </div>
            <div className="mt-1.5 min-h-[32px] text-[12px] text-text-3">
              {i.desc}
            </div>
            <Link
              href={i.cta.href}
              className="text-[12px] font-semibold no-underline hover:underline"
            >
              {i.cta.label}
            </Link>
          </div>
        ))}
      </div>

      <div className="mt-6">
        <h2 className="m-0 mb-2 text-[14px] font-bold text-text">
          Notifications d&apos;alertes
        </h2>
        <div className="rounded-[10px] border border-line bg-bg-2 p-4">
          <IntegrationsClient />
        </div>
      </div>
    </div>
  );
}
