---
trigger: always_on
description: AIRWISE product, design-system and UX quality constraints.
---

# AIRWISE Product and Design Constraints

- Design for user jobs, not generic dashboard conventions.
- Prioritise daily decision usefulness and data provenance.
- Use Apple HIG as a quality reference; create a distinct AIRWISE identity. Do not copy Apple branding/assets/UI.
- Remove unjustified visual elements. Avoid excessive gradients, glassmorphism, card grids, decorative animation and clutter.
- Keep labels plain, concise and consistent.
- Every primary control must have a real action, state and feedback.
- Provide loading, empty, error, stale, unavailable and permission-denied states.
- Do not expose AI chatbot-first UX or manipulative engagement mechanics.
- Target WCAG 2.2 AA and verify at mobile, tablet and desktop widths.

## Six-criteria product alignment

Every design decision must satisfy Problem Statement Alignment and be reviewed for Code Quality, Security, Efficiency, Testing and Accessibility. Do not ship a screen or control without a user outcome or necessary engineering rationale. Ensure every critical journey is keyboard- and screen-reader-usable, responsive and testable. Use `20_PROBLEM_STATEMENT_ALIGNMENT_AND_TRACEABILITY.md` and `19_SIX_QUALITY_CRITERIA_AND_RELEASE_GATES.md` as governing standards.
