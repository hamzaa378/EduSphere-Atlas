# RC1-D — Structured assessments, verdict evidence and distributed admission

Base: RC1-C source ZIP SHA-256 `2b2108937b08abcd41b12810fa13a95904621725a20f6a05d66230954de4fb71`. Protected Windows installation remains Preview 7. Oracle Migration 34 and the existing Docker worker are unchanged. No mandatory dependency additions. This is a development checkpoint, not production authorization.

## Experimental assessment modes

Existing console assessments retain their current behavior. Both new modes use the existing standard Python Docker image, a fresh container for each case, trusted host-side comparison and existing weighted-mark accounting. Set `QUIZ_JUDGE_STRUCTURED_ASSESSMENTS=true` only in a private staging environment after native acceptance; default false. Disabled structured grading raises a retryable infrastructure error, including for empty or invalid answers. Do not publish structured assessments while this flag is off. Existing configuration JSON stores the mode and signature; no new column. Instructors can author them in Question Bank or assignment coding configuration JSON. Use the same RC1-D frontend and backend. The editor's Python transport label is retained for SQL; SQL syntax highlighting and dedicated schema-building controls are deferred.

Python function mode example:

```json
{"assessment_mode":"python_function","languages":["python"],"function_signature":{"name":"twice","parameters":["n"]},"tests":[{"input":"[21]","expected_output":"42","weight":1,"hidden":true}]}
```

Student submits `def twice(n): return 2*n`. Host checks the top-level synchronous definition, exact ordered positional parameter names, no defaults, decorators, variadic or keyword-only arguments. The in-container harness verifies the runtime signature and calls the function with the case's JSON argument array. It compares the serialized return value, not ordinary printed text. Single source, up to 12 KB; at most eight parameters. Exact canonical JSON comparison, including object key order normalization; no alternative outputs or numeric tolerance. Arbitrary Python is still untrusted: the harness and student function share a process, so this is not an adversarial proof of function invocation or harness integrity. A program may attempt to manipulate its own output. This limitation and broader same-UID isolation risks require a security review before high-stakes deployment.

SQLite SELECT mode example:

```json
{"assessment_mode":"sqlite_select","languages":["python"],"tests":[{"input":"{\"tables\":[{\"name\":\"items\",\"columns\":[\"id\",\"qty\"],\"rows\":[[1,3],[2,5]]}]}","expected_output":"[[8]]","weight":1,"hidden":true}]}
```

Student submits `SELECT SUM(qty) FROM items`. The SQL text becomes a quoted literal in trusted runner source; no student SQL is executed by Django or Oracle. The runner builds one disposable SQLite in-memory database per case from declarative fixtures, using validated identifiers and bound row values. It disables extension loading, uses query-only mode, restricts authorization to SELECT, fixture-table reads and an allowlist of functions; denies other authorizer actions, including writes, attachment and PRAGMA execution. A statement, expression, progress and result-size budget limits work. SQLite `COUNT(*)` callback support does not grant access outside fixture tables. Limits: 1–4 tables, 12 columns per table, 100 rows per fixture table, 100 result rows, 4,096 bytes canonical case input, 8,192 bytes canonical expected result, 12 KB query. Result row order matters (use ORDER BY); no Oracle dialect, DDL, DML, recursive-query curriculum, arbitrary database files, extension or custom function support. This is a bounded SQLite learning mode, not a general-purpose database service.

Both modes' scratch execution accepts only a user-provided example input, not saved hidden fixtures. Debug replay is rejected for structured modes. The current case input necessarily reaches the sandbox; expected answers, case weights and other cases remain on the host.

## Persistent automatic verdict counts

Validated protocol-3 reports now append a bounded `verdict-v1` aggregate suffix to the existing `ASSIGNMENT_SUBMISSION.AUTO_FEEDBACK` and `QUIZ_QUESTION_GRADE.GRADING_NOTE` storage path. Six categories: pass, wrong output, runtime error, time limit, output limit, compilation error. Counts are derived only after protocol/weight validation. Compile errors retain the existing classification prefix. Infrastructure failures never produce an automatic count record. Older aggregate-only and historical notes are not backfilled. Quiz manual review preserves the recorded suffix, rejects a client-supplied reserved marker, and enforces the existing 1000-byte storage limit; manual feedback may need shortening. Assignment feedback uses a separate existing field. Existing authorized quiz/assignment grading views display parsed counts; student assignment display remains practice-only. Automatic evidence is not a new academic mark and is not proof of current instructor-adjusted marks. No hidden test mapping, expected outputs, student raw output, or stderr is persisted in this format. This is **aggregate** detailed verdict persistence, not a private per-case immutable audit log, full reporting warehouse, or tamper-proof database record. Individual historical verdict persistence and analytics rollups remain open.

