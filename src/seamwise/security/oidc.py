# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional OpenID Connect (OAuth 2.0) bearer-token validation for the HTTP adapter.

Off by default: the recommended deployment keeps authentication, MFA and rate limiting in the gateway
or identity provider in front of the stateless API. When the API must be exposed without such a
gateway, set SEAMWISE_OIDC_ISSUER and SEAMWISE_OIDC_AUDIENCE (and SEAMWISE_OIDC_JWKS_URL if the
issuer's keys are not at <issuer>/.well-known/jwks.json). Every /v1 request then needs a valid
access token: asymmetric signature only (RS256, ES256, EdDSA), issuer, audience, expiry and issued-at
are enforced, with 60 s of clock skew. MFA is enforced by the identity provider; set
SEAMWISE_OIDC_REQUIRE_MFA=1 to also require "mfa" in the token's `amr` claim.

Requires ``seamwise[security]`` (PyJWT with cryptography)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ..errors import ValidationError

ALGORITHMS = ("RS256", "ES256", "EdDSA")  # never "none" or shared-secret HMAC
LEEWAY_S = 60


class AuthError(Exception):
    """Token missing or invalid (HTTP 401)."""


@dataclass(frozen=True)
class OidcConfig:
    issuer: str
    audience: str
    jwks_url: str
    require_mfa: bool = False

    @staticmethod
    def from_env(env: Mapping[str, str] | None = None) -> OidcConfig | None:
        e = os.environ if env is None else env
        issuer = e.get("SEAMWISE_OIDC_ISSUER", "").strip()
        if not issuer:
            return None
        audience = e.get("SEAMWISE_OIDC_AUDIENCE", "").strip()
        if not audience:
            raise ValidationError("SEAMWISE_OIDC_AUDIENCE is required when SEAMWISE_OIDC_ISSUER is set")
        jwks = e.get("SEAMWISE_OIDC_JWKS_URL", "").strip() or issuer.rstrip("/") + "/.well-known/jwks.json"
        if not jwks.startswith("https://"):
            raise ValidationError("the JWKS URL must use https")
        return OidcConfig(issuer, audience, jwks, e.get("SEAMWISE_OIDC_REQUIRE_MFA", "") == "1")


class TokenValidator:
    """Validates bearer tokens against an issuer. `key_resolver(token) -> key` can replace the JWKS
    client (tests, air-gapped deployments with a pinned key)."""

    def __init__(self, config: OidcConfig, key_resolver: Any = None) -> None:
        try:
            import jwt
        except ImportError as exc:  # pragma: no cover - exercised only without the extra
            raise ValidationError("OIDC needs the optional extra: pip install seamwise[security]") from exc
        self._jwt = jwt
        self.config = config
        if key_resolver is None:
            client = jwt.PyJWKClient(config.jwks_url, cache_keys=True, lifespan=600)
            key_resolver = lambda token: client.get_signing_key_from_jwt(token).key  # noqa: E731
        self._resolve = key_resolver

    def validate(self, authorization: str | None) -> dict[str, Any]:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise AuthError("missing bearer token")
        token = authorization.split(" ", 1)[1].strip()
        try:
            header = self._jwt.get_unverified_header(token)
            if header.get("alg") not in ALGORITHMS:
                raise AuthError("token algorithm not allowed")
            claims: dict[str, Any] = self._jwt.decode(
                token,
                key=self._resolve(token),
                algorithms=list(ALGORITHMS),
                audience=self.config.audience,
                issuer=self.config.issuer,
                leeway=LEEWAY_S,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except AuthError:
            raise
        except Exception as exc:  # expired, wrong issuer/audience, bad signature, unreachable JWKS...
            raise AuthError("invalid token") from exc
        if self.config.require_mfa:
            amr = claims.get("amr")
            # RFC 8176 makes amr an array; a string would turn the check into a substring match
            if not isinstance(amr, list) or "mfa" not in amr:
                raise AuthError("multi-factor authentication required")
        return claims
