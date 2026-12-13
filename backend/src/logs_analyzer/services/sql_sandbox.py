"""T-B-37 — Sandbox SQL read-only sur la DuckDB d'une session.

Garde-fous (couches successives) :

1. **AST-level** (sqlglot) :
   - parse en dialect duckdb,
   - exactement 1 statement,
   - root expression doit être ``SELECT`` ou ``CTE`` (``WITH ... SELECT``),
   - rejet si on trouve une fonction blacklistée
     (``read_csv``, ``read_parquet``, ``read_json``, ``copy``, etc.) — sauf
     ``read_*`` avec un path absolu (le test "/etc/passwd" dans l'enoncé).
2. **Texte-level** : interdiction des mots-clés ``COPY|ATTACH|INSTALL|LOAD``
   en case-insensitive (sqlglot peut tolerer dans certains dialectes).
3. **LIMIT injection** : si l'AST n'a pas déjà un ``LIMIT``, on en
   ajoute un égal à ``max_rows``.
4. **Connexion read-only** : DuckDB ouvert avec ``read_only=True`` —
   toute écriture levera ``CatalogException`` côté DuckDB de toute façon.
5. **Timeout** : on exécute la query dans un thread daemon ;
   l'appelant abandonne après ``timeout_s`` secondes.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any

import duckdb
import sqlglot
import sqlglot.expressions as exp

from logs_analyzer.config import get_settings, session_db_path
from logs_analyzer.storage import db_exists

# Format autorisé pour ``Settings.sql_console_memory_limit`` : un entier
# suivi d'une unité reconnue par DuckDB. Empêche une config exotique de
# casser le ``SET memory_limit = '...'`` ou d'embarquer du SQL hostile.
_MEMORY_LIMIT_RE = re.compile(r"^\d+\s*(B|KB|MB|GB|TB|KIB|MIB|GIB|TIB)$", re.IGNORECASE)

_BLACKLIST_FUNCS = {
    "read_csv",
    "read_csv_auto",
    "read_parquet",
    "read_json",
    "read_json_auto",
    "read_json_objects",
    "read_ndjson",
    "read_ndjson_auto",
    "read_ndjson_objects",
    "read_text",
    "read_blob",
    "read_xlsx",
    "sniff_csv",
    "glob",
    "copy",
    "install",
    "load",
    "getenv",
}
# Comparaison sans underscores : les clés des nœuds typés sqlglot
# (exp.ReadCSV → "readcsv") ne portent pas les underscores du SQL.
_BLACKLIST_FUNCS_NORMALIZED = {f.replace("_", "") for f in _BLACKLIST_FUNCS}

_FORBIDDEN_KEYWORDS_RE = re.compile(
    r"\b(COPY|ATTACH|INSTALL|LOAD|PRAGMA|EXPORT|IMPORT)\b",
    re.IGNORECASE,
)


class SqlSandboxError(ValueError):
    """Levée quand la requête est rejetée par les garde-fous (statique)."""


class SqlSandboxTimeout(TimeoutError):
    """Levée si la query dépasse le timeout côté caller."""


@dataclass
class SqlResult:
    """Résultat d'une exécution sandboxée."""

    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    duration_ms: float


def _validate_ast(query: str) -> exp.Expression:
    """Parse + check sqlglot AST. Retourne l'AST si OK, sinon raise."""
    try:
        statements = sqlglot.parse(query, dialect="duckdb")
    except sqlglot.errors.ParseError as exc:
        raise SqlSandboxError(f"parse error: {exc}") from exc
    if not statements or len(statements) != 1 or statements[0] is None:
        raise SqlSandboxError("expected exactly 1 statement")
    ast = statements[0]
    # Top-level doit être un Select ou Subquery (WITH...)
    if not isinstance(ast, exp.Select | exp.Subquery | exp.Union):
        # Permettre WITH cte AS (...) SELECT — sqlglot le marque souvent comme Select avec `with_`.
        raise SqlSandboxError("only SELECT statements are allowed")
    # Chercher les fonctions blacklistées dans toute l'AST. La comparaison
    # se fait sur le nom NORMALISÉ (sans underscores) : sqlglot parse
    # ``read_csv(...)`` en nœud typé ``exp.ReadCSV`` dont la clé est
    # ``readcsv`` — l'ancienne comparaison exacte sur "read_csv" ne
    # matchait jamais et laissait lire n'importe quel fichier du serveur
    # (trouvé par la CI Linux : SELECT * FROM read_csv('/etc/passwd')
    # renvoyait 200 + contenu).
    for func in ast.find_all(exp.Func):
        candidates = {
            (func.key or "").lower(),
            func.name.lower() if isinstance(func.name, str) else "",
            (func.sql_name() or "").lower(),
        }
        if any(c.replace("_", "") in _BLACKLIST_FUNCS_NORMALIZED for c in candidates if c):
            raise SqlSandboxError(f"function not allowed: {func.sql_name() or func.key}")
    for anon in ast.find_all(exp.Anonymous):
        name = (anon.this or "").lower() if isinstance(anon.this, str) else ""
        if name.replace("_", "") in _BLACKLIST_FUNCS_NORMALIZED:
            raise SqlSandboxError(f"function not allowed: {name}")
    # DuckDB accepte un chemin de fichier comme table : FROM '/etc/passwd'
    # ou FROM 'data.parquet' lit le fichier sans aucune fonction. sqlglot
    # parse ça en Table dont le nom est un Literal ou un Identifier quoté
    # contenant un séparateur de chemin ou une extension de fichier. On
    # rejette ces sources ; les vraies tables (``log_hits``) n'ont ni
    # slash ni extension.
    for table in ast.find_all(exp.Table):
        name = table.name if isinstance(table.name, str) else ""
        if isinstance(table.this, exp.Literal) or _looks_like_file_path(name):
            raise SqlSandboxError("file paths as table sources are not allowed")
    return ast


