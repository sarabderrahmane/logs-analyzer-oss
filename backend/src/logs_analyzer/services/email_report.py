"""Phase 6.6 étape 2 — diffusion e-mail du rapport de session.

Rend le rapport HTML (``report_html``) et l'envoie en corps de mail
(multipart/alternative : texte de repli + HTML). SMTP configuré via
``Settings.smtp_*`` ; si ``smtp_host`` est vide, l'appel lève
``EmailNotConfigured`` (503 côté API).

La couche transport est isolée dans ``_send_message`` (seam mockable) :
validation/rendu/format sont testés sans SMTP réel.
"""

from __future__ import annotations

import re
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import structlog

from logs_analyzer import metadata
from logs_analyzer.config import get_settings
from logs_analyzer.services.report_html import render_html_report

log = structlog.get_logger()

# Validation e-mail volontairement permissive (un seul destinataire).
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class EmailNotConfigured(RuntimeError):
    """Aucun serveur SMTP configuré (mappé en 503 côté API)."""


class EmailError(ValueError):
    """Paramètre d'envoi invalide (mappé en 422 côté API)."""


def _send_message(
    msg: MIMEMultipart,
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    use_tls: bool,
) -> None:
    """Seam transport : ouvre la connexion SMTP et envoie. Mockable."""
    import smtplib

    with smtplib.SMTP(host, port, timeout=30) as server:
        if use_tls:
            server.starttls()
        if user:
            server.login(user, password)
        server.send_message(msg)


def send_report_email(session_id: str, to: str, *, subject: str | None = None) -> str:
    """Envoie le rapport HTML de la session à ``to``. Retourne l'expéditeur."""
    recipient = to.strip()
    if not _EMAIL_RE.match(recipient):
        raise EmailError(f"invalid recipient email: {to!r}")

    settings = get_settings()
    if not settings.smtp_host:
        raise EmailNotConfigured(
            "SMTP non configuré (Settings.smtp_host vide) : renseignez "
            "SMTP_HOST/PORT/USER/PASSWORD pour activer la diffusion e-mail."
        )
    sender = settings.smtp_from or settings.smtp_user or settings.admin_email
    if not sender:
        raise EmailNotConfigured("aucun expéditeur (smtp_from/smtp_user/admin_email vides)")

    sess = metadata.get_session(session_id)
    label = sess.label if sess else session_id
    html = render_html_report(session_id)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject or f"Rapport de session — {label}"
    msg["From"] = sender
    msg["To"] = recipient
    text_fallback = (
        f"Rapport de session « {label} » en pièce HTML de ce message. "
        "Ouvrez-le dans un navigateur puis Imprimer → PDF."
    )
    msg.attach(MIMEText(text_fallback, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    _send_message(
        msg,
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
    )
    # Le destinataire n'est pas journalisé en clair (RGPD) — seul le host.
    log.info("report.emailed", session_id=session_id, smtp_host=settings.smtp_host)
    return sender
