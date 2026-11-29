---
name: airwise-frontend-engineering
description: Implements and reviews AIRWISE frontend architecture, routing, state, API client integration, responsive components, forms and browser behaviour.
---

# AIRWISE Frontend Engineering Skill

## When to use
Use for frontend implementation, refactoring, routing, component architecture, API/auth integration and performance work.

## Procedure
1. Inspect actual framework, dependencies, router, state, styles and tests.
2. Respect existing stack and patterns unless justified otherwise.
3. Establish/consume semantic design tokens.
4. Keep presentation, domain logic, server state, auth state and API communication separated.
5. Implement robust loading/error/empty/stale/offline behaviour.
6. Handle request cancellation, stale responses and duplicate submissions.
7. Ensure route guards are UX only; backend authorization remains mandatory.
8. Verify keyboard and responsive behaviour.
9. Run actual lint/typecheck/test/build commands discovered from manifests.
10. Browser-test primary flows and inspect console/network.

## Constraints
Never put secrets in client bundle or `VITE_*`. Treat Vite-prefixed env as public and build-time. Do not create fake success states or demo fallback in production.

## References
Read `06_FRONTEND_ENGINEERING_STANDARD.md`, `04_DESIGN_TOKENS_AND_COMPONENT_SPEC.md`, `05_INFORMATION_ARCHITECTURE_AND_PAGE_SPECS.md` and `12_QA_TEST_STRATEGY_AND_TEST_MATRIX.md`.

## Six-criteria implementation responsibility

For every frontend change, record effects on Code Quality, Security, Efficiency, Testing, Accessibility and Problem Statement Alignment. Use typed contracts, safe state boundaries, performance measurements, requirement-linked tests, WCAG 2.2 AA checks and traceable user outcomes. A decorative or dead control fails both functional quality and alignment. Read `19_SIX_QUALITY_CRITERIA_AND_RELEASE_GATES.md` and follow `21_AUTONOMOUS_BLOCKER_RECOVERY_PROTOCOL.md`.
