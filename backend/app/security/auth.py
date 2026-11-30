"""Server-side Clerk & Supabase JWT verification, Svix webhook validation, and ownership guards."""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time
from dataclasses import dataclass, field

import jwt
from fastapi import Request
from jwt import PyJWKClient, PyJWKClientConnectionError

from app.config import Settings, get_settings
from app.errors import APIError


@dataclass(frozen=True)
class AuthUser:
    """Verified user identity derived strictly from a signed JWT `sub` claim (TEXT safe)."""

    user_id: str
    role: str = "authenticated"
    auth_provider: str = field(default="clerk", compare=False)


@dataclass(frozen=True)
class AuthenticatedSession:
    """Verified user identity paired with the original Bearer JWT for PostgreSQL/Supabase RLS."""

    user: AuthUser
    access_token: str

    def __repr__(self) -> str:
        return f"AuthenticatedSession(user={self.user!r}, access_token='[REDACTED]')"


class SupabaseJWTVerifier:
    """Dual-issuer RS256/ES256 verifier supporting Clerk (v7 default) and legacy Supabase JWTs."""

    def __init__(self, settings: Settings, *, jwk_client: PyJWKClient | None = None) -> None:
        self._settings = settings
        self._injected_jwk_client = jwk_client
        self._clerk_jwk_client: PyJWKClient | None = None
        self._supabase_jwk_client: PyJWKClient | None = None

    def _supabase_issuer(self) -> str:
        if self._settings.supabase_jwt_issuer and self._settings.supabase_jwt_issuer.strip():
            return self._settings.supabase_jwt_issuer.strip().rstrip("/")
        base = (self._settings.supabase_url or "").strip().rstrip("/")
        return f"{base}/auth/v1" if base else ""

    def _has_legacy_supabase_auth(self) -> bool:
        return bool((self._settings.supabase_jwks_url or "").strip() and self._supabase_issuer())

    def _get_clerk_client(self) -> PyJWKClient:
        if self._injected_jwk_client is not None:
            return self._injected_jwk_client
        if self._clerk_jwk_client is None:
            jwks_url = self._settings.resolved_clerk_jwks_url()
            if not jwks_url:
                raise APIError(503, "AUTH_NOT_CONFIGURED", "Clerk JWKS URL is not configured.")
            self._clerk_jwk_client = PyJWKClient(jwks_url)
        return self._clerk_jwk_client

    def _get_supabase_client(self) -> PyJWKClient:
        if self._injected_jwk_client is not None:
            return self._injected_jwk_client
        if self._supabase_jwk_client is None:
            jwks_url = (self._settings.supabase_jwks_url or "").strip()
            if not jwks_url:
                raise APIError(503, "AUTH_NOT_CONFIGURED", "Authentication JWKS URL is not configured.")
            self._supabase_jwk_client = PyJWKClient(jwks_url)
        return self._supabase_jwk_client

    def verify_bearer_session(self, authorization_header: str | None) -> AuthenticatedSession:
        """Validate Bearer JWT strictly via JWKS + issuer/exp/sub and fail closed when unconfigured."""
        if not self._settings.is_auth_configured():
            raise APIError(503, "AUTH_NOT_CONFIGURED", "Authentication is not enabled on this server.")

        if not authorization_header or not authorization_header.startswith("Bearer "):
            raise APIError(401, "AUTH_REQUIRED", "Valid Bearer token is required.")

        token = authorization_header[len("Bearer ") :].strip()
        if not token:
            raise APIError(401, "AUTH_REQUIRED", "Valid Bearer token is required.")

        # Inspect unverified issuer ONLY to route to matching configured JWKS verifier;
        # cryptographic signature verification below rejects any spoofed issuer.
        unverified_iss = ""
        try:
            unverified_claims = jwt.decode(
                token,
                options={"verify_signature": False, "verify_exp": False, "verify_nbf": False, "verify_aud": False},
            )
            if isinstance(unverified_claims, dict):
                unverified_iss = str(unverified_claims.get("iss") or "").strip().rstrip("/")
        except jwt.PyJWTError as exc:
            raise APIError(401, "AUTH_INVALID", "Authentication token format is invalid.") from exc

        clerk_iss = self._settings.resolved_clerk_issuer()
        sb_iss = self._supabase_issuer()

        use_clerk = False
        if self._settings.is_clerk_configured() and unverified_iss == clerk_iss:
            use_clerk = True
        elif self._has_legacy_supabase_auth() and unverified_iss == sb_iss:
            use_clerk = False
        elif self._settings.is_clerk_configured() and not self._has_legacy_supabase_auth():
            use_clerk = True
        elif self._has_legacy_supabase_auth():
            use_clerk = False
        else:
            raise APIError(401, "AUTH_INVALID", "Token issuer is not trusted on this server.")

        try:
            if use_clerk:
                signing_key = self._get_clerk_client().get_signing_key_from_jwt(token)
                claims = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256", "ES256"],
                    issuer=clerk_iss,
                    leeway=5,
                    options={"require": ["sub", "exp", "iss"], "verify_aud": False},
                )
                allowed_azp = self._settings.parsed_clerk_authorized_parties()
                if allowed_azp:
                    azp = str(claims.get("azp") or "").strip()
                    if azp not in allowed_azp:
                        raise APIError(401, "AUTH_INVALID", "Token authorized party (azp) is not allowed.")
                provider_label = "clerk"
            else:
                signing_key = self._get_supabase_client().get_signing_key_from_jwt(token)
                claims = jwt.decode(
                    token,
                    signing_key.key,
                    algorithms=["RS256", "ES256"],
                    audience="authenticated",
                    issuer=sb_iss,
                    leeway=5,
                    options={"require": ["sub", "exp", "iss"]},
                )
                provider_label = "supabase"
        except APIError:
            raise
        except PyJWKClientConnectionError as exc:
            raise APIError(
                503,
                "AUTH_PROVIDER_UNAVAILABLE",
                "Authentication signing keys could not be reached.",
            ) from exc
        except jwt.PyJWTError as exc:
            raise APIError(401, "AUTH_INVALID", "Authentication token is invalid or expired.") from exc

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise APIError(401, "AUTH_INVALID", "Authentication token missing subject.")

        # The verified JWT is forwarded unchanged to Supabase PostgREST. Its
        # `role` claim selects the database role, so accepting `service_role`
        # (or silently defaulting a missing claim) would bypass RLS or make
        # Clerk-backed persistence depend on an implicit provider default.
        role = claims.get("role")
        if role != "authenticated":
            raise APIError(
                401,
                "AUTH_INVALID",
                "Authentication token must carry the authenticated database role.",
            )

        return AuthenticatedSession(
            user=AuthUser(user_id=subject.strip(), role=role, auth_provider=provider_label),
            access_token=token,
        )

    def verify_bearer_token(self, authorization_header: str | None) -> AuthUser:
        """Validate Bearer JWT strictly; never trust client-supplied user IDs."""
        return self.verify_bearer_session(authorization_header).user


