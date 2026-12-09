"""Outbound email: one small interface, two providers, HTML from Jinja2 templates.

Routes never build HTML or talk HTTP. They queue one of the ``send_*``
coroutines below with FastAPI ``BackgroundTasks``.

Failures are loud on purpose. A provider error is logged with its traceback,
the email is stored in ``failed_emails`` for an admin to retry or discard, and
the error is re-raised. The only quiet path is "no provider configured":
the console adapter is used and says so.
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.config import settings
from app.database import SessionLocal
from app.models.failed_email import FailedEmail

logger = logging.getLogger(__name__)

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
BREVO_TIMEOUT_SECONDS = 10
CONSOLE_PREVIEW_CHARS = 300

# autoescape: names, titles and messages come from users and must never become markup.
# StrictUndefined: a template variable we forgot to pass raises instead of rendering blank.
_templates = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parent.parent / "templates" / "email"),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
)


@dataclass(frozen=True)
class EmailMessage:
    to_email: str
    to_name: str | None
    subject: str
    html: str
    reply_to_email: str | None = None
    reply_to_name: str | None = None
    # False for emails carrying a one-time code: a failed one is logged but never written to failed_emails.
    store_on_failure: bool = True
    headers: dict | None = None


class EmailDeliveryError(Exception):
    """The provider refused the email or could not be reached.

    The text never contains the recipient or the message, so it is safe to log and store.
    """


class EmailAdapter(ABC):
    @abstractmethod
    async def send(self, message: EmailMessage) -> None:
        """Deliver the message or raise."""


class ConsoleEmailAdapter(EmailAdapter):
    """Writes the email to the log. For local development and for before an account exists."""

    async def send(self, message: EmailMessage) -> None:
        logger.info(
            "EMAIL (console) to=%s subject=%r body=%s",
            message.to_email,
            message.subject,
            message.html[:CONSOLE_PREVIEW_CHARS],
        )


class BrevoEmailAdapter(EmailAdapter):
    """Sends through Brevo's HTTPS API (port 443), so it works on Cloud Run with no SMTP."""

    def __init__(self, api_key: str, sender_email: str, sender_name: str):
        self._api_key = api_key
        self._sender = {"email": sender_email, "name": sender_name}

    async def send(self, message: EmailMessage) -> None:
        recipient = {"email": message.to_email}
        if message.to_name:
            recipient["name"] = message.to_name

        payload = {
            "sender": self._sender,
            "to": [recipient],
            "subject": message.subject,
            "htmlContent": message.html,
        }

        if message.headers:
            payload["headers"] = message.headers

        if message.reply_to_email:
            payload["replyTo"] = {"email": message.reply_to_email}
            if message.reply_to_name:
                payload["replyTo"]["name"] = message.reply_to_name

        try:
            async with httpx.AsyncClient(timeout=BREVO_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    BREVO_API_URL,
                    json=payload,
                    headers={"api-key": self._api_key, "accept": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise EmailDeliveryError(
                f"Could not reach Brevo ({type(exc).__name__})"
            ) from exc

        if response.is_error:
            try:
                code = response.json().get("code")
            except ValueError:
                code = None
            raise EmailDeliveryError(
                f"Brevo rejected the email (HTTP {response.status_code}, code={code})"
            )


def get_adapter() -> EmailAdapter:
    if settings.email_provider == "brevo":
        if settings.email_api_key and settings.sender_email:
            return BrevoEmailAdapter(
                settings.email_api_key,
                settings.sender_email,
                settings.app_name,
            )

        logger.warning(
            "EMAIL_PROVIDER=brevo but EMAIL_API_KEY or SENDER_EMAIL is not set; "
            "emails are only being printed to the log."
        )

    return ConsoleEmailAdapter()


def _store_failure(message: EmailMessage, error: str) -> None:
    db = SessionLocal()

    try:
        now = datetime.utcnow()
        db.add(
            FailedEmail(
                to_email=message.to_email,
                to_name=message.to_name,
                subject=message.subject[:200],
                html=message.html,
                reply_to_email=message.reply_to_email,
                reply_to_name=message.reply_to_name,
                error=error[:300],
                attempts=1,
                created_at=now,
                last_attempt_at=now,
            )
        )
        db.commit()
    finally:
        db.close()


async def deliver(message: EmailMessage) -> None:
    try:
        await get_adapter().send(message)
    except Exception as exc:
        if not message.store_on_failure:
            logger.exception("Email delivery failed; not stored because it carries a one-time code.")
            raise

        logger.exception("Email delivery failed; stored for an admin to retry or discard.")
        await asyncio.to_thread(
            _store_failure,
            message,
            f"{type(exc).__name__}: {exc}",
        )
        raise


async def send_welcome(name: str, email: str) -> None:
    await deliver(
        EmailMessage(
            to_email=email,
            to_name=name,
            subject="Welcome to InfyExchange",
            html=_templates.get_template("welcome.html").render(name=name),
        )
    )


async def send_enquiry_alert(
    *,
    listing_title: str,
    owner_name: str,
    sender_name: str,
    sender_email: str,
    message: str | None,
) -> None:
    if not settings.admin_email:
        logger.warning("Enquiry alert not sent: ADMIN_EMAIL is not set.")
        return

    await deliver(
        EmailMessage(
            to_email=settings.admin_email,
            to_name=None,
            subject=f"New enquiry: {listing_title}"[:200],
            html=_templates.get_template("enquiry_admin.html").render(
                listing_title=listing_title,
                owner_name=owner_name,
                sender_name=sender_name,
                sender_email=sender_email,
                message=message,
            ),
            # Replying to the alert reaches the person who enquired.
            reply_to_email=sender_email,
            reply_to_name=sender_name,
        )
    )


def app_link(path: str) -> str | None:
    """A link into the site, or None when FRONTEND_BASE_URL is not set (the email then has no link)."""
    base = settings.frontend_base_url.strip().rstrip("/")
    return f"{base}{path}" if base else None


async def _send_notice(
    *,
    to_name: str,
    to_email: str,
    subject: str,
    lines: list[str],
    path: str,
    link_label: str,
) -> None:
    # Member-to-member emails never carry an email address, a phone number or chat text:
    # contact details are only ever revealed inside the site.
    try:
        await deliver(
            EmailMessage(
                to_email=to_email,
                to_name=to_name,
                subject=subject[:200],
                html=_templates.get_template("notice.html").render(
                    name=to_name,
                    lines=lines,
                    link=app_link(path),
                    link_label=link_label,
                ),
            )
        )
    except Exception:
        # deliver() has already logged it and stored it for an admin to retry. It ends here so the
        # tasks queued after this notice (the admin alert) still run.
        return


async def send_enquiry_to_owner(*, owner_name: str, owner_email: str, sender_name: str, listing_title: str) -> None:
    await _send_notice(
        to_name=owner_name,
        to_email=owner_email,
        subject=f"New enquiry: {listing_title}",
        lines=[
            f"{sender_name} sent an enquiry about your listing \"{listing_title}\".",
            "Open your enquiries to accept or decline it.",
        ],
        path="/activity",
        link_label="See your enquiries",
    )


async def send_enquiry_accepted(
    *, buyer_name: str, buyer_email: str, owner_name: str, listing_title: str, interest_id: int
) -> None:
    await _send_notice(
        to_name=buyer_name,
        to_email=buyer_email,
        subject=f"Enquiry accepted: {listing_title}",
        lines=[f"{owner_name} accepted your enquiry about \"{listing_title}\". You can chat now."],
        path=f"/chats/{interest_id}",
        link_label="Open the chat",
    )


async def send_enquiry_declined(
    *, buyer_name: str, buyer_email: str, owner_name: str, listing_title: str, reply: str | None
) -> None:
    lines = [f"{owner_name} declined your enquiry about \"{listing_title}\"."]
    if reply:
        lines.append(f"They said: {reply}")
    await _send_notice(
        to_name=buyer_name,
        to_email=buyer_email,
        subject=f"Enquiry declined: {listing_title}",
        lines=lines,
        path="/listings",
        link_label="Browse other listings",
    )


async def send_new_message(
    *, to_name: str, to_email: str, from_name: str, listing_title: str, interest_id: int
) -> None:
    await _send_notice(
        to_name=to_name,
        to_email=to_email,
        subject=f"New message about {listing_title}",
        lines=[f"{from_name} sent you a message about \"{listing_title}\"."],
        path=f"/chats/{interest_id}",
        link_label="Read it",
    )


async def send_code(*, name: str, email: str, code: str, reset: bool = False, delete: bool = False) -> None:
    subject, intro = (
        ("Confirm deleting your InfyExchange account", "Use this code to confirm deleting your account. This cannot be undone:")
        if delete
        else ("Your InfyExchange password reset code", "Use this code to choose a new password:")
        if reset
        else ("Confirm your email for InfyExchange", "Use this code to confirm your email address:")
    )
    await deliver(
        EmailMessage(
            to_email=email,
            to_name=name,
            subject=subject,
            html=_templates.get_template("code.html").render(
                name=name,
                intro=intro,
                code=code,
                minutes=settings.email_code_minutes,
            ),
            store_on_failure=False,
        )
    )


async def send_google_only_notice(*, name: str, email: str) -> None:
    await _send_notice(
        to_name=name,
        to_email=email,
        subject="Signing in to InfyExchange",
        lines=[
            "Someone asked to reset the password for this address.",
            (
                "Your account signs in with Google, so there is no password to reset. "
                "Use \"Sign in with Google\". You can add a password later from your profile."
            ),
        ],
        path="/login",
        link_label="Go to login",
    )


async def send_digest(
    *,
    name: str,
    email: str,
    items: list[dict],
    more: int,
    unsubscribe_link: str | None,
) -> None:
    await deliver(
        EmailMessage(
            to_email=email,
            to_name=name,
            subject="New on InfyExchange today",
            html=_templates.get_template("digest.html").render(
                name=name,
                items=items,
                more=more,
                browse_link=app_link("/listings"),
                unsubscribe_link=unsubscribe_link,
            ),
            headers={"List-Unsubscribe": f"<{unsubscribe_link}>"} if unsubscribe_link else None,
        )
    )


async def send_offer_received(*, owner_name: str, owner_email: str, offerer_name: str, listing_title: str, need_title: str) -> None:
    await _send_notice(
        to_name=owner_name,
        to_email=owner_email,
        subject=f"An offer for your need: {need_title}",
        lines=[f"{offerer_name} offered \"{listing_title}\" for your need \"{need_title}\"."],
        path="/activity",
        link_label="See the offer",
    )


async def send_offer_accepted(*, offerer_name: str, offerer_email: str, owner_name: str, listing_title: str, interest_id: int) -> None:
    await _send_notice(
        to_name=offerer_name,
        to_email=offerer_email,
        subject=f"Offer accepted: {listing_title}",
        lines=[f"{owner_name} accepted your offer of \"{listing_title}\". You can chat now."],
        path=f"/chats/{interest_id}",
        link_label="Open the chat",
    )
