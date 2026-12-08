"""Email service for HeilKom SMTP operations."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode, urlparse


def _get_smtp_config(prefix: str = "HEILKOM_SMTP") -> dict[str, str | int | bool]:
    host = os.getenv(f"{prefix}_HOST", "").strip()
    port = int(os.getenv(f"{prefix}_PORT", "587"))
    user = os.getenv(f"{prefix}_USER", "").strip()
    password = os.getenv(f"{prefix}_PASS", "")
    from_addr = os.getenv(f"{prefix}_FROM", user or "heilkom@localhost")
    use_tls = os.getenv(f"{prefix}_TLS", "true").strip().lower() in {"1", "true", "yes"}
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "from_addr": from_addr,
        "use_tls": use_tls,
    }


def _parse_recipient_list(value: str) -> set[str]:
    return {item.strip().lower() for item in value.split(",") if item.strip()}


def _get_smtp_config_for_recipient(to_email: str) -> dict[str, str | int | bool]:
    normalized_email = to_email.strip().lower()
    practitioner_recipients = _parse_recipient_list(
        os.getenv("HEILKOM_SMTP_PRACTITIONER_RECIPIENTS", "")
    )
    if normalized_email and normalized_email in practitioner_recipients:
        practitioner_config = _get_smtp_config("HEILKOM_SMTP_PRACTITIONER")
        if practitioner_config["host"]:
            return practitioner_config

    patient_config = _get_smtp_config("HEILKOM_SMTP_PATIENT")
    if patient_config["host"]:
        return patient_config

    return _get_smtp_config()


def _send_smtp_message(message: EmailMessage, config: dict[str, str | int | bool]) -> None:
    host = config["host"]
    if not host:
        return
    with smtplib.SMTP(str(host), int(config["port"]), timeout=8) as smtp:
        if config["use_tls"]:
            smtp.starttls()
        user = config["user"]
        if user:
            smtp.login(str(user), str(config["password"]))
        smtp.send_message(message)


def send_otp_mail(*, to_email: str, code: str) -> None:
    config = _get_smtp_config_for_recipient(to_email)
    if not config["host"]:
        return

    message = EmailMessage()
    message["Subject"] = "Ihr HeilKom Login-Link"
    message["From"] = str(config["from_addr"])
    message["To"] = to_email

    raw_login_base = (
        os.getenv("HEILKOM_LOGIN_BASE_URL", "").strip()
        or os.getenv("HEILKOM_AUTH_BASE_URL", "").strip()
    )
    raw_invite_base = os.getenv("HEILKOM_INVITE_BASE_URL", "").strip()
    base_url = raw_login_base.rstrip("/")
    if not base_url and raw_invite_base:
        parsed = urlparse(raw_invite_base)
        if parsed.scheme and parsed.netloc:
            base_url = f"{parsed.scheme}://{parsed.netloc}"
        else:
            base_url = raw_invite_base.rstrip("/")

    code_hint = ""
    if base_url:
        fragment = urlencode({"code": code, "email": to_email})
        code_hint = f"{base_url}/login#{fragment}"

    message.set_content(
        "Offnen Sie den folgenden Link, um sich bei HeilKom anzumelden:\n\n"
        + (f"{code_hint}\n\n" if code_hint else "")
        + "Der Link ist 10 Minuten gultig und kann nur einmal verwendet werden."
    )
    if code_hint:
        message.add_alternative(
            (
                "<html><body>"
                "<p>Offnen Sie den folgenden Link, um sich bei HeilKom anzumelden:</p>"
                f'<p><a href="{code_hint}">Login-Link offnen</a></p>'
                "<p>Der Link ist 10 Minuten gultig und kann nur einmal verwendet werden.</p>"
                "</body></html>"
            ),
            subtype="html",
        )

    _send_smtp_message(message, config)


def send_invitation_mail(
    *,
    to_email: str,
    invite_url: str,
    first_name: str | None,
    last_name: str | None,
) -> None:
    config = _get_smtp_config_for_recipient(to_email)
    if not config["host"]:
        raise RuntimeError("smtp_not_configured")

    full_name = " ".join(part for part in [first_name, last_name] if part)
    salutation = full_name if full_name else "Patient"

    message = EmailMessage()
    message["Subject"] = "Ihre HeilKom Einladung"
    message["From"] = str(config["from_addr"])
    message["Reply-To"] = str(config["from_addr"])
    message["To"] = to_email

    plain_text = (
        f"Guten Tag {salutation},\n\n"
        "Sie wurden zu HeilKom eingeladen.\n"
        f"Registrierung/Annahme der Einladung: {invite_url}\n\n"
        "Falls Sie diese Einladung nicht erwarten, ignorieren Sie diese Nachricht."
    )
    message.set_content(plain_text)
    message.add_alternative(
        (
            "<html><body>"
            f"<p>Guten Tag {salutation},</p>"
            "<p>Sie wurden zu HeilKom eingeladen.</p>"
            f'<p><a href="{invite_url}">Registrierung/Annahme der Einladung</a></p>'
            "<p>Falls Sie diese Einladung nicht erwarten, ignorieren Sie diese Nachricht.</p>"
            "</body></html>"
        ),
        subtype="html",
    )

    _send_smtp_message(message, config)


def send_registration_otp_mail(
    *,
    to_email: str,
    code: str,
    invite_token: str | None = None,
    challenge_id: str | None = None,
) -> None:
    config = _get_smtp_config_for_recipient(to_email)
    if not config["host"]:
        raise RuntimeError("smtp_not_configured")

    message = EmailMessage()
    message["Subject"] = "Ihr HeilKom Registrierungslink"
    message["From"] = str(config["from_addr"])
    message["Reply-To"] = str(config["from_addr"])
    message["To"] = to_email

    raw_register_base = os.getenv("HEILKOM_REGISTER_BASE_URL", "").strip()
    raw_invite_base = os.getenv("HEILKOM_INVITE_BASE_URL", "").strip()
    base_url = raw_register_base.rstrip("/") or raw_invite_base.rstrip("/")

    if base_url:
        parsed = urlparse(base_url)
        if parsed.scheme and parsed.netloc:
            if not parsed.path or parsed.path == "/":
                base_url = f"{parsed.scheme}://{parsed.netloc}/register"
        elif not base_url.endswith("/register"):
            base_url = f"{base_url}/register"

    code_hint = ""
    if base_url:
        params: dict[str, str] = {"code": code}
        if invite_token:
            params["t"] = invite_token
        if challenge_id:
            params["challenge"] = challenge_id
        fragment = urlencode(params)
        code_hint = f"{base_url}#{fragment}"

    message.set_content(
        "Offnen Sie den folgenden Link, um Ihre Registrierung abzuschliessen:\n\n"
        + (f"{code_hint}\n\n" if code_hint else "")
        + "Der Link ist 10 Minuten gultig und kann nur einmal verwendet werden."
    )
    if code_hint:
        message.add_alternative(
            (
                "<html><body>"
                "<p>Offnen Sie den folgenden Link, um Ihre Registrierung abzuschliessen:</p>"
                f'<p><a href="{code_hint}">Registrierungslink offnen</a></p>'
                "<p>Der Link ist 10 Minuten gultig und kann nur einmal verwendet werden.</p>"
                "</body></html>"
            ),
            subtype="html",
        )

    _send_smtp_message(message, config)


def send_email_change_notice(*, to_email: str, masked_new_email: str) -> None:
    config = _get_smtp_config_for_recipient(to_email)
    if not config["host"]:
        return

    message = EmailMessage()
    message["Subject"] = "HeilKom Sicherheitsinfo"
    message["From"] = str(config["from_addr"])
    message["Reply-To"] = str(config["from_addr"])
    message["To"] = to_email
    message.set_content(
        "Fur Ihre HeilKom Einladung wurde eine abweichende Ziel-E-Mail verwendet.\n\n"
        f"Neue bestatigte Adresse: {masked_new_email}\n\n"
        "Wenn Sie das nicht veranlasst haben, wenden Sie sich bitte an Ihre Praxis."
    )

    _send_smtp_message(message, config)


def send_unread_message_notice(
    *, to_email: str, app_url: str, counterpart_name: str | None = None
) -> None:
    config = _get_smtp_config_for_recipient(to_email)
    if not config["host"]:
        return

    counterpart = (counterpart_name or "die andere Seite").strip() or "die andere Seite"
    message = EmailMessage()
    message["Subject"] = "Neue Nachricht in HeilKom"
    message["From"] = str(config["from_addr"])
    message["Reply-To"] = str(config["from_addr"])
    message["To"] = to_email
    message.set_content(
        f"Sie haben eine neue Nachricht von {counterpart} in HeilKom.\n\n"
        f"Zur Konversation: {app_url}\n\n"
        "Sie erhalten fur diese ungelesene Konversation vorerst keine weitere E-Mail."
    )
    message.add_alternative(
        (
            "<html><body>"
            f"<p>Sie haben eine neue Nachricht von <strong>{counterpart}</strong> in HeilKom.</p>"
            f'<p><a href="{app_url}">Konversation offnen</a></p>'
            "<p>Sie erhalten fur diese ungelesene Konversation vorerst keine weitere E-Mail.</p>"
            "</body></html>"
        ),
        subtype="html",
    )

    _send_smtp_message(message, config)


def send_unread_message_reminder(
    *,
    to_email: str,
    app_url: str,
    reminder_number: int,
    counterpart_name: str | None = None,
) -> None:
    config = _get_smtp_config_for_recipient(to_email)
    if not config["host"]:
        return

    counterpart = (counterpart_name or "die andere Seite").strip() or "die andere Seite"
    ordinal = {1: "Erinnerung", 2: "Zweite Erinnerung", 3: "Letzte Erinnerung"}.get(
        reminder_number, "Erinnerung"
    )
    message = EmailMessage()
    message["Subject"] = f"HeilKom: {ordinal} zu einer ungelesenen Nachricht"
    message["From"] = str(config["from_addr"])
    message["Reply-To"] = str(config["from_addr"])
    message["To"] = to_email
    message.set_content(
        f"Sie haben noch eine ungelesene Nachricht von {counterpart} in HeilKom.\n\n"
        f"Zur Konversation: {app_url}\n\n"
        "Bitte offnen Sie die Konversation, wenn Sie antworten oder die Nachricht lesen moechten."
    )
    message.add_alternative(
        (
            "<html><body>"
            f"<p>Sie haben noch eine ungelesene Nachricht von <strong>{counterpart}</strong> in HeilKom.</p>"
            f'<p><a href="{app_url}">Konversation offnen</a></p>'
            "<p>Bitte offnen Sie die Konversation, wenn Sie antworten oder die Nachricht lesen moechten.</p>"
            "</body></html>"
        ),
        subtype="html",
    )

    _send_smtp_message(message, config)
