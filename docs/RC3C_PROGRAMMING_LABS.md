# RC3-C — Programming laboratory groundwork

Protected baseline: RC2 HF1, Oracle Migration 34 (76 tables). RC3-B remains the source baseline. No new Oracle DDL, Docker worker changes or mandatory dependencies. Existing grading and experimental activation flags are unchanged. This checkpoint does not complete RC3-B2 or the full RC3-C roadmap.

## Private practice queue (experimental, disabled by default)

`RC3C_LAB_QUEUE_ENABLED=false`, `RC3C_LAB_QUEUE_PATH=`. Only authenticated STUDENT and INSTRUCTOR principals can list, enqueue, inspect or cancel their own current-login-session jobs. No administrator impersonation, assignment submission, hidden tests, official grades, course membership changes or arbitrary execution commands. A request contains only `request_id` (UUID), `language`, `code`, `input`. Uses the ten existing console languages and the server-configured **standard** Docker image. No debug, data-science/teaching-library profiles, GPU, notebook or network support in the queue. Existing synchronous Studio execution remains available.

- Explicit user confirmation before source upload; same UUID + exact snapshot returns existing job during retention, changed payload is rejected. It is not permanent exactly-once semantics after record expiration.
- Single-host SQLite private file, 200 retained jobs, 25 retained/account, 4 active/account across sessions, 2 simultaneous valid queue claims. Active queue capacity does not bound synchronous judge calls; use separately accepted shared Redis capacity for cross-process judge admission. Queue order is creation second then UUID, not a strict FIFO for ties.
- Queued lifetime 15 minutes, running lease 180 seconds; results and terminal metadata retained for 24 hours after terminal transition. Cleanup occurs on queue access or worker execution, not on a background timer. SQLite secure_delete is enabled but does not guarantee physical erasure from disks, journals, OS snapshots or backups. Result text may contain user-written secrets. Do not enter credentials or sensitive data. Private directory/file ACLs and retention/backup handling are operator responsibilities.
- Atomic claim consumes persistent source before dispatch; claim token fences stale completions. Cancel only while queued. Expired claims marked FAILED / execution_uncertain, never automatically replayed. A crashed worker could leave a container alive; verify container cleanup and capacity separately. Expiration is not proof of termination. No automatic retry of an ambiguous execution. Worker revalidates current Oracle account, role, academic identity and session before dispatch and before storing output. Oracle revocation and SQLite completion are not one distributed transaction; subsequent API access still requires a valid session. Queued and completed records are not transferred across logins.
- Worker selects only the trusted existing judge path; no host execution of user source. Worker is a separate, bounded management command, not an automatically installed service. Its execution context must share the same queue file/configuration as the API. No network filesystem or multi-host queue support.

## Staging-only acceptance

On a disposable staging configuration, create a private directory outside the repo and web root, apply restrictive Windows ACLs or mode 0700 on Unix. Configure the two queue variables in the private Backend `.env` (absolute `.sqlite3` filename in that directory) and ensure normal Docker settings and Oracle staging account are available. Restart only staging backend. Keep all unrelated experimental grading flags unchanged. Never share this file with an untrusted principal. Avoid backing up private source/results unnecessarily. The existing operational-state backup script is not a practice queue restoration facility; an old queue backup must never be replayed into a running worker.

From Backend, with the staging virtual environment Python:

```
python manage.py run_lab_queue --confirm-practice-worker --max-jobs 1
python manage.py check_rc3c_js_candidate --confirm-fixed-fixtures
```

For the coordinated queue gate, use the root script with the staging Python, a fresh report path and an authenticated staging test student/instructor access token (prompted, not passed on command line):

```
python scripts/test_rc3c_lab_native.py --base http://127.0.0.1:8002/api --report RC3C_LAB_NATIVE.json --confirm-isolated-staging
```

Use a fresh isolated queue with no other users/workers. It checks enabled/empty session, submission, idempotent replay, bounded worker execution, fixed output and queued cancellation. No live academic records are written. Command help and portable fixtures are not evidence of live execution.

## Programming authoring and validation

Strict host admission rejects duplicate or excessively nested project manifests before the shared host/worker validator. The shared validator itself and the Docker worker remain byte-identical to RC3-B. Stored answer JSON now rejects duplicate fields/nonfinite constants/deep or excessively large input. Canonical structured JSON rejects invalid Unicode object keys. Instructor-only reference readiness reports distinct inputs, public and hidden weights, largest case weight and dominant-case warning. These are descriptive diagnostics, not new grading rules or partial-credit test groups.

## JavaScript function candidate

Fixed-fixture adapter accepts a named CommonJS export and positional argument count. It validates bounded JSON and builds an ordinary multi-file JavaScript sandbox project. No expected answer is transmitted in the generated payload. The host validates canonical JSON output. The candidate is **not registered** in official assessment config, authoring UI or grading. The same-process wrapper is not a trust boundary and arity is not full signature verification. The two fixed Docker checks must pass natively before any further integration. Local Node fixed-fixture tests do not establish hostile-code isolation. TypeScript/Java/C/C++/Go/PHP/Perl function modes remain pending.

## Remaining RC3-C work

Trusted evaluator separation, native activation of isolated official grading, durable authoritative grading jobs and idempotent academic writeback, retry/recovery of official grades, expanded SQL fixture authoring, unit-test groups and partial credit, data science/notebook assessment, performance/memory reporting, code similarity and quality analysis, portfolios and laboratory completion remain outstanding. Existing RC2/RC3 capabilities are preserved but not independently re-certified. RC3-A/B candidate tables remain unactivated. No schema changes or installation steps are required for the protected baseline. Native Oracle, Docker, Redis, browser and full sandbox security acceptance remain necessary.
