# Decision Log — Drone Operations Coordinator AI Agent

Version: 1.0
Date: 2026-02-10

## Purpose and Scope
This document captures key assumptions, trade-offs, and the interpretation of "urgent reassignments" made while building the Drone Operations Coordinator Agent. The goal is to provide reviewers with the rationale for design decisions and the practical constraints considered.

## Key Assumptions
- CSV schema: the repository uses three primary tables: `Pilot Roster`, `Drone Fleet`, and `Project Assignments`. Column header names and a tolerant reader are implemented to accept minor aliasing between exports and sheets.
- Dates: input values can be ISO strings, common localized formats (`dd-mm-yyyy`, `mm/dd/yyyy`) or Excel-style serials. The system falls back to today's date for ambiguous values.
- Priority semantics: projects use priorities such as `Urgent`, `High`, `Medium`, `Low`. `Urgent` and `High` are considered eligible for forced reallocation.
- Google Sheets usage: the Sheet serves as the canonical source in production; CSVs are the local development fallback.

## Core Trade-offs
- CLI vs Web UI: The core coordinator logic is implementation-first and testable via CLI; a web UI (Gradio) is added for demonstration and hosting convenience. Gradio was chosen for rapid iteration and Hugging Face deployment.
- CSV vs Database: CSV is simple and reproducible for tests and demos. For production, a relational DB (Postgres) with transactional guarantees is recommended for concurrency and audit history.
- Greedy reallocation vs Optimized scheduling: The urgent reassignment algorithm uses a practical greedy policy (release lower-priority resources and try assignment). This is fast and explainable but may be suboptimal compared with a full scheduling solver.
- Drive/Sheets scopes: to support opening spreadsheets by title across environments, the service account is granted Sheets and Drive scopes. This is pragmatic for demos but production setups should restrict access and use least-privilege sharing.

## Urgent Reassignment — Interpretation & Safety
- Definition: "Urgent reassignment" means the agent may preempt existing active assignments of *lower-priority* projects to satisfy an `Urgent` or `High` priority project where no free resources are available.
- Process:
  1. Attempt a normal assignment (do not preempt).
  2. If normal assignment fails and the target project's priority >= `High`, consider active projects ordered by ascending priority and age.
  3. For candidate donor projects, validate that freeing their pilot and drone will not create a critical safety violation (e.g., leaving an active mission with no operator). If a donor is acceptable, mark donor project `Open`, clear its pilot/drone, and retry assignment.
  4. Persist changes immediately to the backing store and surface a human-readable audit message.
- Safety considerations & rollback: current implementation performs direct updates and thus should be used with caution. For production, implement transactional rollback or a two-phase commit: (1) reserve resources for urgent job, (2) notify stakeholders, (3) commit resource transfer.

## Error Handling & Validation
- Validation: the coordinator validates skill/certification requirements and location/capability matches prior to assignment and flags conflicts.
- Fail-safe mode: when Sheets access fails (invalid credentials or insufficient scopes), the app falls back to reading/writing local CSV files to avoid blocking operations.

## What we'd do with more time
- Replace CSV with a transactional DB and add optimistic locking for assignments and reassignments.
- Add a scheduling/optimization layer (ILP or heuristic) to evaluate multiple donor candidates and choose minimal-impact preemptions.
- Add role-based access control and confirmations for forced reassignments (e.g., require manager approval).
- Add full audit logs, notification hooks (email/SMS), and an audit UI showing historical changes and a rollback button.

## Deployment notes
- For demo hosting (Hugging Face Spaces): include `USE_GOOGLE_SHEETS=true` and `GOOGLE_SERVICE_ACCOUNT_JSON` as secrets. Share the target sheet with the service account email.

## Short outcomes
- The current implementation meets the functional requirements for roster management, assignment, inventory, conflict detection, and urgent reassignments with pragmatic choices for safety and simplicity. The Decision Log documents the constraints and planned improvements.
# Decision Log (Updated)

## Key assumptions

1. Source sheets use compact/truncated headers exactly like the screenshots.
2. Placeholder date cells may appear as `########` in exports.
3. Skill/cert/capability fields may be comma-separated strings.

## Trade-offs

- Chose a **schema-normalization layer in coordinator** to map varying sheet headers into canonical internal fields.
- Kept the core deterministic/rule-based for reliability in coordination workflows.

## Urgent reassignment interpretation

For urgent/high-priority projects:
1. Try normal assignment first.
2. If not feasible, preempt a lower-priority active project.
3. Free pilot+drone, move them to urgent project, reopen displaced project.

## With more time

- Preserve original input sheet column layout on write-back while still using canonical internals.
- Add richer natural language command parsing and recommendations.
