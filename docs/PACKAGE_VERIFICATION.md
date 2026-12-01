# Preview 3 package verification

- Baseline Preview 2 ZIP SHA-256: `83cf47cbacd4f33c41ac6071b71a656c4a1cbe6e8fd6af866e8039bf49f149df` (matched).
- 1,020 backend regression executions passed (13 added tests; includes repeated legacy cases).
- 464 portable frontend tests passed (7 added tests). Two compiler-dependent test files and full Vue build not executed in the packaging environment. Two existing source-contract checks were updated for the shared editor and new default image tag.
- Six fresh-install structural checks passed.
- 381 Python files syntax-compiled; nine changed JS, MJS and Vue script blocks syntax-checked.
- All five database files unchanged byte-for-byte; no new schema migrations.
- New native judge runner covers 18 standard, six teaching-library and one data-science scenarios. Native Docker runs for Preview 3 not executed in this environment. Tests against the previous Preview 2 image do not establish Preview 3 native acceptance.
- No new runtime dependencies in the Django or Vue manifests; only version metadata changed in the npm lockfile.
- Native Oracle DML, full browser, Docker sandbox security and fresh installation remain unverified. See PREVIEW_3.md for scope and upgrade instructions.

## HF1: Windows offline verification compatibility

- The host-side worker wiring test now supplies a scoped resource module stub and a host-native temporary directory while mocking the execution boundary. Student code is not executed. The production Docker worker and its Linux resource limits are unchanged.
- All 1,020 backend regression executions passed again in the Linux packaging environment with the portable fixture. Windows rerun, native Docker and full Vue acceptance remain pending.
- No database, dependency, or runtime changes.

## HF2: Optional judge image packaging

- User-supplied Windows HF1 evidence: 1,020 backend executions, 474 frontend tests, 109 Vue SFCs, 274 Vite modules, 2.95 s production build. Standard judge: 18/18 native scenarios (ten languages). Teaching libraries: 0/6, invalid JSON; data science was not reached.
- Remove erroneous multi-source COPY to worker.py from teaching-library image. Both optional images inherit the Preview 3 worker and comparison module and check their file presence; no production worker or resource limit changed.
- Native smoke reports bounded stdout/stderr for Docker exit or invalid JSON, and prints failed scenario reports. Two offline regression tests cover optional image inheritance and smoke startup diagnostics.
- Native specialized image acceptance remains pending. No database, frontend or standard worker changes.

## HF2 GitHub source consolidation

2026-11-30. The uploaded Preview 3 archive (`d659c9e24155ba6eb1abda6b553c9dd1d8d4a37d72a8118094050e594208274c`) and HF2 patch (`f6d2b9bf1b6c0fdb07acfb2453589f17e824a00c3a78083effaf0ceca67069a8`) passed ZIP CRC checks. All five patch files were already present byte-for-byte. The source consolidation retains 698 original source files, with documentation-only updates. It excludes 6,726 Python environment files, 799 Node dependency files, 227 Python cache files, 95 frontend build files and three private environment/backup files. Both `.env.example` templates remain. No application code, SQL, package versions or dependency manifests were changed.

Independent packaging-environment results (Python 3.13.5, Node 22.16.0):

- 1,022 offline backend executions passed (includes repeated legacy cases); zero failed groups.
- Six fresh-install structural checks passed; no Oracle connection made.
- 470 Node frontend tests passed and 109 Vue SFCs parsed and compiled using the supplied Node dependencies temporarily. Earlier Windows HF1 report lists 474 tests; this packaging run counted 470, and does not establish equivalence of the two counts. The first dependency-free run passed 464 tests with two compiler-dependent files failing to load; the full test rerun passed after the supplied dependencies were made available.
- The production Vite build was not rerun because the uploaded native Node packages target Windows. Dependencies and build output are not shipped; install them with `npm ci --include=optional` on the target platform. GitHub Actions remains configured to run the build.
- User-provided Windows HF2 output confirms specialized profiles 6/6 and 1/1, superseding the earlier pending status above. Standard 18/18 is the earlier HF1 result, not an independent rerun. User confirms all three role logins and Web Studio work. Other live UI tests are deferred.
- All five database source files and all application source files are unchanged from the supplied Preview 3 archive. Migration 34 / 76 tables is the existing baseline; no live database operation was performed in this packaging pass.
- Private environment files are excluded even for staging: keep them locally, and never upload them or generated account SQL. Basic secret-pattern and uploaded-credential exact-match checks found no matches in the retained source; this is not a comprehensive secret audit.
- No production security, Docker isolation, fresh Oracle installation, concurrency or live write certification is claimed. The existing license notice remains unchanged; review redistribution rights before making the repository public.

`SOURCE_SHA256.txt` records every packaged file except itself, using relative paths and SHA-256. Keep it as a release snapshot, regenerate it when editing the source. The ZIP's external SHA-256 is separate.

