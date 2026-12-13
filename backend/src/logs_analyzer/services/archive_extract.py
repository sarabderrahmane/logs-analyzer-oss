"""Extraction des archives uploadees (.zip / .rar) en fichiers de logs.

Le frontend autorise desormais l'upload d'archives. La task d'ingest
(``ingest_task``) detecte l'extension via :func:`is_archive`, extrait les
membres dans un repertoire temporaire avec :func:`extract_archive`, puis
ingest chaque fichier de log produit individuellement.

Securite :
    - Path traversal : on rejette tout membre dont le chemin resolu
      sort du repertoire d'extraction (Zip-Slip).
    - Plafond : la somme des tailles non compressees est verifiee
      contre ``Settings.max_decompressed_bytes`` pour eviter les
      bombes d'archive.
    - RAR : depend de la lib ``rarfile`` (Python wrapper) et d'un
      backend systeme (``unrar`` / ``bsdtar``). Si absent, lever
      ``ArchiveError`` avec un message explicite.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger()


_ARCHIVE_EXTS = {".zip", ".rar"}

# Extensions ignorees lors de l'extraction (fichiers parasites courants).
_IGNORED_EXTS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".mp3",
    ".mp4",
    ".mov",
    ".avi",
    ".webm",
    ".exe",
    ".dll",
    ".so",
    ".dmg",
    ".ds_store",
}


class ArchiveError(Exception):
    """Erreur d'extraction (corruption, path traversal, backend manquant)."""


def is_archive(path: Path) -> bool:
    """True si l'extension est .zip ou .rar."""
    return path.suffix.lower() in _ARCHIVE_EXTS


def _is_log_candidate(name: str) -> bool:
    """Filtre permissif : on garde les fichiers qui *peuvent* etre des logs.

    Refuse explicitement les binaires et les fichiers caches. Le parser
    fera le tri final (format auto-detect, lignes vides, etc.).
    """
    if not name or name.endswith("/"):
        return False
    # __MACOSX/ : metadonnees AppleDouble parasites dans les zip OSX.
    if name.startswith("__MACOSX/") or "/__MACOSX/" in name:
        return False
    base = name.rsplit("/", 1)[-1]
    if base.startswith(".") or base.startswith("~"):
        return False
    suffix = ("." + base.rsplit(".", 1)[-1].lower()) if "." in base else ""
    return suffix not in _IGNORED_EXTS


def _safe_join(base: Path, member: str) -> Path:
    """Resout ``base / member`` en interdisant la sortie de ``base``."""
    target = (base / member).resolve()
    base_resolved = base.resolve()
    try:
        target.relative_to(base_resolved)
    except ValueError as exc:
        raise ArchiveError(f"path traversal interdit : {member!r}") from exc
    return target


def extract_archive(
    archive_path: Path,
    dest_dir: Path,
    *,
    max_total_bytes: int,
    max_members: int,
    max_extracted_files: int,
) -> list[Path]:
    """Extrait les fichiers candidats logs depuis une archive.

    Retourne la liste triee des chemins extraits (alphabetique). Levee
    ``ArchiveError`` si format inconnu, archive corrompue, path traversal,
    ou taille decompressee > ``max_total_bytes``.
    """
    suffix = archive_path.suffix.lower()
    dest_dir.mkdir(parents=True, exist_ok=True)

    if suffix == ".zip":
        return _extract_zip(
            archive_path,
            dest_dir,
            max_total_bytes=max_total_bytes,
            max_members=max_members,
            max_extracted_files=max_extracted_files,
        )
    if suffix == ".rar":
        return _extract_rar(
            archive_path,
            dest_dir,
            max_total_bytes=max_total_bytes,
            max_members=max_members,
            max_extracted_files=max_extracted_files,
        )
    raise ArchiveError(f"extension inconnue : {suffix!r}")


def _extract_zip(
    archive_path: Path,
    dest_dir: Path,
    *,
    max_total_bytes: int,
    max_members: int,
    max_extracted_files: int,
) -> list[Path]:
    extracted: list[Path] = []
    total = 0
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > max_members:
                raise ArchiveError(
                    f"archive contient trop d'entrees ({len(infos)} > {max_members})"
                )
            # Pre-flight : taille cumulee non compressee.
            cumulative = sum(info.file_size for info in infos if not info.is_dir())
            if cumulative > max_total_bytes:
                raise ArchiveError(
                    f"archive trop grosse une fois decompressee "
                    f"({cumulative} > {max_total_bytes} octets)"
                )
            for info in infos:
                if info.is_dir():
                    continue
                if not _is_log_candidate(info.filename):
                    continue
                if len(extracted) >= max_extracted_files:
                    raise ArchiveError(
                        "archive contient trop de fichiers logs candidats "
                        f"({len(extracted) + 1} > {max_extracted_files})"
                    )
                target = _safe_join(dest_dir, info.filename)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, target.open("wb") as dst:
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_total_bytes:
                            raise ArchiveError(
                                f"archive trop grosse une fois decompressee "
                                f"({total} > {max_total_bytes} octets)"
                            )
                        dst.write(chunk)
                if target.stat().st_size > 0:
                    extracted.append(target)
    except zipfile.BadZipFile as exc:
        raise ArchiveError(f"archive zip corrompue : {exc}") from exc
    extracted.sort()
    return extracted


