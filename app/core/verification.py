"""Construct verification links without persisting the bearer token in the outbox."""
import base64
import hashlib
import hmac
import re
import secrets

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
