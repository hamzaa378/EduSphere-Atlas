# Preview 5 consolidated Windows release

Release tag suggestion: `v1.0.0-preview.5` (application source version remains `1.0.0-preview.5d`). HF2 refers to the external Windows build-script hotfix, not a change to application source.

## Evidence and scope

The Preview 5D source archive SHA-256 is `7d0deffcc92a7ca3818300be1c5a67f32c2352d374eebf7258ed0f8ea1081617`. Its 744 manifest entries were independently verified when preparing this source distribution. Application, database, dependency and judge files are byte-identical to that baseline.

User-supplied Windows console evidence dated 2026-11-30 records Python 3.12.0 x64, Node 24.21.0, npm 11.19.0, 1,140 offline backend executions, 561 frontend tests, 114 Vue components, six installer structural checks, and successful Vite 6.4.5 production build (293 modules, 114 files, 2.74 seconds). Django system checks and read-only Oracle application-account preflight passed (Migration 34, 76 visible tables). Docker native acceptance: standard 18/18, teaching libraries 6/6, data science 1/1. Final 744 source hashes passed. The build-script HF2 corrected toolchain/reporter handling; it did not modify application code.

The user confirms sign-in and other tabs render and work; exhaustive live workflows were not tested. Owner-level Oracle audit, native concurrency, clean empty-schema installation, production security and complete browser acceptance are not established by this evidence. Individual native evidence archives have not been independently audited. Do not treat this as a production-certified release.

## Highlights

- Preview 4A–4E: course delivery, rubrics, grading, assessment authoring, programming tests, Web Studio project search and recovery.
- Preview 5A–5D: faculty/student workflows, discussion pagination and moderation, academic reporting, historical grading accuracy, accessibility and shared frontend/backend optimizations.
- No new Oracle migration or Docker rebuild required from the existing Preview 3 HF2 installation. Never run fresh-install scripts against a populated owner.

## Source-only distribution

Private environment files, dependencies, generated build output and native evidence logs are excluded. Use the example configurations and the installation documentation. The original verified Windows source and its external HF2 script remain separate, checksum-pinned artifacts. This GitHub distribution adds documentation only and regenerates its manifest. GitHub CI and deployment remain separate acceptance gates.
