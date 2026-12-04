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

**v1.0.0-rc.3g.consolidated** — [Consolidated RC3-G](docs/RC3G_CONSOLIDATED.md). Cumulative source through RC3-G.3, including RC3-A–F. RC2 HF1 remains the protected native baseline; Migration 34 (76 tables) remains unchanged. Candidate activation and full native acceptance are pending. This is a source pre-release, not a production deployment.

**v1.0.0-rc.2** — [Consolidated RC2](docs/RC2_CONSOLIDATED.md). Cumulative RC2-A–E source; RC1 remains the protected Windows baseline. The expanded 110-outcome native programming gate and separate Oracle, Redis, browser and security gates require native execution. Experimental features remain disabled.

**v1.0.0-rc.2e** — [Workflow integration and acceptance preparation](docs/RC2E_INTEGRATION_AND_ACCEPTANCE.md). Assigned discussion peer reviews, validated rubric reuse, readiness dashboard and coordinated acceptance.

**v1.0.0-rc.2d** — [Learning and operational security](docs/RC2D_LEARNING_AND_SECURITY.md). Learning-path recommendations, private verdict reporting, optional operational state and upload scanning, absolute session lifetimes.

**v1.0.0-rc.2c** — [Security extension and staging acceptance](docs/RC2_C.md). Shared authentication admission, administrator TOTP, account-lock session lifecycle, role/method regression matrix, bounded upload screening, trusted TLS ingress and native acceptance tools. RC1 remains protected; new shared controls are opt-in.

**v1.0.0-rc.2b** — [Academic integrity and security extension](docs/RC2_B.md). Official assignment/quiz reconciliation, registrar publication and amendment gates, strict official quiz visibility, atomic local authentication admission and native lock-check tooling. RC1 remains protected; no schema or image changes.

**v1.0.0-rc.2a** — [Programming assessment security and staged activation](docs/RC2_A.md). Bounded host transport, Python and Ruby function adapters, SQLite hardening, optional private audit evidence, stale grading snapshot checks, and native timing/Redis acceptance preparation. RC1 remains protected; no automatic activation or schema/image changes.

**v1.0.0-rc.1** — [Consolidated RC1](docs/RC1_CONSOLIDATED.md). Cumulative RC1-A–E source; Windows build and 91 native programming outcomes passed, with basic frontend operation user-confirmed. RC1 is the protected working installation; Preview 7 remains the rollback installation. Experimental execution and Redis admission remain disabled.

**v1.0.0-rc.1e** — [Structured authoring, student practice, verdict and gradebook triage, browser smoke and recovery tooling](docs/RC1_E.md). Source checkpoint; experimental modes remain disabled and native acceptance is pending.

**v1.0.0-rc.1d** — [Structured assessment modes, durable aggregate verdicts, optional distributed admission, and native diagnostics](docs/RC1_D.md). Experimental Python function and SQLite SELECT grading use the existing standard Docker image and host-side comparison; disabled by default pending native acceptance. No Oracle schema or worker image change. Optional Redis requires its separate dependency and native contention gate.

**v1.0.0-rc.1c** — [Programming evaluation integrity and opt-in case isolation](docs/RC1_C.md). Host TypeScript validator synchronized with the existing judge; UTF-8 transport and weighted report integrity strengthened. Isolated case grading remains disabled pending native acceptance and timing checks. No schema or judge image changes.

**v1.0.0-rc.1b** — [Assignment review revisions and gradebook coverage](docs/RC1_B.md). Cumulative RC1-A; Preview 7 remains protected. Frontend and backend must be deployed together.

**v1.0.0-rc.1a** — [Identity and transaction hardening](docs/RC1_A.md). Cumulative Preview 7 source; protected Windows baseline: Preview 7 (build, native judge and starter gates passed; sign-in/navigation user-confirmed). RC1-A portable verification only. No schema or judge changes.

**v1.0.0-preview.7** — [Consolidated Preview 7](docs/PREVIEW_7_CONSOLIDATED.md). Cumulative 7A–7E application source, with native starter acceptance tooling. Windows compilation and native acceptance passed via recovery HF1; basic sign-in and navigation user-confirmed. Broader live workflow tests remain pending. Deploy matching frontend/backend together.

**v1.0.0-preview.7e** — [Academic analytics and private practice history](docs/PREVIEW_7E.md). Recorded programming outcomes, assessment follow-up filters and valid-score reporting. Protected Windows baseline: Preview 6. Preview 7 native acceptance pending; matching frontend/backend required.

**v1.0.0-preview.7d** — [Course-wide discussion discovery and learning-path integrity](docs/PREVIEW_7D.md). Server-filtered discussion search, bounded learning-path coverage and prerequisite safeguards. Protected Windows baseline: Preview 6; Preview 7 native acceptance pending.

**v1.0.0-preview.7b** — [Conflict-safe quiz grading and release reconciliation](docs/PREVIEW_7B.md). Protected Windows baseline: Preview 6. Matching frontend/backend required for the new revision precondition. Native concurrency and browser acceptance pending.

**v1.0.0-preview.7a** — [Quiz write and grading concurrency hardening](docs/PREVIEW_7A.md). Protected Windows baseline: Preview 6 (build and native preflight passed; user-reported sign-in and navigation smoke test). No schema changes. Native Preview 7A integration tests remain pending.

