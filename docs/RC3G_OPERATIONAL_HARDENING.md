# RC3-G — Comprehensive security, database engineering, infrastructure and scalability (development checkpoint)

Cumulative on RC3-F, with RC2 HF1 protected as the previous native baseline. No Oracle schema, Docker worker, installer, official grades, or credentials changed. This checkpoint is not a production security certification.

## Implemented

- Bounded per-process API request metrics: HTTP method/status family, disjoint latency buckets (upper bounds in ms, plus overflow), completed and active counts, peak concurrency; no raw routes, user IDs, request bodies or IPs. The existing administrator-only security summary returns these plus the existing Oracle connection counters. Profile security diagnostics display aggregate metrics and clear account-scoped state as before. Counters reset on process restart; streaming time and distributed metrics are not measured. Requests rejected before middleware (e.g. by production ingress) are not counted.
- ZIP/DOCX/ODT screening now verifies member CRC and bounded compressed member data, rejects damaged streams, and retains all prior path, size, ratio and format checks. This is not antivirus; the existing trusted scanner is still optional and separately requires native acceptance. No rejected files are retained. Archive screening occurs only on existing routes that use `inspect_upload`.
- Optional `RC3G_ODBC_STATEMENT_TIMEOUT_SECONDS` (0–600, default 0) sets pyodbc statement timeout on new connections; no DML retries; default behavior preserved. Actual driver cancellation and rollback must be tested on a disposable schema before activation.
- Consolidated candidate contract: four unchanged scripts, six tables, two sequences, five flags. Exact baseline/candidate visibility check reports unexpected/missing tables, partial candidate state, and active flags. Application-account identity and candidate sequence visibility are checked by a read-only command. Does not infer successful DDL, grants, constraints or readiness from visibility alone. Expected Migration 34 remains 76 tables; proposed full inventory 82, never applied here.
- Offline manifest/AST/candidate inventory gate and explicit native acceptance plan. No native scripts launched automatically. Source audit is not a complete authorization or vulnerability audit.

## Local portable checks

From the extracted `EduSphere-Atlas` directory using the appropriate Python runtime:

```powershell
Push-Location Backend
python -m unittest discover -s security_tests -p test_rc3g_operations.py -v
Pop-Location
python scripts/rc3g_release_readiness.py --report ..\RC3G_Source_Readiness.json
Push-Location Frontend
node --test rc3g_operations.test.mjs
Pop-Location
```

For the full gates, use the existing installed Python environment and locked frontend dependencies: `python scripts/test_backend.py`, `node --test ./*.test.mjs src/utils/*.test.mjs src/services/*.test.mjs` from Frontend, and `npm run build`. Do not treat historical RC3-F totals as new evidence. Current dependency availability and measured results are provided separately.

## Native read-only inventory (optional, on reviewed existing configuration)

```powershell
python Backend/scripts/rc3g_inventory.py --confirm-read-only --report ..\RC3G_Oracle_Inventory.json
```

Expect `PASS_BASELINE_READ_ONLY` only for exact baseline visibility, no visible candidate sequences, five flags disabled and expected runtime account/PDB. This is not native write acceptance. Do not apply candidate SQL on protected database, run `install.sql`, `create_users.sql`, or run Django migrations. All four candidates must remain disabled. Native verification after disposable restoration, owner-side exact inventory, per-object constraints, effective grant review, row counts, CLOB and concurrency tests are still required before Migration 35 can become an approved migration. DDL auto-commits; do not retry partial DDL.

## Remaining agreed work

Cross-account object-level matrix and full cross-module authorization audit; approved consolidated Migration 35 migration and restore rehearsal; complete effective grant validation; native Oracle concurrent grading and cancellation tests; distributed Redis auth/execution and worker recovery; MFA recovery and secure password reset; verified incident workflow (existing durable aggregate counters are not incidents); malware engine and container/dependency advisory scans; query/index plans and real large-dataset HTTP load benchmarks; retention enforcement, fully locked Python runtime, deployment TLS and reverse-proxy acceptance. Existing tools are listed in the native plan, not executed or certified. Separate disposable staging approval is required for writes, network audits, and recovery drills. Keep this a college LMS, not ERP.