def _looks_like_file_path(name: str) -> bool:
    if "/" in name or "\\" in name:
        return True
    # extension type ``.parquet`` / ``.csv`` / ``.json`` en fin de nom.
    return bool(re.search(r"\.[A-Za-z0-9]{1,8}$", name))


def _validate_text(query: str) -> None:
    """Check qu'aucun mot-clé interdit n'apparaît même hors AST."""
    if _FORBIDDEN_KEYWORDS_RE.search(query):
        match = _FORBIDDEN_KEYWORDS_RE.search(query)
        assert match is not None
        raise SqlSandboxError(f"keyword not allowed: {match.group(0).upper()}")


def _inject_limit(ast: exp.Expression, max_rows: int) -> str:
    """Injecte un LIMIT s'il manque, et le borne à `max_rows` sinon."""
    if isinstance(ast, exp.Select):
        existing = ast.args.get("limit")
        if existing is None:
            ast = ast.limit(max_rows)
        else:
            # Si le LIMIT existant est un Literal int > max_rows, on le rabaisse.
            limit_expr = existing.expression
            if isinstance(limit_expr, exp.Literal) and limit_expr.is_int:
                try:
                    if int(limit_expr.this) > max_rows:
                        ast = ast.limit(max_rows)
                except ValueError:
                    pass
    return ast.sql(dialect="duckdb")


def validate_and_normalize(query: str, *, max_rows: int) -> str:
    """Validation complete + normalisation (LIMIT injecté). Pure / testable."""
    _validate_text(query)
    ast = _validate_ast(query)
    return _inject_limit(ast, max_rows)


def execute_sandboxed(
    session_id: str,
    query: str,
    *,
    max_rows: int = 10_000,
    timeout_s: float = 30.0,
) -> SqlResult:
    """Exécute `query` en read-only sur la DuckDB de la session."""
    if not db_exists(session_id):
        raise SqlSandboxError("session has no data")
    normalized = validate_and_normalize(query, max_rows=max_rows)

    result_holder: dict[str, Any] = {}
    error_holder: dict[str, Exception] = {}
    conn_holder: dict[str, duckdb.DuckDBPyConnection] = {}

    settings = get_settings()
    memory_limit = settings.sql_console_memory_limit
    if memory_limit and not _MEMORY_LIMIT_RE.match(memory_limit):
        # Config invalide : on log et on ignore plutôt que de propager dans
        # un PRAGMA SQL et casser la session.
        raise SqlSandboxError(
            f"sql_console_memory_limit invalide ({memory_limit!r}) — "
            "format attendu: '512MB', '1GB', etc."
        )
    threads = settings.sql_console_threads

    def _runner() -> None:
        import time

        path = session_db_path(session_id)
        try:
            conn = duckdb.connect(str(path), read_only=True)
            conn_holder["conn"] = conn
            try:
                # Cap mémoire et CPU au niveau DuckDB. Un PRAGMA sur la conn
                # n'affecte que cette conn (pas global), donc safe en
                # multi-tenant et entre requêtes. ``memory_limit`` est validé
                # plus haut contre ``_MEMORY_LIMIT_RE``.
                if memory_limit:
                    conn.execute(f"SET memory_limit = '{memory_limit}'")
                conn.execute(f"SET threads = {int(threads)}")
                # Défense en profondeur : coupe TOUT accès externe au
                # niveau moteur (fichiers locaux, read_csv, ATTACH,
                # httpfs...). La validation statique sqlglot reste la
                # première ligne, mais elle a déjà été contournée
                # (readcsv vs read_csv, FROM '/etc/passwd') — cette
                # option est la garantie dure, indépendante du parsing.
                # ``lock_configuration`` empêche la requête de la
                # réactiver via SET.
                conn.execute("SET enable_external_access = false")
                conn.execute("SET lock_configuration = true")
                t0 = time.perf_counter()
                cur = conn.execute(normalized)
                cols = [d[0] for d in cur.description] if cur.description else []
                rows = cur.fetchmany(max_rows + 1)  # +1 pour détecter truncation
                truncated = len(rows) > max_rows
                rows = rows[:max_rows]
                duration_ms = (time.perf_counter() - t0) * 1000.0
                result_holder["res"] = SqlResult(
                    columns=cols,
                    rows=[list(r) for r in rows],
                    truncated=truncated,
                    duration_ms=duration_ms,
                )
            finally:
                conn.close()
        except Exception as exc:
            error_holder["err"] = exc

    th = threading.Thread(target=_runner, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        # Timeout : on appelle ``conn.interrupt()`` depuis le main thread
        # pour forcer DuckDB à abandonner la query côté C++. Sans ça le
        # thread daemon continue à consommer CPU/RAM et peut s'accumuler en
        # workers zombies. Cf. duckdb.DuckDBPyConnection.interrupt().
        conn = conn_holder.get("conn")
        if conn is not None:
            with __import__("contextlib").suppress(Exception):
                conn.interrupt()
        # Petit grace period pour que le thread termine son cleanup proprement
        # après l'interrupt — sans ça, on revient potentiellement avant que
        # le finally `conn.close()` ait tourné.
        th.join(2.0)
        raise SqlSandboxTimeout(f"query exceeded timeout {timeout_s}s")
    if "err" in error_holder:
        # On ne propage pas le détail DuckDB tel quel pour ne pas leak du schema.
        msg = str(error_holder["err"])
        raise SqlSandboxError(f"execution error: {msg[:200]}") from error_holder["err"]
    res: SqlResult = result_holder["res"]
    return res
