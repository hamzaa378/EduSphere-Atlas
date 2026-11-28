# Packaging verification

- Baseline archive checksum and all 1,593 source manifest entries verified.
- 976 backend regression executions passed with installed-feature flags enabled.
- 446 portable frontend tests passed; six compiler-dependent tests and the full Vue build were not rerun.
- Six fresh-install static checks passed: exact 76-table membership, empty-owner guard, no nested includes or early success exit, recovered CLOB guard, final recompilation/validation and separate read-only verification.
- 375 Python files syntax-compiled.
- Runtime source comparison passed (release metadata and configuration changes excluded). Historical upgrade-specific test checks were retired; five frontend source checks were adapted to the new layout. No claim of native Oracle installation, DML or browser acceptance.
