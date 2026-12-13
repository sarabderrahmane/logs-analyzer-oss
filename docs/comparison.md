# logs-analyzer vs commercial alternatives

This document compares logs-analyzer feature-by-feature against the four
mainstream commercial products :

- **Botify** (botify.com) — enterprise SEO platform with strong logs module.
- **OnCrawl** (oncrawl.com) — French SaaS combining crawler + logs.
- **JetOctopus** (jetoctopus.com) — UA-based log analytics + crawler.
- **Screaming Frog Log File Analyser** (screamingfrog.co.uk) — desktop tool,
  no SaaS.

The goal is not to claim feature parity with these mature products. They have
been built over a decade with paid teams ; logs-analyzer covers ~70-80% of
day-to-day SEO log analytics, fully self-hostable and free.

## Feature matrix

| Feature                                       | logs-analyzer | Botify | OnCrawl | JetOctopus | SF LFA |
|-----------------------------------------------|---------------|--------|---------|------------|--------|
| **Cost**                                      |               |        |         |            |        |
| Pricing model                                 | free, OSS     | enterprise quote | from €499/mo | from €99/mo | £199/year/user |
| Self-hostable                                 | yes (Docker)  | no     | no      | no         | desktop|
| Open-source                                   | AGPL-3.0      | no     | no      | no         | no     |
| **Ingestion**                                 |               |        |         |            |        |
| Apache / Nginx logs                           | yes           | yes    | yes     | yes        | yes    |
| JSON Lines                                    | yes           | partial| yes     | yes        | partial|
| Cloudflare Logpush NDJSON                     | yes           | yes    | yes     | yes        | partial|
| gzip on upload                                | yes           | yes    | yes     | yes        | partial|
| S3 ingestion (boto3, encrypted creds)         | yes (T-B-57)  | yes    | yes     | yes        | no     |
| SFTP ingestion (paramiko, key/password)       | yes (T-B-58)  | yes    | yes     | yes        | no     |
| GCS ingestion (google-cloud-storage)          | yes           | yes    | yes     | yes        | no     |
| HTTP / Cloudflare Logpush pull (manifest)     | yes           | yes    | yes     | yes        | no     |
| Azure Blob ingestion (azure-storage-blob)     | yes           | yes    | yes     | yes        | no     |
| Streaming Cloudflare Logpush                  | partial       | yes    | yes     | yes        | no     |
| **Bot detection**                             |               |        |         |            |        |
| Googlebot variants identification             | yes (5+)      | yes    | yes     | yes        | yes    |
| AI bots identification (GPTBot, ClaudeBot…)   | yes (15+)     | yes    | partial | yes        | partial|
| IP-range verification                         | yes           | yes    | yes     | yes        | partial|
| FCrDNS verification                           | yes           | yes    | yes     | yes        | no     |
| Spoofing detection                            | yes           | yes    | yes     | yes        | partial|
| 35+ bots identified                           | yes           | yes    | partial | yes        | partial|
| **Analytics**                                 |               |        |         |            |        |
| Top URLs crawled                              | yes           | yes    | yes     | yes        | yes    |
| Crawl frequency distribution                  | yes           | yes    | yes     | yes        | yes    |
| Orphan pages                                  | yes           | yes    | yes     | yes        | yes    |
| Stale pages (130-day rule)                    | yes           | yes    | yes     | yes        | partial|
| Crawl-budget waste breakdown                  | yes           | yes    | yes     | yes        | yes    |
| Status code distribution + timeline           | yes           | yes    | yes     | yes        | yes    |
| TTFB by bot family                            | yes           | yes    | yes     | yes        | partial|
| Mobile-first ratio                            | yes           | yes    | yes     | yes        | partial|
| Hits by template                              | yes           | yes    | yes     | yes        | no     |
| Heatmap day-of-week × hour                    | yes           | partial| no      | yes        | no     |
| URL parameter pattern fingerprints            | yes           | partial| partial | partial    | no     |
| Cache-hit isolation (304s)                    | yes           | yes    | yes     | yes        | partial|
| Active vs inactive pages (SEO referers)       | yes           | yes    | yes     | yes        | no     |
| Depth × frequency (3-clicks rule)             | yes           | yes    | yes     | yes        | no     |
| Sitemap × logs cross-coverage                 | yes           | yes    | yes     | yes        | no     |
| Time-to-discover                              | yes           | yes    | yes     | partial    | no     |
| Sitemap-lag (lastmod recent + 0 crawl)        | yes           | yes    | yes     | partial    | no     |
| Period compare + delta                        | yes           | yes    | yes     | yes        | partial|
| Period diff (top URLs Δ)                      | yes           | yes    | yes     | yes        | partial|
| **AI / GEO**                                  |               |        |         |            |        |
| AI bot coverage by family                     | yes           | partial| no      | partial    | no     |
| AI bot compliance (robots.txt overlap)        | yes           | no     | no      | partial    | no     |
| Spoof-radar (UA-IP mismatches by AI bot)      | yes           | no     | no      | no         | no     |
| GEO score (Generative Engine Optimization)    | yes           | partial| no      | partial    | no     |
| **Insights & alerting**                       |               |        |         |            |        |
| Cross-session insights                        | yes           | yes    | yes     | yes        | no     |
| Annotations (releases, migrations)            | yes           | yes    | yes     | yes        | no     |
| Threshold alerts                              | yes (T-B-53)  | yes    | yes     | yes        | no     |
| Webhooks (Slack/Teams/HTTP)                   | yes (T-B-52)  | yes    | yes     | yes        | no     |
| **Multi-tenancy**                             |               |        |         |            |        |
| Projects                                      | yes           | yes    | yes     | yes        | no     |
| API keys per project                          | yes           | yes    | yes     | yes        | no     |
| JWT login (multi-user)                        | yes (T-B-50)  | yes    | yes     | yes        | no     |
| User management API (admin-only CRUD)         | yes (T-B-50)  | yes    | yes     | yes        | no     |
| RBAC enforced per route                       | yes (T-B-50) | yes | yes | yes | no |
| **Integrations**                              |               |        |         |            |        |
| Google Search Console                         | yes (T-B-51)  | yes    | yes     | yes        | partial|
| Sitemap.xml ingestion                         | yes           | yes    | yes     | yes        | yes    |
| Programmatic API                              | full REST     | full   | full    | full       | partial|
| OpenAPI / Swagger                             | yes           | partial| partial | partial    | no     |
| Prometheus metrics                            | yes           | no     | no      | no         | no     |
| **Storage / lifecycle**                       |               |        |         |            |        |
| Hot / cold tiering (Parquet)                  | yes (T-B-56)  | yes    | yes     | yes        | no     |
| Multi-domain per session                      | yes (T-B-54)  | yes    | yes     | yes        | yes    |
| **UI**                                        |               |        |         |            |        |
| Dashboard                                     | yes           | yes    | yes     | yes        | desktop|
| URL-level drill-down                          | yes           | yes    | yes     | yes        | yes    |
| Saved views / segments                        | yes           | yes    | yes     | yes        | partial|
| SQL editor (read-only)                        | yes           | partial| partial | partial    | no     |

