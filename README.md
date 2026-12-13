# logs-analyzer

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ed.svg)](https://docs.docker.com/)
[![CI](https://github.com/sarabderrahmane/logs-analyzer-oss/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/sarabderrahmane/logs-analyzer-oss/actions/workflows/ci.yml)

> **Open-source server-log analyzer for SEO** — bot verification, crawl-budget
> waste detection, AI-bot tracking, and 130-day desindexation risk in a single
> Docker stack.

logs-analyzer ingests Apache / Nginx / JSON / Cloudflare Logpush logs, identifies
**35+ search-engine and AI bots** (Googlebot, Bingbot, GPTBot, ClaudeBot,
PerplexityBot…), verifies them via official IP ranges and FCrDNS, and exposes
**80+ analytics endpoints** to explore crawl behavior. It runs as a standalone
service with its own UI, or as a backend for SEO audit tools.

## Why?

Commercial alternatives (Botify, OnCrawl, JetOctopus, Screaming Frog Log
File Analyser) are powerful but closed-source, expensive (€500–5000/mo), and
ill-suited for self-hosted privacy-sensitive deployments. logs-analyzer is a
**free, AGPL-licensed**, self-hostable alternative that covers ~80% of the
day-to-day analytics needs.

See [docs/comparison.md](docs/comparison.md) for a feature-by-feature comparison.

## Quick start (Docker)

```bash
git clone https://github.com/sarabderrahmane/logs-analyzer-oss.git
cd logs-analyzer-oss
docker compose up -d
# Backend  : http://localhost:8990  (Swagger UI : /docs)
# Frontend : http://localhost:3990
```

For production deployment with gunicorn + auth + JSON logging:

```bash
docker compose -f docker-compose.prod.yml up -d
```

## What's inside

- **Bot verification stateful service** : 35+ bots identified, IP-range &
  FCrDNS verified, cached LRU 100k entries.
- **Crawl-budget analytics** : top URLs crawled, frequency distribution,
  orphan pages, stale (130-day rule), template breakdown.
- **AI bot insights** : GPTBot/ClaudeBot/PerplexityBot coverage, GEO score
  (Generative Engine Optimization), AI bot compliance against robots.txt.
- **Multi-format ingestion** : Apache combined, Nginx default, JSON Lines,
  Cloudflare Logpush. gzip-aware.
- **Time-to-discover** : delta between sitemap.lastmod and first Googlebot hit.
- **Period compare & diff** : top URLs delta between 2 windows.
- **Multi-tenancy** (since v0.4) : projects, scoped sessions, API keys.
- **Webhooks** (since v0.4) : Slack/Teams/HTTP on `ingest.completed`,
  `insight.created`, `alert.fired`.
- **Alerting** (since v0.4) : declarative thresholds, evaluation every 5 min.
- **Remote ingestion** (since v0.5) : S3 / SFTP log sources with Fernet-
  encrypted credentials, cursor-based delta pulls, scheduler-driven.
- **Storage lifecycle** (since v0.5) : automatic archive to Parquet `cold/`
  past `retention_hot_days`, transparent hot ∪ cold read view, VACUUM.

## Architecture

```
┌────────────────────────────────────────────────────────────────┐
│                         logs-analyzer                          │
│                                                                │
│  ┌───────────────────┐    ┌───────────────────────────────┐    │
│  │ Frontend Next.js  │    │ Backend FastAPI (Python 3.12) │    │
│  │ port 3990         │◄──►│ port 8990                     │    │
│  │                   │    │                               │    │
│  │ - Dashboard       │    │ - 90+ REST endpoints          │    │
│  │ - Project list    │    │ - API key + JWT Bearer auth   │    │
│  │ - Session list    │    │ - Prometheus metrics          │    │
│  │ - Upload form     │    │ - Per-session DuckDB          │    │
│  │ - Insights / KPIs │    │ - Cross-tenant SQLite meta    │    │
│  └───────────────────┘    │ - Celery + Redis (async)      │    │
│                           └───────────────────────────────┘    │
└────────────────────────────────────────────────────────────────┘
```

For a deeper dive see [ARCHITECTURE.md](ARCHITECTURE.md).

## Comparison vs commercial tools

|                                | logs-analyzer  | Botify | OnCrawl | JetOctopus | SF LFA |
|--------------------------------|----------------|--------|---------|------------|--------|
| Self-hosted / open-source      | yes (AGPL-3.0) | no     | no      | no         | no     |
| Multi-format ingestion         | yes            | yes    | yes     | yes        | yes    |
| Bot verify (IP ranges + FCrDNS)| yes            | yes    | yes     | yes        | partial|
| 35+ bots incl. AI              | yes            | yes    | partial | yes        | partial|
| AI bots GEO score              | yes            | partial| no      | partial    | no     |
| 130-day desindexation rule     | yes            | yes    | yes     | yes        | partial|
| API REST + OpenAPI             | yes            | yes    | yes     | yes        | partial|
| Alerting + webhooks            | yes            | yes    | yes     | yes        | no     |
| Per-project tenancy            | yes            | yes    | yes     | yes        | no     |
| Pricing                        | free           | €€€€   | €€€€    | €€€        | €€     |

Full comparison : [docs/comparison.md](docs/comparison.md).

## Documentation

- [Getting started (10 min)](docs/getting-started.md)
- [Architecture overview](ARCHITECTURE.md)
- [Comparison vs commercial tools](docs/comparison.md)
- [Contributing guide](CONTRIBUTING.md)
- [Backend roadmap](docs/roadmap/backend.md)
- API reference : `http://localhost:8990/docs` (Swagger) once running.

## Bots identified

35+ bots :
- **Search engines** : Googlebot (mobile/desktop/image/video/news), AdsBot,
  Google-InspectionTool, Bingbot, DuckDuckBot, YandexBot, Baiduspider.
- **AI training** : GPTBot, ClaudeBot, Google-Extended, Applebot-Extended,
  CCBot, Bytespider, Amazonbot, MistralAI.
- **AI fetch / search** : ChatGPT-User, OAI-SearchBot, Claude-User, Claude-Web,
  Claude-SearchBot, PerplexityBot, Perplexity-User, Meta-ExternalAgent.
- **SEO competitors** : AhrefsBot, SemrushBot, MJ12bot.

## Verification sources

IP ranges JSON refreshed every 6h:
- Google `gstatic.com/ipranges/{goog,googlebot,common-crawlers,special-crawlers}.json`
- OpenAI `openai.com/{gptbot,searchbot,chatgpt-user}.json`
- Perplexity `perplexity.com/perplexitybot.json`
- Common Crawl `index.commoncrawl.org/ccbot.json`

FCrDNS fallback (lazy) for bots without published ranges (Anthropic,
Bytespider, Amazonbot).

## License

This project is licensed under the **GNU Affero General Public License v3.0**.
See [LICENSE](LICENSE) for the full text.

The AGPL-3.0 means : if you run a modified version as a network service, you
must distribute the source. We chose AGPL specifically to keep this OSS
project self-sustaining and prevent closed-source forks.

For commercial licensing options (proprietary embedding without AGPL
constraints), please open an issue.
