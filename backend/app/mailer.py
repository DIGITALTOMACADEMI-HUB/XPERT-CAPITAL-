import smtplib
import ssl
from email.message import EmailMessage


class MailError(Exception):
    pass


def send_email(cfg, to, subject, body):
    """Envoi SMTP réel. Lève MailError si le SMTP n'est pas configuré ou échoue (jamais de simulation)."""
    if not (cfg["SMTP_HOST"] and cfg["SMTP_USER"] and cfg["SMTP_PASSWORD"]):
        raise MailError("smtp_not_configured")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["SMTP_FROM"] or cfg["SMTP_USER"]
    msg["To"] = to
    msg.set_content(body)
    try:
        port = cfg["SMTP_PORT"]
        if port == 465:
            with smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, timeout=15, context=ssl.create_default_context()) as s:
                s.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
                s.send_message(msg)
        else:
            with smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=15) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
                s.send_message(msg)
    except Exception as exc:  # noqa
        raise MailError("smtp_failed") from exc
