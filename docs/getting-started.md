# Getting started — 10 minutes

This guide walks you through running logs-analyzer locally with Docker,
ingesting your first log file, and exploring the analytics.

## 1. Run the stack

```bash
git clone https://github.com/sarabderrahmane/logs-analyzer-oss.git
cd logs-analyzer-oss
docker compose up -d
```

After ~30 s :

- Backend  : http://localhost:8990 (Swagger : http://localhost:8990/docs)
- Frontend : http://localhost:3990

```bash
curl http://localhost:8990/health
# {"status":"ok","version":"0.x.0"}
```

## 2. Create a project (optional but recommended)

The default project is good enough for trying out, but for any real use
you will want a named project.

```bash
curl -X POST http://localhost:8990/api/v1/projects \
  -H 'Content-Type: application/json' \
  -d '{"name":"acme.com"}'
# → {"id":"...", "slug":"acme-com", ...}
```

## 3. Create a session

A "session" is one upload + its analytics.

```bash
curl -X POST http://localhost:8990/api/v1/projects/acme-com/sessions \
  -H 'Content-Type: application/json' \
  -d '{"label":"April 2026 logs","site_url":"https://acme.com"}'
# → {"id":"<sid>","status":"created", ...}
```

## 4. Upload your log file

Supported formats out of the box :

- Apache combined / Nginx default
- JSON Lines (Caddy, Kubernetes ingress, custom apps)
- Cloudflare Logpush NDJSON
- gzip files (`.gz`)

```bash
SID=<paste session id>
curl -X POST http://localhost:8990/api/v1/sessions/$SID/upload \
  -F file=@access.log.gz
# → {"job_id":"...","poll_url":"/api/jobs/<jid>"}
```

The upload returns immediately ; ingestion runs in a Celery worker.

## 5. Wait for ingestion (poll or stream)

```bash
JID=<paste job id>
# Poll
curl http://localhost:8990/api/v1/jobs/$JID
# → {"state":"running","percent":42}

# Or stream via SSE
curl -N http://localhost:8990/api/v1/jobs/$JID/stream
```

Once `state` is `done`, the session moves to `processed`.

## 6. Explore the analytics

```bash
# Global summary
curl http://localhost:8990/api/v1/sessions/$SID/stats

# Bot family breakdown
curl http://localhost:8990/api/v1/sessions/$SID/bots
# [{"family":"googlebot","hits":5580,"verified":5580,"spoofed":0}, ...]

# Top URLs by Googlebot
curl 'http://localhost:8990/api/v1/sessions/$SID/top-urls?bot_family=googlebot&per_page=20'

# Crawl-budget waste
curl http://localhost:8990/api/v1/sessions/$SID/waste

# Orphan pages (crawled by bot, not linked from any nav)
curl http://localhost:8990/api/v1/sessions/$SID/orphans

# Stale pages (silent ≥30 days, customizable)
curl 'http://localhost:8990/api/v1/sessions/$SID/stale?min_days=60'

# 130-day desindexation risk (Google's rule of thumb)
curl 'http://localhost:8990/api/v1/sessions/$SID/desindexation-risk?days=130'
```

Or use the frontend at http://localhost:3990 — every API has a UI screen.

## 7. (Optional) Provision an API key for production

```bash
# Create an API key scoped to the project
curl -X POST http://localhost:8990/api/v1/projects/acme-com/api-keys \
  -H 'Content-Type: application/json' \
  -d '{"scopes":"session:read,session:write"}'
# → {"id":"...","raw_key":"<copy this once>", ...}
```

To enforce auth, set `AUTH_REQUIRED=true` in your environment and restart.
Then every API call needs either:

- `X-API-Key: <raw_key>` — static or project-scoped, as above, or
- `Authorization: Bearer <jwt>` — obtained via `POST /api/v1/auth/login`
  when an admin user is configured (see step 7b).

### 7b. (Optional) Configure the single-admin JWT login