## Preview 4B assignment review and gradebook

See [Preview 4B](PREVIEW_4B.md) for implementation boundaries, regression counts and remaining limitations. The original Preview 4A ZIP and all 705 source hashes were verified. No SQL or Docker judge changes. New tests expand existing rubric coverage; source checks do not replace native/live acceptance.

## Preview 4D programming assessment authoring

See [Preview 4D](PREVIEW_4D.md) for implementation and verification boundaries. All 717 Preview 4C baseline source hashes verified. Portable gates: 1,085 backend executions, 511 frontend tests, 112 Vue SFC compilations, six installer checks. Database and judge source unchanged.

## Preview 4E Web Studio

See [Preview 4E](PREVIEW_4E.md). The 722 Preview 4D source hashes and external ZIP checksum matched. Portable gate: 1,085 backend executions, 523 frontend tests, 112 Vue SFCs, six installer checks. No backend, database, or judge source changes.

## Preview 5A faculty and student workspaces

See [Preview 5A](PREVIEW_5A.md). The 725 Preview 4E source hashes and external ZIP checksum matched. Portable gate: 1,091 backend executions, 537 frontend tests, 112 Vue SFCs, six installer checks. Existing database and Docker judge sources unchanged. Full production build and native/live verification deferred until the consolidated Preview 5 milestone.

## Preview 5B collaborative learning

See [Preview 5B](PREVIEW_5B.md). All 729 Preview 5A hashes matched. Portable gate: 1,113 backend executions, 545 frontend tests, 112 Vue SFCs, six installer checks. Database and Docker judge source unchanged; consolidated production build and live integration remain deferred.

## Preview 5C academic analytics and optimization

See [Preview 5C](PREVIEW_5C.md). All 732 Preview 5B source hashes matched. Portable gate: 1,136 backend executions, 551 frontend tests, 113 Vue SFCs and six installer checks. Database and Docker judge sources unchanged. Native Oracle query plans and production/browser performance remain unverified.

## Preview 5D UI, accessibility and performance consolidation

See [Preview 5D](PREVIEW_5D.md). All 739 Preview 5C source hashes matched. Portable gate: 1,140 backend executions, 561 frontend tests, 114 Vue SFCs and six installer checks. Database installation/migrations and Docker judge sources remain unchanged. The full production build, native Oracle and browser acceptance are deferred to the consolidated Preview 5 gate.

## Preview 5 consolidated GitHub distribution

See [consolidated Windows evidence and limitations](PREVIEW_5_CONSOLIDATED.md). This source release changes documentation only and regenerates the source manifest. Live sign-in/tab smoke checks are user-reported; exhaustive acceptance and owner audit are pending.

## Preview 6A transport reliability

See [Preview 6A](PREVIEW_6A.md). Portable gates: 1,144 backend executions, 567 frontend tests, 114 Vue SFCs and six installer checks. Database and Docker source retained. Full Windows compilation deferred.

## Preview 6B backend query batching

See [Preview 6B](PREVIEW_6B.md) for the batched planning queries, query-count contract and verification limitations. The 748 Preview 6A source hashes matched; schema and judge source unchanged. Native Oracle execution plans, timings and Windows compilation remain deferred.

## Preview 6C frontend progressive loading

See [Preview 6C](PREVIEW_6C.md) for source changes, request-count model and verification boundaries. All 750 Preview 6B hashes verified. Backend, database and judge source unchanged. Full Windows build deferred.

## Preview 7A quiz workflow hardening

See [Preview 7A](PREVIEW_7A.md). Baseline 758 hashes verified. Final portable gate: 1,196 backend executions (40 discovery groups plus separately rerun answer-key suite after timeout), 590 frontend tests, 114 Vue SFCs, six installer checks. Native Oracle concurrency, production compilation and live acceptance deferred. Database and judge sources unchanged.

## Preview 7B grading revision and release validation

See [Preview 7B](PREVIEW_7B.md). All 760 baseline hashes verified. Final portable backend gate: 1,220 executions in two batches, 597 frontend tests, 114 Vue SFCs, six installer checks. Native concurrency and browser acceptance deferred. Database and judge sources unchanged.

## Preview 7E academic analytics and longitudinal practice history

See [Preview 7E](PREVIEW_7E.md). All 772 Preview 7D manifest hashes matched. Portable gate: 1,250 backend executions, 635 frontend tests, 115 Vue SFCs and six installer checks. Existing database and Docker judge sources unchanged. Native Oracle query execution and plans, production compilation and live acceptance deferred.

## Consolidated Preview 7

See [Preview 7 consolidated](PREVIEW_7_CONSOLIDATED.md). Release metadata and native acceptance tooling only; 7E application behavior unchanged. Native gate requires 1,250 backend executions, 635 frontend tests, 115 Vue SFCs, six installer checks, 25 existing native judge scenarios and 30 modular starter case outcomes.
