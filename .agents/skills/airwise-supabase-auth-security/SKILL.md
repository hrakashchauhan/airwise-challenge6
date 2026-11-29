---
name: airwise-supabase-auth-security
description: Implements and audits AIRWISE Supabase Auth, Google OAuth, email recovery, JWT verification, RLS, ownership and session security.
---

# AIRWISE Supabase Auth and Security Skill

## When to use
Use for registration, login, OAuth, sessions, password recovery, JWT validation, authorization, RLS, security review and secret handling.

## Procedure
1. Inspect current Supabase SDK, auth flow, backend token validation and database access method.
2. Preserve Supabase Auth unless an approved identity migration exists.
3. Implement provider-supported Google/email flows.
4. Verify exact callback and allow-listed redirect URLs from current dashboard/docs.
5. Validate backend JWT signature, issuer, expiry, accepted audience/claims and JWKS rotation.
6. Derive identity from trusted claims only.
7. Inspect grants and RLS for every user-owned table.
8. Determine whether backend uses Data API with caller JWT or direct Postgres; implement authorization context safely for the chosen method.
9. Test at least two users and adversarial IDs.
10. Redact logs and verify no privileged secret appears in frontend artifacts.

## Constraints
Do not switch to Clerk casually. Do not expose secret/service-role keys. Do not trust frontend route protection. Never print secrets or ask for them in chat. Do not run production migrations without approval.

## References
Read `07_AUTH_AND_GOOGLE_OAUTH_SPEC.md` and `08_SECURITY_THREAT_MODEL.md`.

## Six-criteria security responsibility

Security is a hard independent gate. Ensure code quality through explicit auth boundaries and typed claims; efficiency through bounded auth/network work; testing through negative JWT, OAuth and two-user/RLS tests; accessibility through usable keyboard and assistive-technology auth flows; alignment through minimal, justified identity/profile collection. Never bypass security to unblock a UI demo. Record evidence and residual risk in the engineering scorecard.
