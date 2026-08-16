"""Verification helpers for delegated payment authorization."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any, Mapping


ACTION = "payment:process"
RESOURCE = "zen7-payment-agent"
REQUIRED_CLAIMS = {
    "version",
    "subject",
    "action",
    "resource",
    "request_hash",
    "expires_at",
    "nonce",
    "signature",
}


class AuthorizationError(ValueError):
    """Raised when a delegated request is not authorized."""


def _canonical_json(value: Mapping[str, Any]) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def payment_request_hash(
    *,
    message: str,
    user_id: str,
    owner_wallet_address: str,
    payment_info: Mapping[str, Any],
) -> str:
    """Return a stable digest for the fields authorized by the grant."""
    request = {
        "message": message,
        "owner_wallet_address": owner_wallet_address,
        "payment_info": payment_info,
        "user_id": user_id,
    }
    return hashlib.sha256(_canonical_json(request)).hexdigest()


def sign_grant(claims: Mapping[str, Any], secret: str) -> str:
    """Sign grant claims. This function belongs in the trusted approval layer."""
    if not secret:
        raise ValueError("authorization secret is required")
    unsigned = {key: value for key, value in claims.items() if key != "signature"}
    return hmac.new(
        secret.encode("utf-8"),
        _canonical_json(unsigned),
        hashlib.sha256,
    ).hexdigest()


def verify_payment_grant(
    grant: Mapping[str, Any],
    *,
    secret: str,
    message: str,
    user_id: str,
    owner_wallet_address: str,
    payment_info: Mapping[str, Any],
    now: int | None = None,
) -> str:
    """Verify an action-specific grant and return its nonce."""
    if not isinstance(grant, Mapping):
        raise AuthorizationError("delegation authorization is required")

    missing = REQUIRED_CLAIMS.difference(grant)
    if missing:
        raise AuthorizationError("delegation authorization is incomplete")
    if grant["version"] != 1:
        raise AuthorizationError("unsupported authorization version")
    if grant["subject"] != user_id:
        raise AuthorizationError("authorization subject does not match user")
    if grant["action"] != ACTION or grant["resource"] != RESOURCE:
        raise AuthorizationError("action or resource is not authorized")

    try:
        expires_at = int(grant["expires_at"])
    except (TypeError, ValueError) as exc:
        raise AuthorizationError("invalid authorization expiry") from exc
    if expires_at <= (int(time.time()) if now is None else now):
        raise AuthorizationError("delegation authorization has expired")

    expected_hash = payment_request_hash(
        message=message,
        user_id=user_id,
        owner_wallet_address=owner_wallet_address,
        payment_info=payment_info,
    )
    if not hmac.compare_digest(str(grant["request_hash"]), expected_hash):
        raise AuthorizationError("request does not match authorization")

    expected_signature = sign_grant(grant, secret)
    if not hmac.compare_digest(str(grant["signature"]), expected_signature):
        raise AuthorizationError("invalid authorization signature")

    nonce = grant["nonce"]
    if not isinstance(nonce, str) or not nonce.strip():
        raise AuthorizationError("authorization nonce is required")
    return nonce