def _is_bsdtar_binary(path: str) -> bool:
    """True si le binaire ``tar`` accepte est libarchive/bsdtar (et non GNU tar).

    GNU tar ne sait pas lire les RAR ; bsdtar (livre par libarchive, et embarque
    par Windows 10+ dans System32) sait via le module rar de libarchive.
    """
    try:
        # ``path`` vient de shutil.which() ou de %SystemRoot%\System32,
        # jamais d'une entrée utilisateur ; arguments statiques.
        out = subprocess.run(  # noqa: S603
            [path, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    blob = (out.stdout + out.stderr).lower()
    return "bsdtar" in blob or "libarchive" in blob


def _find_bsdtar() -> str | None:
    """Cherche un binaire bsdtar utilisable (renvoie le chemin absolu).

    On teste : ``bsdtar`` puis ``tar`` dans PATH, puis le ``tar.exe``
    bundle dans ``%SystemRoot%\\System32`` sur Windows.
    """
    for name in ("bsdtar", "tar"):
        found = shutil.which(name)
        if found and _is_bsdtar_binary(found):
            return found
    # Windows : System32 expose tar.exe (bsdtar) meme quand un GNU tar
    # est devant dans PATH (ex : Git for Windows).
    sysroot = os.environ.get("SYSTEMROOT")
    if sysroot:
        candidate = os.path.join(sysroot, "System32", "tar.exe")
        if os.path.exists(candidate) and _is_bsdtar_binary(candidate):
            return candidate
    return None


def _configure_rarfile_backend(rarfile_mod: Any) -> None:
    """Probe les backends disponibles et configure rarfile.

    Priorite : ``unrar`` > ``bsdtar`` > ``tar`` (Windows System32).
    Sur Linux / macOS, le defaut (``unrar`` / ``bsdtar``) marche
    directement si installe.
    """
    if shutil.which(rarfile_mod.UNRAR_TOOL) is not None:
        return
    bsdtar = _find_bsdtar()
    if bsdtar is not None:
        rarfile_mod.BSDTAR_TOOL = bsdtar


def _extract_rar(
    archive_path: Path,
    dest_dir: Path,
    *,
    max_total_bytes: int,
    max_members: int,
    max_extracted_files: int,
) -> list[Path]:
    try:
        import rarfile
    except ImportError as exc:
        raise ArchiveError(
            "support RAR indisponible : installer le paquet 'rarfile' "
            "et un backend systeme (unrar ou bsdtar)."
        ) from exc

    _configure_rarfile_backend(rarfile)

    # rarfile peut s'appuyer sur unrar.exe (Windows) ou unrar / bsdtar (Linux).
    # Une absence de backend leve rarfile.RarCannotExec a l'extraction.
    extracted: list[Path] = []
    total = 0
    try:
        with rarfile.RarFile(str(archive_path)) as rf:
            infos = rf.infolist()
            if len(infos) > max_members:
                raise ArchiveError(
                    f"archive contient trop d'entrees ({len(infos)} > {max_members})"
                )
            cumulative = sum(info.file_size for info in infos if not info.is_dir())
            if cumulative > max_total_bytes:
                raise ArchiveError(
                    f"archive trop grosse une fois decompressee "
                    f"({cumulative} > {max_total_bytes} octets)"
                )
            for info in infos:
                if info.is_dir():
                    continue
                if not _is_log_candidate(info.filename):
                    continue
                if len(extracted) >= max_extracted_files:
                    raise ArchiveError(
                        "archive contient trop de fichiers logs candidats "
                        f"({len(extracted) + 1} > {max_extracted_files})"
                    )
                target = _safe_join(dest_dir, info.filename)
                target.parent.mkdir(parents=True, exist_ok=True)
                with rf.open(info) as src, target.open("wb") as dst:
                    while True:
                        chunk = src.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_total_bytes:
                            raise ArchiveError(
                                f"archive trop grosse une fois decompressee "
                                f"({total} > {max_total_bytes} octets)"
                            )
                        dst.write(chunk)
                if target.stat().st_size > 0:
                    extracted.append(target)
    except rarfile.BadRarFile as exc:
        raise ArchiveError(f"archive rar corrompue : {exc}") from exc
    except rarfile.RarCannotExec as exc:
        raise ArchiveError("backend rar manquant (installer 'unrar' ou 'bsdtar').") from exc
    except rarfile.Error as exc:
        raise ArchiveError(f"erreur lecture rar : {exc}") from exc
    extracted.sort()
    return extracted


def cleanup_dir(path: Path) -> None:
    """Supprime un repertoire d'extraction. Silencieux si absent."""
    try:
        shutil.rmtree(path, ignore_errors=True)
    except OSError as exc:
        log.warning("archive_extract.cleanup_failed", path=str(path), error=str(exc))
