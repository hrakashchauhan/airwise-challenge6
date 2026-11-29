---
name: airwise-release-engineering
description: Prepares AIRWISE environment configuration, deployment, migration safety, rollback and post-deployment verification.
---

# AIRWISE Release Engineering Skill

## When to use
Use for Render or other deployment configuration, environment audits, production releases, migrations and rollback planning.

## Procedure
1. Verify current branch, commit, service, build/start commands and deployment target.
2. Build an actual env-variable inventory from source code.
3. Separate public build-time variables from server-only secrets.
4. Validate Supabase/Auth/CORS/provider settings without printing values.
5. Check migration history and target schema before proposing DB changes.
6. Prepare backup and rollback plan.
7. Present release checklist and obtain approval for production changes.
8. Deploy only after authorized approval.
9. Verify deployed commit, health, route schema, login and critical user journeys.
10. Update release report and execution tracker.

## Constraints
No production deployment, production migration, destructive data changes or credential rotation without explicit owner approval. Do not assume Vite env changes apply without rebuilding.

## References
Read `14_DEPLOYMENT_ENVIRONMENT_AND_SECRETS.md`, `16_EXTERNAL_CONFIGURATION_CHECKLIST.md` and `15_IMPLEMENTATION_PLAN_AND_DEFINITION_OF_DONE.md`.

## Six-criteria release responsibility

The release engineer verifies all six independent criteria on the exact candidate commit. Require a traceability matrix for mandatory requirements, a security review, performance evidence, automated and manual test evidence, WCAG 2.2 AA critical-flow evidence and a code-quality diff/build review. No averaged score overrides a hard blocker. Follow the blocker protocol and keep non-production work moving while production approval/configuration is pending.
