---
trigger: always_on
description: AIRWISE engineering, source-of-truth, Git safety and verification invariants.
---

# AIRWISE Engineering and Verification Constraints

- Inspect the actual installed versions and repo conventions before choosing packages or APIs.
- Do not introduce dependencies without a documented need and maintenance/security assessment.
- Preserve existing Git changes and unpushed work.
- Do not invent env names, routes, schemas or endpoint contracts.
- Keep API calls centralized and typed; bound timeouts, retries and payload sizes.
- Verify visual work in a real browser with screenshots and console/network inspection.
- Unit tests alone are insufficient for browser, auth, RLS, map and layout behaviour.
- Maintain requirement-to-test traceability and the execution status file.
- Mark work VERIFIED_DONE only with test/evidence references.

- Evaluate every material change against Code Quality, Security, Efficiency, Testing, Accessibility and Problem Statement Alignment as independent gates.
- Every task must map to source requirement IDs, observable acceptance criteria and evidence.
- No-deadlock rule: isolate blockers, stop repeated blind retries, continue independent tasks and record exact next action.
- Do not treat mocked integration, screenshots alone, unit tests alone or a successful build as proof of full behaviour.
- Complete the six-criteria scorecard at every milestone and on the final integrated commit.
