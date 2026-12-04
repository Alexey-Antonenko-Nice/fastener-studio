"""Opaque, signed artifact identifiers and download lifecycle helpers."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any, Mapping

from ..domain.errors import ApiError


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(value + padding)
    except Exception as exc:
        raise ValueError("invalid base64") from exc


class ArtifactIdService:
    """Server-signed artifact references; the cache key alone is not a token."""

    def __init__(self, secret: str | bytes | None = None, ttl_seconds: int = 3600) -> None:
        if isinstance(secret, str):
            secret = secret.encode("utf-8")
        self._secret = secret or secrets.token_bytes(32)
        if len(self._secret) < 16:
            raise ValueError("artifact id secret must be at least 16 bytes")
        self._ttl = int(ttl_seconds)
        if self._ttl <= 0:
            raise ValueError("artifact id ttl must be positive")

    def issue(
        self,
        selection: Mapping[str, Any],
        representation: str,
        namespace: str,
        cache_key: str,
        artifact_sha256: str,
        artifact_bytes: int,
    ) -> str:
        payload = {
            "v": 1,
            "purpose": "fastener-step-download",
            "namespace": namespace,
            "selection": dict(selection),
            "representation": representation,
            "cache_key": cache_key,
            "artifact": {"sha256": artifact_sha256, "bytes": artifact_bytes},
            "exp": int(time.time()) + self._ttl,
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        signature = hmac.new(self._secret, raw, hashlib.sha256).digest()
        return _b64encode(raw) + "." + _b64encode(signature)

    def decode(self, token: str) -> dict[str, Any]:
        if not isinstance(token, str) or not (1 <= len(token) <= 8192):
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        try:
            encoded, signature_text = token.split(".", 1)
            raw = _b64decode(encoded)
            signature = _b64decode(signature_text)
        except (ValueError, AttributeError) as exc:
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404) from exc
        expected = hmac.new(self._secret, raw, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404) from exc
        if not isinstance(payload, dict) or payload.get("v") != 1:
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        if payload.get("namespace") not in {"production", "development"}:
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        if payload.get("purpose") != "fastener-step-download":
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        cache_key = payload.get("cache_key")
        if not isinstance(cache_key, str) or len(cache_key) != 64 or any(char not in "0123456789abcdef" for char in cache_key):
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        artifact = payload.get("artifact")
        if not isinstance(artifact, dict) or not isinstance(artifact.get("bytes"), int) or isinstance(artifact.get("bytes"), bool) or artifact["bytes"] <= 0:
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        digest = artifact.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        exp = payload.get("exp")
        if not isinstance(exp, int) or isinstance(exp, bool) or exp < int(time.time()):
            raise ApiError("Artifact identifier has expired.", code="artifact_expired", status=404)
        if not isinstance(payload.get("selection"), dict) or not isinstance(payload.get("representation"), str):
            raise ApiError("Artifact identifier is invalid.", code="artifact_not_found", status=404)
        return payload
