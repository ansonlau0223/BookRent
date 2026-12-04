"""Construct verification links without persisting the bearer token in the outbox."""
import base64
import hashlib
import hmac
from html import escape
import re
import secrets
from urllib.parse import urlsplit

from app.core.config import settings


_MARKER = re.compile(r"\[\[bookrent-verification:([A-Za-z0-9_-]{43})\]\]")


def new_verification_nonce() -> str:
    return secrets.token_urlsafe(32)


def verification_token(nonce: str) -> str:
    digest = hmac.new(
        settings.jwt_secret.encode("utf-8"),
        ("bookrent-email-verification:" + nonce).encode("ascii"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verification_marker(nonce: str) -> str:
    return f"[[bookrent-verification:{nonce}]]"


def render_verification_body(body: str) -> str:
    return _MARKER.sub(lambda match: verification_token(match.group(1)), body)


def render_verification_html(body: str) -> str | None:
    """Render HTML only for outbox messages carrying a verification marker."""
    lines = [line.strip() for line in body.splitlines() if _MARKER.search(line)]
    if not lines:
        return None
    if len(lines) != 1 or len(_MARKER.findall(lines[0])) != 1:
        raise ValueError("Invalid verification email template")
    url = render_verification_body(lines[0])
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Invalid verification URL")
    safe_url = escape(url, quote=True)
    return (
        "<html><body><p>Welcome to BookRent.</p>"
        "<p>Please verify your email address to activate your account.</p>"
        f'<p><a href="{safe_url}" style="display:inline-block;padding:12px 20px;'
        'background:#2457a7;color:#ffffff;text-decoration:none;border-radius:4px;">'
        "Verify Email</a></p>"
        "<p>This verification link expires in 24 hours.</p>"
        "<p>If the button does not work, copy and paste this URL into your browser:</p>"
        f"<p>{safe_url}</p>"
        "<p>If you did not create this account, you can ignore this email.</p>"
        "</body></html>"
    )
