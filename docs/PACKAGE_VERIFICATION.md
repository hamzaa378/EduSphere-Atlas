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