## Where commercial products still have an edge

- **Crawler integration** (Botify, OnCrawl, JetOctopus combine crawler + logs
  for consolidated insights). logs-analyzer is logs-only ; pair it with
  audit-seo / Screaming Frog / your crawler of choice.
- **Multi-region / multi-team rollouts**, SSO, SOC2-attested storage.
- **Pre-built dashboards** for specific verticals (e-commerce category trees,
  news SLAs, marketplaces).
- **Onboarding & support** — paid products come with humans.
- **PageRank / inlinks calculations** require a crawler too.

## Where logs-analyzer is genuinely better

- **Self-hostable** : data never leaves your infrastructure. Critical for
  banking, healthcare, government, JV / NDA contexts.
- **Open-source** : you can audit, fork, adapt. AGPL-3.0 prevents closed-source
  forks but allows internal use freely.
- **Programmatic-first** : 90+ REST endpoints, full OpenAPI, Prometheus
  metrics, structlog JSON output. Fits modern SRE / data-eng workflows.
- **Free** : zero licensing cost, run on a €5/mo VPS for small sites.

## When to choose what

- **Pick Botify / OnCrawl / JetOctopus** if : enterprise budget, need
  crawler+logs unified, need SSO + audited compliance, want managed support.
- **Pick Screaming Frog LFA** if : single SEO consultant, occasional ad-hoc
  log analyses on a laptop, no team / scale needs.
- **Pick logs-analyzer** if : self-hosted requirement, OSS / data-residency
  constraints, programmatic-first integration, cost-sensitive.

## Honest non-features (yet)

We don't have :

- A native crawler (use audit-seo or a separate tool).
- PageRank / inlinks computations.
- Multi-region replication or sharding.
- A managed SaaS offer.
- A proprietary embedding option without AGPL constraints (open an issue
  for commercial licensing).
