# Consolidated RC3-G — source pre-release

Version: `1.0.0-rc.3g.consolidated`. Suggested GitHub tag: `v1.0.0-rc.3g.consolidated`.

This is the cumulative RC3-G through RC3-G.3 source, including all RC3-A–F features. It is a university LMS, not a full college ERP. The consolidation updates release metadata and documentation; it does not introduce new functional changes beyond RC3-G.3. All four checkpoint archive checksums and all 966 original RC3-G.3 source manifest entries were verified before consolidation. No checkpoint source paths were removed.

## Included work

- [RC3-G operational hardening](RC3G_OPERATIONAL_HARDENING.md): request metrics, archive CRC screening, optional Oracle statement timeout and operational readiness.
- [RC3-G.1 authorization](RC3G1_AUTHORIZATION.md): academic identity validation, private assignment-content authorization using current database membership, authenticated fetch redirect refusal and paired-account audit tooling.
- [RC3-G.2 database engineering](RC3G2_DATABASE_ENGINEERING.md): read-only inventory/grant audit, Migration 35 candidate preparation, transaction cancellation protection, foreign-key index coverage diagnostics and bounded query latency diagnostics.
- [RC3-G.3 security and infrastructure](RC3G3_SECURITY_INFRASTRUCTURE.md): operator-assisted account recovery, private MFA configuration preparation, aggregate security reviews, Redis diagnostics, non-replaying practice queue maintenance, bounded scanner admission, and infrastructure audit tooling.

## Verification and release boundary

Fresh consolidation checks: 117/117 focused backend tests, 6/6 fresh-install source checks, 8/8 recovery source checks and 706 frontend tests passed. Two frontend compiler-dependent test files failed to load because `@vue/compiler-sfc` was not installed. The full backend regression attempt was incomplete, including Django dependency import errors. No full frontend build, Windows build, live Oracle, Docker, Redis, TLS, browser, vulnerability clearance or restore rehearsal is certified. Existing CI workflows specify dependency installation and broader tests; CI results must be reviewed after publication.

The protected native baseline remains RC2 HF1. Migration 34 (76 tables) is unchanged; six candidate tables remain unapplied. Keep all candidate flags disabled until the separate native gates and explicit migration authorization pass. Never run `Database/install.sql` against an existing schema. Recovery remains operator-assisted; public email reset, distributed incident management, complete malware scanning acceptance, actual database index tuning and realistic authenticated load acceptance are not complete.

## Verify the extracted source

Run from the extracted `EduSphere-Atlas` directory before installing dependencies or producing local artifacts:

```powershell
python scripts/rc3g_release_readiness.py --report ../RC3G_Source_Readiness.json
python scripts/rc3g2_migration_plan.py --report ../RC3G_Migration_Plan.json
```

The source manifest applies to exact archive bytes, not necessarily a Git checkout with line-ending transformations. After installing the documented dependencies, use `python scripts/test_install.py`, `python scripts/test_backend.py`, `python scripts/test_rc1e_recovery.py`, and the frontend CI commands in `.github/workflows/ci.yml`. Use disposable staging resources for native acceptance. Do not publish .env files, credentials, database exports, private operational state or live evidence. The limited packaging scan is not a substitute for a full secret or vulnerability audit.

## GitHub publication

Publish as a pre-release, not a stable release. Review repository ownership and redistribution permissions before making source public; no license is granted by this package. Upload the consolidated source archive, its SHA-256 sidecar and the separate verification report as release assets. If updating repository source, review and commit the extracted contents on a clean branch before creating the matching tag. Do not force-push or overwrite the protected native installation. The GitHub release's automatically generated source archives may have different hashes from the supplied asset.
