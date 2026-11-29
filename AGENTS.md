# AIRWISE — Codex Repository Rules

## Mission
Build an India-first, evidence-grounded air-quality decision assistant. Help people make feasible daily decisions; do not claim an app alone solves structural pollution.

## Start here
1. For Challenge 6, read docs 28–29 first; for general development, read `START_HERE_CODEX.md` and `docs/18_GAP_AUDIT_AND_CORRECTIONS.md`.
2. Read `GOALS.md`, `PLANS.md`, then only the docs relevant to your assigned task.
3. Use `docs/20_MODULE_IMPLEMENTATION_PLAN.md` for module order and ownership.
4. Use `PROJECT_CONTEXT_AND_DECISION_REGISTER.md` as the consolidated decision/context reference; read only the relevant sections for the assigned task instead of loading it in full by default. For Challenge 6, `contracts/openapi.yaml` is the sole canonical interface; `contracts/API_CONTRACT_V1.md` explains the freeze rule. Use the isolated-worktree protocol and prompts under `prompts/`. For identity, history and RLS, follow `docs/24_ACCOUNT_IDENTITY_PROFILE_HISTORY_AND_PRIVACY.md` and its SQL schema. For hosting, consult `docs/25_FREE_TIER_STACK_DEPLOYMENT_AND_OPERATIONS.md`; for logs/backups, consult `docs/26_LOGGING_MONITORING_BACKUP_AND_RECOVERY.md`.
5. Use `harness/DECISIONS.md` as the current decision log. If documents conflict, use the newest dedicated document and record an explicit decision; never silently choose the easiest interpretation.

## Non-negotiable rules
- Never invent data, APIs, schemas, credentials, research findings, interviews, tests or institutional endorsements.
- Keep observations, forecasts, model estimates and demo fixtures separate in code and UI.
- Every displayed environmental value must carry source, station/model, timestamp, unit, averaging period where known, data type and quality/freshness state.
- Do not calculate Indian AQI unless the full official methodology and edge cases are implemented and regression-tested. Prefer provider-reported AQI.
- CAMS/Open-Meteo forecasts are model outputs, not station observations or CPCB AQI. Do not imply street-level precision from coarse grids.
- No personal dose, disease-risk score, diagnosis, treatment or medication advice.
- LLM may explain validated data and approved rules only. Deterministic rules select recommendations.
- Indoor advice must be conditional; never blindly tell everyone to close or open windows.
- Separate personal exposure, local pollutant emissions and greenhouse-gas impact.
- No route-exposure ranking without validated route-level data.
- Demo content must say `DEMO — NOT LIVE DATA`.
- Minimize personal/health/location data; no secrets or sensitive data in frontend, logs or Git.
- Guest mode must remain usable without an account. Auth must use the selected managed provider; never invent password storage.
- Every user-owned table must have RLS and cross-account isolation tests. Derive owner IDs from verified Auth identity, never request bodies.
- User history, security audit events, operational logs and source-ingestion logs are different data classes. Never mix them.
- Account export/deletion, session cleanup, consent withdrawal and backup/retention behaviour are part of product acceptance, not optional polish.
- Do not bypass provider terms, authentication or rate limits. External paid actions/deployment require user approval.

## Engineering
- Prefer a modular monolith and smallest complete vertical slice. No premature microservices, queues, vector DB, Kubernetes or agent runtime.
- Validate external payloads; use bounded timeouts/retries; preserve provenance; store timestamps in UTC.
- Add tests for missing, stale, invalid, suspect and mixed-type data.
- WCAG 2.2 AA target: keyboard, screen reader, contrast, non-colour status, zoom and reduced motion.
- Never claim a test passed unless it ran and output was observed.

## Challenge 6 two-window execution override
- For the time-boxed competition build, follow `docs/28_COMPETITION_CHALLENGE6_SIX_HOUR_SPRINT.md` and `docs/29_TWO_WINDOW_CLI_EXECUTION_PROTOCOL.md` before the broader multi-week roadmap.
- Antigravity CLI owns `backend/**` in `work/backend`; Codex CLI owns `frontend/**` in `work/frontend`; coordinator owns `supabase/**` migrations and all shared/root files. Use separate Git worktrees; never run both writable agents against the same checkout.
- `contracts/openapi.yaml` is frozen and coordinator-owned. No agent edits it without coordinator approval. Root config, README, `.env.example`, deployment configuration and branch merges are coordinator-owned.
- If separate worktrees are unavailable, do not attempt unsafe simultaneous writes; work backend then frontend sequentially.
- The challenge app source repository must not contain planning ZIPs, legacy ZIPs, `.env`, node_modules, `.venv`, caches, videos, datasets or the full mockup boards. The planning pack remains outside the public app repo.

## Agents and skills
- Codex subagents are optional and depend on the active Codex client/session. Agent role files are task briefs, not automatically running workers.
- General multi-week roadmap only: Wave 1 may use at most 3 roles (research, backend, frontend). **Challenge 6 override: use exactly the two requested CLI worktrees (Antigravity backend + Codex frontend); do not spawn research/AI/QA subagents.** QA is a coordinator-owned post-merge checklist.
- Respect file ownership in `agents/roles/`. Coordinator owns shared contracts, root files and integration.
- Read only the relevant skill in `.agents/skills/<name>/SKILL.md`; do not load all skills for every task.
- Codex subagents are not the same as OpenAI Responses API multi-agent orchestration. Do not implement a multi-agent runtime in AIRWISE MVP.

## Workflow
Inspect -> plan -> implement one module -> test -> review -> update `harness/` logs. Retry a root-cause fix at most three focused times. If blocked by API access, keep a documented disabled adapter and demo fallback.

