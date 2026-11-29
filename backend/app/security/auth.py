"""Server-side Supabase JWT verification and strict resource-ownership enforcement."""
from __future__ import annotations

from dataclasses import dataclass

import jwt
from jwt import PyJWKClient

from app.config import Settings
from app.errors import APIError


@dataclass(frozen=True)
class AuthUser:
    """Verified user identity derived strictly from a signed JWT `sub` claim."""

    user_id: str
    role: str = "authenticated"


class SupabaseJWTVerifier:
    """Verifies Supabase access tokens via JWKS and fails closed when unconfigured."""

    def __init__(self, settings: Settings, *, jwk_client: PyJWKClient | None = None) -> None:
        self._settings = settings
        self._jwk_client = jwk_client

    def _expected_issuer(self) -> str:
        if self._settings.supabase_jwt_issuer and self._settings.supabase_jwt_issuer.strip():
            return self._settings.supabase_jwt_issuer.strip()
        base = (self._settings.supabase_url or "").strip().rstrip("/")
        return f"{base}/auth/v1" if base else ""

    def _get_jwk_client(self) -> PyJWKClient:
        if self._jwk_client is not None:
            return self._jwk_client
        jwks_url = (self._settings.supabase_jwks_url or "").strip()
        if not jwks_url:
            raise APIError(503, "AUTH_NOT_CONFIGURED", "Authentication provider is not configured.")
        self._jwk_client = PyJWKClient(jwks_url)
        return self._jwk_client

    def verify_bearer_token(self, authorization_header: str | None) -> AuthUser:
        """Validate Bearer JWT strictly; never trust client-supplied user IDs."""
        if not self._settings.is_supabase_auth_configured():
            raise APIError(503, "AUTH_NOT_CONFIGURED", "Authentication is not enabled on this server.")

        if not authorization_header or not authorization_header.startswith("Bearer "):
            raise APIError(401, "AUTH_REQUIRED", "Valid Bearer token is required.")

        token = authorization_header[len("Bearer ") :].strip()
        if not token:
            raise APIError(401, "AUTH_REQUIRED", "Valid Bearer token is required.")

        issuer = self._expected_issuer()
        try:
            signing_key = self._get_jwk_client().get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256", "ES256"],
                audience="authenticated",
                issuer=issuer,
                options={"require": ["sub", "exp", "iss"]},
            )
        except APIError:
            raise
        except jwt.PyJWTError as exc:
            raise APIError(401, "AUTH_INVALID", "Authentication token is invalid or expired.") from exc

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise APIError(401, "AUTH_INVALID", "Authentication token missing subject.")

        role = str(claims.get("role") or "authenticated")
        return AuthUser(user_id=subject.strip(), role=role)


def assert_resource_owner(user: AuthUser, resource_owner_id: str) -> None:
    """Enforce strict tenant ownership; reject cross-user access with HTTP 403."""
    if not resource_owner_id or user.user_id != resource_owner_id:
        raise APIError(403, "FORBIDDEN", "You do not have permission to access this resource.")