**v1.0.0-preview.6** — [Consolidated source candidate](docs/PREVIEW_6_CONSOLIDATED.md), including [cross-module LMS integration](docs/PREVIEW_6E.md) and targeted replacement security hardening. The original 6D archive was unavailable; full 6D scope is not certified. Previous milestone: [Progressive course workspace loading](docs/PREVIEW_6C.md), following [Batched student planning queries](docs/PREVIEW_6B.md), following [API transport reliability](docs/PREVIEW_6A.md). Protected baseline: Preview 5 consolidated — [Windows verification and release boundaries](docs/PREVIEW_5_CONSOLIDATED.md). [UI, accessibility and performance consolidation](docs/PREVIEW_5D.md), based on [Preview 5C](docs/PREVIEW_5C.md). Project repository: [hamzaa378/EduSphere-Atlas](https://github.com/hamzaa378/EduSphere-Atlas). No database migration is required from preview.1 or preview.2. Preview based on Phase 75 HF1. The 76-table schema was structurally verified on the development database after native recovery; the consolidated *empty-schema installation* is a new distribution and still requires native Oracle execution. Live write workflows, browser acceptance, concurrency, judge isolation, and production deployment are not certified. See [release scope](docs/RELEASE_SCOPE.md), [security](SECURITY.md), and [HF2 verification](docs/PACKAGE_VERIFICATION.md#hf2-github-source-consolidation).

## License

No license is granted by this package. Confirm ownership and contributor permissions and select a license before public redistribution. Do not commit credentials or generated administrator SQL.

## RC3-A development checkpoint

RC3-A adds guarded course content authoring, server-side teaching template export, a new-learner visibility simulation, printable syllabus view and an opt-in versioned course file repository. See [RC3-A course content and candidate schema notes](docs/RC3A_COURSE_CONTENT.md). The resource schema is a staging-only candidate; keep `RC3A_RESOURCE_LIBRARY_ENABLED=false` on Migration 34. No default Oracle migration or production activation has been performed.

RC3-B expands static question-bank JSON exchange to all ten existing types, adds private staff export and released question statistics, strengthens assignment submission and unfinished quiz recovery, and introduces opt-in formative group contribution history. See [RC3-B implementation and candidate notes](docs/RC3B_ASSESSMENT_CANDIDATES.md). `RC3B_GROUP_CONTRIBUTIONS_ENABLED=false` is required on the unmodified Migration 34 schema. Exam accommodation timing remains a prospective policy, not a live feature.

## RC3-C development checkpoint

RC3-C introduces an opt-in private session-scoped Web Studio practice queue, bounded claims and non-replay recovery, stricter host-side project parsing, private grading-weight diagnostics and a fixed-fixture JavaScript function adapter rehearsal. See [RC3-C programming laboratory notes](docs/RC3C_PROGRAMMING_LABS.md). No official asynchronous grading or new Oracle migrations; keep the queue disabled until isolated staging acceptance.

## RC3-D development checkpoint

RC3-D adds distinct-learner outcome attainment on published reconciled grades, assessment-category evidence and grade distribution, private read-only CSV grade comparison, and fixed-form item-rest correlation and internal consistency analysis. See [RC3-D academic quality](docs/RC3D_ACADEMIC_QUALITY.md). Migration 34 remains unchanged; new reports require native Oracle and browser acceptance. Prior candidate flags remain disabled by default.

RC3-E integrates a student-only action plan, private learning snapshot export, optional saved discussions and a consent-bound practice text peer-review candidate. See [RC3-E student support](docs/RC3E_STUDENT_SUPPORT.md). No existing Oracle migration or Docker worker is changed. Candidate features are disabled by default.


### RC3-F development checkpoint

Instructor teaching operations, guarded bulk scheduling, course-scoped library/support candidates and bounded private QTI/Common Cartridge/calendar exchange. See [RC3-F guide](docs/RC3F_TEACHING_OPERATIONS.md). Migration 34 remains the working baseline; candidate DDL is not applied.

### RC3-G development checkpoint

Operational request metrics, archive CRC screening, optional Oracle query timeout and candidate inventory/source acceptance tooling. See [RC3-G guide](docs/RC3G_OPERATIONAL_HARDENING.md). Full native acceptance and candidate activation remain pending.

### RC3-G.1 development checkpoint

Fail-closed academic principal validation, current-membership assignment content queries, authenticated fetch redirect refusal, and a paired-account native read-only audit. See [RC3-G.1 guide](docs/RC3G1_AUTHORIZATION.md). No schema activation; further native acceptance is required.

### RC3-G.2 development checkpoint

Read-only Oracle inventory/grant audit, migration preparation, transaction cancellation protection and bounded database latency diagnostics. See [RC3-G.2 guide](docs/RC3G2_DATABASE_ENGINEERING.md).

### RC3-G.3 development checkpoint

Operator-assisted credential recovery, persistent aggregate security review, bounded upload-scanner admission, shared-service diagnostics, non-replaying queue maintenance and opt-in infrastructure audit tooling. See [RC3-G.3 guide](docs/RC3G3_SECURITY_INFRASTRUCTURE.md). No Oracle DDL, Docker image changes or deployment activation. Consolidated RC3-G acceptance remains pending.
