---
name: airwise-product-discovery
description: Extracts AIRWISE product requirements, personas, departments, journeys and acceptance criteria from the repository and project documents before implementation.
---

# AIRWISE Product Discovery Skill

## When to use
Use for project onboarding, requirements audits, persona discovery, product scope changes and user-journey design.

## Procedure
1. Inventory source documents and identify authoritative/current copies.
2. Extract exact persona/department labels and preserve their source terminology.
3. Build a requirement traceability matrix with source file/page/section.
4. Classify facts, requirements, proposals, assumptions and unknowns.
5. Map user jobs to journeys, screens, API capabilities and tests.
6. Identify missing capabilities and unresolved conflicts; do not invent answers.
7. Prioritise by user harm/value, frequency, urgency, data availability, implementation cost and risk.
8. Update product audit and execution tracker.

## Deliverables
- Persona matrix.
- Route/feature inventory.
- Journey maps.
- Requirements traceability matrix.
- Prioritised backlog.
- Risks and open decisions.

## References
Read `01_PRODUCT_STRATEGY_PRD.md`, `02_PERSONAS_AND_JOURNEYS.md` and `00_PROJECT_CONTEXT_AND_TRUTH_RULES.md`.

## Six-criteria and alignment responsibility

Problem Statement Alignment is your primary gate. Preserve exact source references, distinguish source fact from proposal/assumption, assign stable requirement IDs, map each requirement to a persona/job/journey/outcome/acceptance/test and report every unmapped requirement. Also flag implications for Code Quality, Security, Efficiency, Testing and Accessibility. Do not invent a persona or feature to fill a source gap.

Use `20_PROBLEM_STATEMENT_ALIGNMENT_AND_TRACEABILITY.md` and populate `24_REQUIREMENT_TRACEABILITY_MATRIX_TEMPLATE.md` (as `docs/REQUIREMENT_TRACEABILITY_MATRIX.md`). Follow `21_AUTONOMOUS_BLOCKER_RECOVERY_PROTOCOL.md` for unavailable/ambiguous sources.