```bash
# 1. Generate an Argon2 hash for your admin password
python -m logs_analyzer.services.auth_service hash "your-strong-password"
# → $argon2id$v=19$m=65536,t=3,p=4$...

# 2. Set the three required env vars (in .env or your deploy manifest)
export JWT_SECRET=$(openssl rand -hex 32)
export ADMIN_EMAIL=you@example.com
export ADMIN_PASSWORD_ARGON2='$argon2id$...'

# 3. Restart, then log in
curl -X POST http://localhost:8990/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"your-strong-password"}'
# → {"access_token":"eyJ...","refresh_token":"eyJ...","token_type":"bearer","role":"admin"}
```

Multi-user + RBAC (`viewer/editor/admin`) is shipped: `POST /auth/users`
(admin-only) provisions accounts, the `role` claim in the access JWT
drives `require_role` on every write route (viewer is read-only, editor
mutates data, admin owns project/user/destruction ops). Project-scoped
API keys remain orthogonal — their `scopes` field still decides what
the key can do.

## 8. Hooks & alerts (T-B-52, T-B-53)

```bash
# Slack webhook fired on ingest.completed
curl -X POST http://localhost:8990/api/v1/projects/acme-com/webhooks \
  -H 'Content-Type: application/json' \
  -d '{
    "kind":"slack",
    "url":"https://hooks.slack.com/services/...",
    "events":["ingest.completed","alert.fired"]
  }'

# Threshold alert : alert if 5xx rate exceeds 2% over the last 24h
curl -X POST http://localhost:8990/api/v1/projects/acme-com/alerts \
  -H 'Content-Type: application/json' \
  -d '{
    "name":"5xx spike",
    "metric":"status_5xx_pct",
    "threshold":2.0,
    "comparison":"gt",
    "window":"24h"
  }'
```

## 9. (Optional) Register a remote log source (T-B-57 / T-B-58)

Instead of `curl -F file=@…` each time, you can wire a S3 bucket or an
SFTP server once and let a Celery task pull new files on a schedule.

**Generate a Fernet key** (one-time, kept in your secrets manager) :

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
# → 44-char base64 string; set it as LOG_SOURCES_ENCRYPTION_KEY env var, then restart
```

Credentials in `log_sources.config_encrypted` are AES-128-CBC + HMAC-SHA256
sealed with this key (Fernet). Without the key set, the API refuses to
create or read sources rather than store secrets in clear.

**Register a S3 bucket** :

```bash
curl -X POST http://localhost:8990/api/v1/projects/acme-com/log-sources \
  -H 'Content-Type: application/json' \
  -d '{
    "kind":"s3",
    "name":"acme prod logs",
    "config":{
      "bucket":"acme-logs",
      "prefix":"nginx/access/",
      "region":"eu-west-3",
      "aws_access_key_id":"AKIA...",
      "aws_secret_access_key":"...",
      "suffix":".log.gz"
    },
    "default_session_id":"<sid>"
  }'
```

**Register an SFTP server** (key auth) :

```bash
curl -X POST http://localhost:8990/api/v1/projects/acme-com/log-sources \
  -H 'Content-Type: application/json' \
  -d '{
    "kind":"sftp",
    "name":"acme edge logs",
    "config":{
      "host":"edge.acme.com",
      "port":22,
      "username":"logs-reader",
      "private_key_pem":"-----BEGIN OPENSSH PRIVATE KEY-----\n...\n-----END OPENSSH PRIVATE KEY-----",
      "remote_path":"/var/log/nginx",
      "suffix":".log.gz",
      "host_key_sha256":"<hex sha256 of expected host key>"
    },
    "default_session_id":"<sid>"
  }'
```

**Trigger a pull immediately** (instead of waiting for the scheduler) :

```bash
curl -X POST http://localhost:8990/api/v1/log-sources/<source_id>/trigger
# → {"source_id":"<id>","task_id":"<celery uuid>"}
```

The first tick downloads everything matching `suffix` ; subsequent ticks
only fetch keys/filenames strictly greater than the stored cursor.
Reads list keys only — they never return secrets.

## What next?

- Read [ARCHITECTURE.md](../ARCHITECTURE.md) for the internal data flow.
- Read [comparison.md](comparison.md) to understand the trade-offs vs
  Botify, OnCrawl, JetOctopus, Screaming Frog Log File Analyser.
- Read the OpenAPI schema at `/openapi.json`.
