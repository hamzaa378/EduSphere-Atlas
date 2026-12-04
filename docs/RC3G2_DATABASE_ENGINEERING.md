# RC 3G.2 — Database engineering

Cumulative on RC 3G.1. Migration 34 (76 tables) is the protected installed baseline. The four candidate SQL files are preserved byte for byte; no installer, schema, feature flag or deployment change is made. The generated Migration 35 plan is **not an executable migration or activation approval**. It records the ordered steps (78, 79, 80, 82 tables), hashes, explicit grants, and recovery warnings. Oracle DDL auto-commits: do not rerun a partially applied candidate set. Restore a separately verified disposable clone and investigate first.

## Offline verification

Run from the source root:

```powershell
python scripts/rc3g_release_readiness.py --report ../RC3G2_Source_Readiness.json
python scripts/rc3g2_migration_plan.py --report ../RC3G2_Migration_Plan.json
Push-Location Backend
python -m unittest discover -s security_tests -p test_rc3g2_database.py -v
python -m unittest discover -s security_tests -p test_phase66_connection.py -v
Pop-Location
```

The new rollback protection handles interruption of outer and nested Oracle transaction scopes; an interrupted inner scope marks the outer scope rollback-only. A failed commit is still never retried. Simulated tests are not proof of native Oracle behavior.

## Native read-only metadata and benchmark (optional)

Use a deliberately selected local/staging connection. Set `RC3G2_AUDIT_CONNECTION_STRING` in a private shell using the appropriate local ODBC credentials, never paste the value into a shared transcript. For owner audit use the owner account; for app audit use the app account. Do not run the app as owner. No `.env` or password is changed or bundled. Each command starts a read-only transaction, validates the session identity, and rolls back on completion.

```powershell
python Backend/scripts/rc3g2_db_audit.py --mode owner --confirm-read-only --report ../RC3G2_Owner.json
# Set the private variable to the app connection before this command.
python Backend/scripts/rc3g2_db_audit.py --mode app --confirm-read-only --report ../RC3G2_App.json
```

The owner report compares explicit install grants to owner dictionary grants (including other grantees and delegable grants), exact table names, invalid objects, disabled triggers, unvalidated constraints, and candidate object collisions. It screens enabled FK columns against simple visible valid nonpartitioned indexes. An index suggestion is advisory, not automatic DDL or proof of an execution plan. Other owners' privileges and complete effective least-privilege review are outside this check. App mode reports session privileges and roles separately; source grant agreement alone is not security certification.

On a synthetic staging database only, substitute IDs for an offering with enrollments, an enrollment with marks and an assignment with submissions; do not use operational records. Each of three queries returns a bounded aggregate, repeats at most 20 times, requires a nonempty stable-count control and records median/max latency without record IDs or contents. This is sequential latency, not throughput or load testing.

```powershell
python Backend/scripts/rc3g2_read_benchmark.py --offering-id 101 --enrollment-id 201 --assignment-id 301 --repeats 5 --confirm-synthetic-staging-read --report ../RC3G2_Benchmark.json
Remove-Item Env:RC3G2_AUDIT_CONNECTION_STRING -ErrorAction SilentlyContinue
```

## Recovery evidence

Before any separately approved native rehearsal, take a Data Pump export using the established owner backup procedure and confirm its log, SHA-256 and dump size. Rehearse restoration on a separate disposable database, not the installed database. Capture consistent before and after table counts in JSON mappings from exact uppercase table names to nonnegative integer counts. After candidate application, all original counts must match and all six candidate tables must be empty. The offline plan accepts these optional pairs (`--before`, `--after`) and a selected nonempty dump (`--dump`, `--dump-sha256`). Byte matching and count matching do **not** establish recoverability or row-level equality. The tool never marks restore verified. Actual Data Pump import and content-level comparison remain native gates. No automatic grant changes, index creation, deletion or retention jobs are introduced.

Remaining RC 3G.3: recovery/incident workflows, distributed infrastructure security and scale; then consolidated RC 3G. Native execution plans, query tuning, true concurrent scale measurement, complete privilege review, real backup/restore and live migration rehearsal are still pending. No RC 3G.4 or .5.
