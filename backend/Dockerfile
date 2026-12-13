# T-B-59 — Image Docker production multi-stage.
#
# Stage 1 (builder) : install des deps depuis pyproject.toml (source de
# vérité unique — éviter le drift Dockerfile / pyproject qu'on a eu
# entre T-B-50 et T-B-58) + le projet en wheel local. Prune .pyc /
# __pycache__ / tests pour réduire la taille runtime.
# Stage 2 (runtime) : python:3.12-slim, user non-root, gunicorn+uvicorn
# workers, HEALTHCHECK CMD curl /health/ready.
#
# Taille image : ~410 MB en l'état. La cible initiale du roadmap était
# <200 MB ; elle a été fixée avant l'ajout de google-api-python-client
# (T-B-51), boto3 (T-B-57), paramiko (T-B-58), pyjwt + argon2-cffi
# (T-B-50). Ces SDK pèsent ~250 MB à eux seuls. Réduire en-dessous
# implique soit (a) bascule alpine + compilation duckdb/cryptography
# from source (build ~30 min, manylinux wheels perdus), soit (b) split
# en deux images (web sans boto3/paramiko ; worker avec tout) — à
# revisiter si l'image devient un blocker (registry pull en CD, etc.).
#
# Usage prod :
#   docker build -t logs-analyzer-backend:prod .
#   docker run -p 8000:8000 logs-analyzer-backend:prod
#
# Usage dev :
#   docker build -f Dockerfile.dev -t logs-analyzer-backend:dev .

# =============================================================================
# Stage 1 — builder
# =============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Build deps (compilation gcc pour selectolax/lexbor, sqlite headers,
# pynacl/cryptography → libffi-dev + libssl-dev).
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        libffi-dev \
        libssl-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
COPY src ./src

# Install des deps via pyproject.toml + le projet en wheel local.
# Source de vérité : pyproject.toml. Toute nouvelle dep apparaît dans
# le runtime sans avoir à patcher ce Dockerfile (l'oubli avait laissé
# l'image prod sans boto3 / paramiko / cryptography / google-auth après
# T-B-50 / T-B-57 / T-B-58).
#
# ``gunicorn`` n'est PAS une dep du projet (seulement utile en prod ;
# en dev on lance uvicorn --reload), on l'ajoute explicitement ici.
# --ignore-installed : pip vérifie sinon la satisfaction des deps contre
# le site-packages du BUILDER (où setuptools fournit déjà ``packaging``)
# et ne les copie jamais dans /install — seul chemin visible du runtime.
# Le worker celery crashait au boot (ModuleNotFoundError: packaging).
RUN pip install --upgrade pip wheel && \
    pip install --prefix=/install --no-warn-script-location --ignore-installed \
        "gunicorn>=23.0.0" \
        . && \
    pip wheel --no-deps --wheel-dir /wheels . && \
    find /install -type d -name __pycache__ -exec rm -rf {} + && \
    find /install -type d -name tests -exec rm -rf {} + && \
    find /install -name "*.pyc" -delete


# =============================================================================
# Stage 2 — runtime
# =============================================================================
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH=/install/bin:$PATH \
    PYTHONPATH=/install/lib/python3.12/site-packages

# curl pour le HEALTHCHECK. Pour les uploads .rar : `unrar` (RARLAB,
# non-free, support RAR5 complet) en backend principal et `bsdtar`
# (libarchive) en fallback. Pas de `unar` — il drag in graphviz +
# heif + gnustep (≈ 200 MB) sans bénéfice tant qu'unrar fonctionne.
RUN echo "deb http://deb.debian.org/debian bookworm non-free non-free-firmware" \
        > /etc/apt/sources.list.d/non-free.list \
    && apt-get update && apt-get install -y --no-install-recommends \
        curl \
        ca-certificates \
        unrar \
        libarchive-tools \
    && rm -rf /var/lib/apt/lists/*

# User non-root : runtime sécurité.
RUN groupadd -r app && useradd -r -g app -u 10001 -d /app -s /sbin/nologin app

WORKDIR /app

COPY --from=builder /install /install
COPY --from=builder /build/src /app/src

RUN mkdir -p /app/data && chown -R app:app /app

USER app

EXPOSE 8000

# start-period 90s : au premier boot, chaque worker gunicorn recharge les
# ranges IP bots via HTTP (Google/OpenAI/Perplexity/CommonCrawl) — sur une
# machine ou un réseau lents, 20s rendaient le conteneur unhealthy avant
# la fin du warmup et `depends_on: service_healthy` cassait le compose up.
HEALTHCHECK --interval=10s --timeout=5s --start-period=90s --retries=6 \
    CMD curl -fsS http://127.0.0.1:8000/health/ready || exit 1

# gunicorn + uvicorn workers en prod : 4 workers par défaut, surchargeable.
# NB : ``create_app()`` avec parenthèses — syntaxe factory de gunicorn.
# Sans elles, UvicornWorker traite la factory elle-même comme l'app ASGI
# et chaque requête échoue (audit P0.1).
CMD ["gunicorn", \
     "-k", "uvicorn.workers.UvicornWorker", \
     "--workers", "4", \
     "--bind", "0.0.0.0:8000", \
     "--timeout", "60", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "logs_analyzer.main:create_app()"]