## Optional distributed admission

`Backend/requirements-judge-redis.txt` is optional (redis>=5.2,<7). Default `QUIZ_JUDGE_REDIS_URL=` keeps existing local DRF throttling. For a separately provisioned shared Redis instance, configure private URL, shared `QUIZ_JUDGE_REDIS_NAMESPACE=edusphere:judge`, and `QUIZ_JUDGE_GLOBAL_CONCURRENCY=4` (1–64). Use one namespace per deployment; all workers must use the same settings/store. Atomic Redis Lua sorted-set operations, server clock and unique request/lease IDs provide per-principal rolling-window admission for the existing judge/preflight throttle classes and global concurrent container-dispatch admission across scratch and authoritative grading. Successful calls release their slot; uncertain failures conservatively retain a lease until expiry. Store/configuration failure is fail-closed when configured. Lease expiry is a bounded recovery mechanism, not a fencing guarantee if an orphan container outlives its reservation. No automatic local fallback, mandatory Redis install, or production Redis activation. Use a private authenticated/TLS Redis deployment with controlled access. Native contention, availability/failover and long-running orphan cleanup must be verified. Existing HTTP admission only covers the throttle-decorated endpoints; the global execution gate covers shared sandbox dispatch, not every API request or cross-process job scheduling. Do not claim distributed throttling while the optional store is not configured.

## Native verification — pending

From the consolidated RC1 project root with its installed virtual environment, retain Preview 7, use the existing verified standard image:

```powershell
& .\.venv\Scripts\python.exe scripts/test_isolated_judge_native.py --image edusphere-quiz-judge:atlas-preview3 --report isolated_judge_native.json
& .\.venv\Scripts\python.exe scripts/test_rc1d_native.py --image edusphere-quiz-judge:atlas-preview3 --report rc1d_native.json
```

RC1-C gate: 19 scenarios/26 case outcomes. RC1-D gate: 7 structured assessment scenarios and 3 benign container-policy/runtime/output scenarios. The runner uses fixed trusted fixtures only, checks actual non-root identity, effective capabilities, no-new-privileges, read-only root, loopback-only network interface and selected resource limits, plus bounded runtime/output. Existing 55 native tests remain required. This is a functional and policy smoke gate, **not comprehensive hostile-code penetration testing**. No container escape attempts, live host probes or arbitrary submissions. Native execution, separate DS profile acceptance, maximum workload timings, hostile same-UID process review and comprehensive sandbox testing remain mandatory before production use. Preparation-only outputs explicitly say `PREPARED_NOT_EXECUTED`.

Optional Redis native test, only after a separately provisioned test instance is configured privately in the current environment:

```powershell
& .\.venv\Scripts\python.exe -m pip install -r Backend/requirements-judge-redis.txt
& .\.venv\Scripts\python.exe scripts/test_rc1d_redis_native.py --report rc1d_redis.json
```

Three scenarios, random isolated test namespace: 12 concurrent rate contenders with exactly 3 admissions, 8 concurrent slot contenders with exactly 2 admissions, release/reuse. Cleans only its own temporary keys. Never flushes Redis. Native Redis is unavailable in the source environment.

## Oracle read diagnostics

`Backend/scripts/rc1d_oracle_read_benchmark.py` provides explicit opt-in staging read-only timings (1–4 sessions, 1–5 repeats) for enrollment counts, quiz attempt counts and assignment version counts scoped to one existing offering ID, with 15-second ODBC query timeout, connection counters, median and maximum observations. Use application-account configuration, not owner credentials. Requires `--confirm-staging-read --offering-id <valid test offering> --report <file>`. Does not lock rows, issue DML/DDL, or claim execution plans. No measured Oracle speedup, new indexes, schema changes, native multi-session write verification, or backup certification. Native Oracle benchmarking and concurrent grading transaction tests remain pending. These explicit programming priorities replaced most of the originally planned database optimization work for this batch.

## Portable verification

Fixed trusted local Python and SQLite fixtures verify actual function returns, invalid signatures, SQL query results, COUNT(*), disallowed writes/multiple statements/schema reads; mocked sandbox dispatch verifies activation and answer-key omission. Mock Redis tests cover admission, release, failure retention and configured-store failure. Manual review regression preserves original counts. Frontend tests verify mode wiring and verdict formatting. The native Docker/Redis fixture preparations do not establish native execution. No arbitrary user source was executed on the host. Existing Windows and Oracle installations are not modified.
