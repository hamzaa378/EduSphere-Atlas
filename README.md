# EduSphere Atlas

**An independent full-stack learning management system (LMS) side project.**

Atlas is an expanded successor to [EduSphere Web](https://github.com/SA6196/EduSphere_Web), designed as a university-oriented learning management platform. It is a personal software engineering project, not a course submission or an officially deployed university system.

## What it includes

- Student, instructor and administrator workspaces with role-scoped access.
- Course registration, schedules, course materials, assignments, quiz authoring, auto/manual grading, attendance, gradebook and academic records.
- Institutional extensions: grade publication approvals and semester locks, text-based official group submissions, curriculum policy revisions, certification snapshots, attendance intervention cases, outcome snapshots and research milestones with PDF evidence.
- Oracle-backed transactions, constraints, PL/SQL procedures and triggers; Django REST APIs; Vue 3 / Vite frontend; optional Docker coding judge.

## Architecture

```mermaid
flowchart LR
  Browser[Vue 3 / Vite] -->|REST / JWT| API[Django REST Framework]
  API -->|pyodbc / EDUSPHERE_APP| DB[(Oracle 21c XE: 76 tables)]
  API -. optional .-> Judge[Docker coding judge]
```

## Get started

See [Installation](docs/INSTALLATION.md) for a complete clean Oracle installation and local development setup. There are no historical database migration runners in this repository. `Database/install.sql` builds the complete schema in a new empty owner; `Database/verify.sql` checks it separately. **Never run the installer on an existing database.**

```text
Backend/          Django REST application, tests, optional coding judge
Frontend/         Vue application and source tests
Database/         Fresh install, read-only verification, first-admin utility
scripts/          Offline test runners
.github/          Source-check CI workflow
docs/            Setup and release scope
```

## Release status

**v1.0.0-preview.7** — [Consolidated Preview 7](docs/PREVIEW_7_CONSOLIDATED.md). Cumulative 7A–7E application source, with native starter acceptance tooling. Protected Windows baseline: Preview 6. Windows compilation and live acceptance pending. Deploy matching frontend/backend together.

**v1.0.0-preview.7e** — [Academic analytics and private practice history](docs/PREVIEW_7E.md). Recorded programming outcomes, assessment follow-up filters and valid-score reporting. Protected Windows baseline: Preview 6. Preview 7 native acceptance pending; matching frontend/backend required.

**v1.0.0-preview.7d** — [Course-wide discussion discovery and learning-path integrity](docs/PREVIEW_7D.md). Server-filtered discussion search, bounded learning-path coverage and prerequisite safeguards. Protected Windows baseline: Preview 6; Preview 7 native acceptance pending.

**v1.0.0-preview.7b** — [Conflict-safe quiz grading and release reconciliation](docs/PREVIEW_7B.md). Protected Windows baseline: Preview 6. Matching frontend/backend required for the new revision precondition. Native concurrency and browser acceptance pending.

**v1.0.0-preview.7a** — [Quiz write and grading concurrency hardening](docs/PREVIEW_7A.md). Protected Windows baseline: Preview 6 (build and native preflight passed; user-reported sign-in and navigation smoke test). No schema changes. Native Preview 7A integration tests remain pending.

**v1.0.0-preview.6** — [Consolidated source candidate](docs/PREVIEW_6_CONSOLIDATED.md), including [cross-module LMS integration](docs/PREVIEW_6E.md) and targeted replacement security hardening. The original 6D archive was unavailable; full 6D scope is not certified. Previous milestone: [Progressive course workspace loading](docs/PREVIEW_6C.md), following [Batched student planning queries](docs/PREVIEW_6B.md), following [API transport reliability](docs/PREVIEW_6A.md). Protected baseline: Preview 5 consolidated — [Windows verification and release boundaries](docs/PREVIEW_5_CONSOLIDATED.md). [UI, accessibility and performance consolidation](docs/PREVIEW_5D.md), based on [Preview 5C](docs/PREVIEW_5C.md). Project repository: [hamzaa378/EduSphere-Atlas](https://github.com/hamzaa378/EduSphere-Atlas). No database migration is required from preview.1 or preview.2. Preview based on Phase 75 HF1. The 76-table schema was structurally verified on the development database after native recovery; the consolidated *empty-schema installation* is a new distribution and still requires native Oracle execution. Live write workflows, browser acceptance, concurrency, judge isolation, and production deployment are not certified. See [release scope](docs/RELEASE_SCOPE.md), [security](SECURITY.md), and [HF2 verification](docs/PACKAGE_VERIFICATION.md#hf2-github-source-consolidation).

## License

No license is granted by this package. Confirm ownership and contributor permissions and select a license before public redistribution. Do not commit credentials or generated administrator SQL.
