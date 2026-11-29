---
trigger: always_on
description: Security and data-integrity invariants for all AIRWISE development.
---

# AIRWISE Security Invariants

- Browser input is untrusted. Authenticate and authorize on the server and database.
- Derive account identity only from a verified JWT or trusted server-side session.
- Never trust body/query/route `user_id` as identity proof.
- Never expose Supabase secret/service-role keys or any privileged provider secret to the browser.
- Do not log credentials, bearer tokens, refresh tokens, OAuth codes or secret values.
- Do not claim RLS is correct until tested with at least two users.
- Fail closed when authentication/authorization cannot be verified.
- Never represent missing data as zero or fallback demo as live.
- Do not run destructive production operations without explicit owner approval.

## Six-criteria security gate

Security is an independent hard gate in the six-criteria model. Every change must also be considered for code quality, efficiency, testing depth, accessibility impact and problem-statement alignment. Never bypass a security invariant to unblock a demo or to improve visual completion. Record threat/test evidence and residual risk in `22_ENGINEERING_REVIEW_SCORECARD.md`.
