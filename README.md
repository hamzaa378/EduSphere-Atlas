# EduSphere Atlas

**An independent full-stack academic management side project.**

Atlas is an expanded successor to [EduSphere Web](https://github.com/SA6196/EduSphere_Web), designed as a university-oriented learning and academic administration platform. It is a personal software engineering project, not a course submission or an officially deployed university system.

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

Preview based on Phase 75 HF1. The 76-table schema was structurally verified on the development database after native recovery; the consolidated *empty-schema installation* is a new distribution and still requires native Oracle execution. Live write workflows, browser acceptance, concurrency, judge isolation, and production deployment are not certified. See [release scope](docs/RELEASE_SCOPE.md) and [security](SECURITY.md).

## License

No license is granted by this package. Confirm ownership and contributor permissions and select a license before public redistribution. Do not commit credentials or generated administrator SQL.