JWTVerifier = SupabaseJWTVerifier


def verify_clerk_webhook_signature(
    raw_body: bytes,
    *,
    svix_id: str | None,
    svix_timestamp: str | None,
    svix_signature: str | None,
    signing_secret: str,
    tolerance_seconds: int = 300,
) -> None:
    """Verify Clerk Svix webhook HMAC-SHA256 signature and timestamp replay window."""
    if not (svix_id and svix_timestamp and svix_signature):
        raise APIError(401, "WEBHOOK_INVALID_SIGNATURE", "Missing required Svix webhook signature headers.")
    if not signing_secret:
        raise APIError(503, "WEBHOOK_NOT_CONFIGURED", "Clerk webhook signing secret is not configured.")

    try:
        ts_val = int(svix_timestamp.strip())
    except ValueError as exc:
        raise APIError(401, "WEBHOOK_INVALID_SIGNATURE", "Invalid Svix webhook timestamp header.") from exc

    now_sec = int(time.time())
    if abs(now_sec - ts_val) > tolerance_seconds:
        raise APIError(401, "WEBHOOK_INVALID_SIGNATURE", "Webhook timestamp outside allowed tolerance window.")

    secret_body = signing_secret.strip()
    if secret_body.startswith("whsec_"):
        secret_body = secret_body[len("whsec_") :]
    try:
        secret_bytes = base64.b64decode(secret_body, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise APIError(500, "WEBHOOK_CONFIG_INVALID", "Invalid Svix webhook signing secret encoding.") from exc

    signed_payload = f"{svix_id.strip()}.{svix_timestamp.strip()}.".encode("utf-8") + raw_body
    expected_sig = base64.b64encode(hmac.new(secret_bytes, signed_payload, hashlib.sha256).digest()).decode("utf-8")

    matched = False
    for token in svix_signature.split():
        parts = token.strip().split(",", 1)
        if len(parts) != 2:
            continue
        version, provided_sig = parts
        if version == "v1" and hmac.compare_digest(expected_sig, provided_sig):
            matched = True
            break

    if not matched:
        raise APIError(401, "WEBHOOK_INVALID_SIGNATURE", "Webhook signature verification failed.")


def _get_verifier_from_request(request: Request) -> SupabaseJWTVerifier:
    verifier = getattr(request.app.state, "jwt_verifier", None)
    if verifier is not None:
        return verifier
    settings = getattr(request.app.state, "settings", None) or get_settings()
    return SupabaseJWTVerifier(settings)


def require_authenticated_session(request: Request) -> AuthenticatedSession:
    """FastAPI dependency enforcing verified Clerk or Supabase Bearer authentication."""
    verifier = _get_verifier_from_request(request)
    return verifier.verify_bearer_session(request.headers.get("Authorization"))


def optional_authenticated_session(request: Request) -> AuthenticatedSession | None:
    """Verify Bearer token when provided on guest-first routes; return None for anonymous requests."""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    settings = getattr(request.app.state, "settings", None) or get_settings()
    if not settings.is_auth_configured():
        return None
    verifier = _get_verifier_from_request(request)
    return verifier.verify_bearer_session(auth_header)


def assert_resource_owner(user: AuthUser, resource_owner_id: str) -> None:
    """Enforce strict tenant ownership; reject cross-user access with HTTP 403."""
    if not resource_owner_id or user.user_id != resource_owner_id:
        raise APIError(403, "FORBIDDEN", "You do not have permission to access this resource.")
