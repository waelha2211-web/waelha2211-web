"""Webhook routing settings for direct Render and front-door deployments."""

from dataclasses import dataclass
import re


_SECRET_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,256}$")


@dataclass(frozen=True)
class WebhookSettings:
    url_path: str
    webhook_url: str
    secret_token: str | None
    public_front_door: bool


def resolve_webhook_settings(
    *,
    render_external_url: str,
    public_webhook_url: str | None,
    webhook_secret: str | None,
    bot_token: str,
) -> WebhookSettings:
    """Resolve where Telegram sends updates and where Render listens.

    Without PUBLIC_WEBHOOK_URL and without WEBHOOK_SECRET the behaviour is
    exactly the legacy one: Telegram posts directly to Render at a path
    equal to the bot token, with no secret-token header.

    With WEBHOOK_SECRET alone, Telegram still posts directly to Render,
    but at a path equal to the independent secret and with that secret in
    Telegram's secret-token header, so the bot token is no longer the path.

    With PUBLIC_WEBHOOK_URL, Telegram posts to that front door instead.
    Render still listens on the secret path, and the front door forwards
    updates there with the same secret in the header. An independent
    WEBHOOK_SECRET is required in this mode so the bot token never has to
    be shared with the front door.
    """
    secret = (webhook_secret or "").strip()
    if secret and not _SECRET_PATTERN.fullmatch(secret):
        raise ValueError(
            "WEBHOOK_SECRET must be 16-256 characters using only "
            "A-Z, a-z, 0-9, '_' and '-'."
        )

    public_url = (public_webhook_url or "").strip().rstrip("/")
    if public_url:
        if not public_url.startswith("https://"):
            raise ValueError("PUBLIC_WEBHOOK_URL must start with https://.")
        if not secret:
            raise ValueError(
                "WEBHOOK_SECRET is required when PUBLIC_WEBHOOK_URL is set."
            )
        return WebhookSettings(
            url_path=secret,
            webhook_url=public_url,
            secret_token=secret,
            public_front_door=True,
        )

    if secret:
        return WebhookSettings(
            url_path=secret,
            webhook_url=f"{render_external_url.rstrip('/')}/{secret}",
            secret_token=secret,
            public_front_door=False,
        )

    return WebhookSettings(
        url_path=bot_token,
        webhook_url=f"{render_external_url.rstrip('/')}/{bot_token}",
        secret_token=None,
        public_front_door=False,
    )
