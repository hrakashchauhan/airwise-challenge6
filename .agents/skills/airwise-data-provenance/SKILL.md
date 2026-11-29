---
name: airwise-data-provenance
description: Builds and audits AIRWISE air-quality provider adapters, AQI semantics, pollutant normalization, freshness, forecasts and data provenance.
---

# AIRWISE Air-Quality Data Reliability Skill

## When to use
Use for provider integrations, AQI calculations, forecasts, source status, caching, missing data and recommendation logic.

## Procedure
1. Verify provider's current primary documentation, API contract, access, terms and geographic coverage.
2. Identify data class: observation, forecast, historical observation, derived, estimate, demo or unknown.
3. Preserve source ID, timestamps, station/location, unit, averaging period and AQI methodology when available.
4. Implement source-specific adapters and freshness policies.
5. Keep source timestamp distinct from retrieval timestamp.
6. Distinguish null/missing from zero.
7. Never relabel a model forecast as a station observation.
8. Validate conversions and AQI algorithms against official methodology and test vectors.
9. Expose data limitations in backend contract and frontend microcopy.
10. Create deterministic, evidence-backed recommendations only where data supports them.

## Constraints
No synthetic values in live mode. No silent source substitution. No incompatible AQI comparisons. No medical guarantees.

## References
Read `10_AIR_QUALITY_DATA_PROVENANCE_AND_AQI_SEMANTICS.md` and `09_API_BACKEND_CONTRACT_GUIDE.md`.

## Six-criteria data responsibility

- Code Quality: adapters, units and transformations remain modular and testable.
- Security: provider credentials server-only; validate external payloads and restrict outbound destinations.
- Efficiency: bound timeouts, retries, concurrency and cache growth; preserve cache freshness/tenant isolation.
- Testing: use source-specific contract fixtures, calculation test vectors and live tests where configured.
- Accessibility: expose source, units, freshness, uncertainty and missing-data semantics in understandable text as well as visual cues.
- Problem alignment: integrate only sources/capabilities that support documented use cases and coverage needs.

Follow the six quality gates and blocker protocol. A provider fixture is not evidence of live provider availability.
