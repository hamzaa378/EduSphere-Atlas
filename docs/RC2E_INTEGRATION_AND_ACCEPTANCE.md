# RC2-E integration and acceptance

RC2-E is a cumulative development checkpoint based on RC2-D. The working RC1 Windows installation and Oracle Migration 34 (76 tables) remain protected. No Oracle DDL/DML deployment, grants, mandatory dependencies or Docker worker/image changes are introduced. This is not a production security certificate.

## Assigned formative peer reviews

Enable only after staging acceptance. Configure `RC2D_LOCAL_STATE_PATH` to a private absolute `.sqlite3` file outside the application tree and public static directories, then `RC2E_ASSIGNED_REVIEWS_ENABLED=true`. Restrict the containing directory and file ACL to the backend operator/service account. Use one backend host; do not put this file on a network filesystem. The existing local state connection initializes `peer_review_v1` on demand. An instructor selects an open public discussion by an enrolled student and a different active enrolled reviewer; both are checked through Oracle. The assigned reviewer submits one final private text response. The author sees it only after submission; the assigned instructor may cancel an outstanding review. Instructors and student participants only have access within their authorized offering. The 25-record cursor pages, 500-record course limit and 10,000-record total limit are explicit. Cancelled/final records remain for review; operator archival is required at capacity. No grades, private assignment submission or attachment access, anonymous allocation, rubric scoring, automatic assignment, or official peer assessment are included. Oracle authorization and SQLite changes are not a distributed atomic transaction; simultaneous Oracle membership changes require native verification. The public discussion body is the current version, not an immutable work snapshot. Treat the store and its backups as confidential student information.

## Other implementation changes

- Rubric copy preview checks both assignments' instructor scope, destination authoring state, and existing submissions. Largest-remainder allocation with a positive one-cent floor reconciles exactly to the target maximum. Equal maxima retain original points. Actual save still validates the destination under its assignment lock. No automatic publication or mark writes.
- Imported coding configuration is checked locally before replacing a draft. Request generation, course, identity and authoring state invalidate stale file reads. JSON parsing in the browser is advisory; the server remains authoritative. Backend rejects non-string languages and overly nested malformed stored JSON. Full cross-language authoring acceptance remains pending.
- Administrator readiness now links to the existing private security report and offers bounded read-only course reconciliation. Student and instructor views retain existing grade visibility rules. Profile data is invalidated when the account changes; recent pending requests cannot revoke a new account's sessions via a stale UI response.
- Administrator security summary adds configuration states, seven-day UTC hourly event aggregation, and session lifetime settings. Configuration presence does not establish live dependency reachability or actual security. No credentials, seed values, IP addresses, raw requests, scanner output or private paths are exposed. Hourly aggregation is not individual incident attribution. Optional local state path is disallowed within source. Upload scanner status is executable presence only, not malware detection. MFA candidate preparation rejects noncanonical and equivalent seeds and candidate output within the project tree. No self-service MFA recovery or bypass is added; retain a separately enrolled administrator and operator-protected recovery procedures.

## RC2 consolidated build preparation

`BUILD_ATLAS_RC2_WINDOWS.ps1.template` is intentionally non-runnable until the consolidated ZIP and its manifest digests and actual test counts are pinned. It is adapted from the successful RC1 launcher. It preserves the RC1 `.env` and installation, isolates the new installation, validates compiled asset hashes using Python, and uses the RC2 native gate. Experimental grading, private verdict capture, Redis, MFA, scanner, peer reviews and local state must remain disabled in the baseline gate. Do not copy private configuration to GitHub. Do not run the template. The consolidated release will require a final pinned launcher and native PowerShell validation.

`python scripts/test_rc2_native_gate.py --prepare-only --report-directory <fresh-private-directory>` validates fixture preparation without running Docker. The full gate (without `--prepare-only`) verifies the three pinned images, repeats the 91 RC1 outcomes, adds 15 RC2-A and four RC2-C checks (110 outcomes total), and validates three language benchmark reports. It does not activate anything. `resume_rc1_native.py --rc2` reuses verified build evidence, also checking recovery and activation test logs. Optional native gates must run separately; evidence summaries must never equate preparation with success.

### Separate staging gates

Run the following from the new release with its virtualenv Python after reviewing each script's `--help` and selecting private fresh output paths. Never use live student data or share tokens, seed values, private `.env`, raw Oracle connection strings or confidential state backups.

| Gate | Script | Requirements |
|---|---|---|
| Docker | `scripts/test_rc2_native_gate.py` | Existing exact local images; no pulls/rebuilds |
| Redis judge capacity | `scripts/test_rc2a_redis_native.py` | Explicit private disposable test Redis URL; optional redis dependency |
| Redis authentication/MFA | `scripts/test_rc2c_auth_redis_native.py` | Explicit test Redis; no live secrets; temporary test namespace |
| Oracle read-only privileges | `Backend/scripts/rc2c_oracle_privilege_audit.py` | App-account config and explicit confirmation |
| Oracle row lock | `Backend/scripts/rc2c_oracle_lock_check.py` | Selected staging records; no DML |
| Oracle grade race | `Backend/scripts/rc2c_oracle_grade_rollback_race.py` | Disposable staging only; transient writes and sequence advancement possible even after rollback |
| Browser | `scripts/test_rc1_browser_native.py` | Loopback staging, optional Playwright/Chromium, role-specific accounts; profile/other-role route checks; no academic writes |
| Live role boundaries | `scripts/test_rc2c_live_roles.py` | Verified staging tokens and fixtures, loopback only |
| Dependency audit | `scripts/rc2c_dependency_audit.py` | Advisory registry access and pip-audit; no automatic upgrades |

The browser smoke runner now includes profile navigation, optional administrator OTP input and other-role dashboard denial. This is not a full browser workflow or WCAG audit. Use staging-only role accounts and ensure the route guard correctly redirects; server-side authorization remains separate.

## Backup and restore readiness

`python scripts/rc2e_state_rehearsal.py --source <absolute-private-existing-state.sqlite3> --backup <fresh-private-backup.sqlite3> --restored <fresh-private-rehearsal.sqlite3> --confirm-private-copy` uses the SQLite backup API, integrity checks and a logical-state fingerprint. It creates two new files and never replaces the active store. A 256 MiB source bound and a bounded backup progress deadline apply. Protect both output files. On Windows the operator must independently ensure private ACLs. The report includes checksums and sizes, not contents. A logical match is a restore-copy rehearsal, not a live restore or Oracle recovery.

For Oracle, retain a separately verified Data Pump export, independently recorded source schema/version and original table counts, protected dump checksums, and owner-level structural verification. Rehearse import only into an isolated disposable PDB/schema with no existing production records. Validate object status, constraints, triggers, grants, row counts and application preflight; do not replace the current PDB or run migrations as part of the build. These steps are documented readiness requirements, not executed Oracle backup/restore results.

## Deferred work

Formal assignment-file peer review and anonymous/rubric-scored peer review; cross-module exhaustive live object-level authorization and hostile-code penetration testing; independent security incident attribution/alerting; actual antivirus integration; operator-reviewed MFA recovery and WebAuthn; full gradebook end-to-end publication tests; complete accessibility verification; native Redis, Oracle, browser and Windows compilation; dependency advisory and Oracle backup/restore acceptance. A successful portable gate is not production readiness.
