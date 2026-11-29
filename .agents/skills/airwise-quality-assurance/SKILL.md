---
name: airwise-quality-assurance
description: Plans and performs AIRWISE unit, integration, E2E, browser, accessibility, visual, performance and adversarial security verification.
---

# AIRWISE Quality Assurance Skill

## When to use
Use after feature implementation, before integration, for release review and when validating agent-generated code.

## Procedure
1. Convert acceptance criteria into test IDs.
2. Inspect current test tooling and commands.
3. Add/repair tests before or alongside feature code.
4. Run lint, type checks, unit, integration and build.
5. Browser-test actual user paths, including negative cases.
6. Inspect console and network requests.
7. Capture desktop/mobile screenshots and compare with visual requirements.
8. Run automated and manual accessibility checks.
9. Verify two-user data isolation and negative auth cases.
10. Review diff for weakened assertions, unrelated edits and secrets.
11. Record exact evidence and unresolved defects.

## Constraints
Do not approve based solely on unit tests or a successful build. The implementer cannot be the only verifier. Never mark untested behaviour verified.

## References
Read `11_ACCESSIBILITY_WCAG_22.md`, `12_QA_TEST_STRATEGY_AND_TEST_MATRIX.md` and `15_IMPLEMENTATION_PLAN_AND_DEFINITION_OF_DONE.md`.

## Six-criteria quality gate
Evaluate each release candidate across Code Quality, Security, Efficiency, Testing, Accessibility and Problem Statement Alignment. Map the acceptance criteria to requirement IDs and test IDs; test the integrated commit; include negative, cross-user, keyboard, assistive technology, responsive, stale/missing-data and outage cases. Record evidence and scores in `22_ENGINEERING_REVIEW_SCORECARD.md`. Do not average away a failure.

## Blocker handling
Follow `21_AUTONOMOUS_BLOCKER_RECOVERY_PROTOCOL.md`. After two materially different unsuccessful diagnostic/fix attempts, change strategy or escalate to an independent verifier. Keep unrelated work moving. Never mark an external integration verified from mocks alone.
