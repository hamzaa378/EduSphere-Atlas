# EduSphere Atlas v1.0.0-preview.7 — Consolidated source release

Cumulative Preview 7A–7E. Source baseline: `EduSphere_Atlas_v1.0.0-preview.7E_LMS_Source.zip`, SHA-256 `cd894305a9fb134e5ce75806eb21d5e87d67a2b09c73059a65efb849e75fecba`. All 778 baseline manifest entries verified. Preview 6 remains the protected Windows-compiled and user smoke-tested installation. This package changes only release metadata/documentation and adds native acceptance tooling; all application behavior is retained from 7E. No new dependencies, Oracle schema changes or judge worker changes. Do not run Database/install.sql against an existing database.

## Cumulative improvements

- [7A](PREVIEW_7A.md): shared quiz attempt locking, transactional submission before grading, grade release serialization.
- [7B](PREVIEW_7B.md): revision-based grading conflict protection, official grade reconciliation, unsaved review protection. **Deploy matching backend and frontend:** review/release now require a grading revision; older clients receive a conflict.
- [7C](PREVIEW_7C.md): portable console projects, ten modular starters, individual test-case execution and cooperative stop.
- [7D](PREVIEW_7D.md): server-filtered discussion search, conservative prerequisite handling and bounded learning-path readiness.
- [7E](PREVIEW_7E.md): recorded programming outcomes, private practice history, reporting validation and follow-up filters.

## Windows build and preflight

Use the companion `BUILD_ATLAS_PREVIEW7_WINDOWS.ps1` with the published ZIP checksum. It creates a separate `Downloads\Atlas_Preview7_Consolidated\EduSphere-Atlas` installation, uses the working `Downloads\Atlas_Preview6_Consolidated\EduSphere-Atlas\Backend\.env` privately, keeps existing Oracle Migration 34 (76 tables), and uses the three previously verified Preview 3 Docker images without rebuilding. It does not run database installation, migrations or user-creation scripts. Evidence is written to a separate timestamped folder. The build requires Python 3.12 x64 and supported Node 22/24 versions, Oracle and Docker Desktop. A first run must have a nonexistent destination. The two resume modes are for failures before configuration/production artifacts have been created, not arbitrary restarts.

Native gate targets: 1,250 backend executions, 635 frontend tests, 115 Vue SFC checks, six installer checks, production Vite build, Django check, Oracle application-account read-only preflight, 18 standard + 6 teaching-library + 1 data-science native judge scenarios, and 30 modular starter cases across 10 languages. `scripts/test_starters_native.py` imports the actual frontend starter definitions via Node and uses the existing native runner with the standard image. It checks grade-mode protocol results for three fixed cases per language, not a full end-to-end scratch API or browser test. `--prepare-only` checks fixture generation without starting Docker. Do not interpret preparation as native acceptance.

## Verification boundary

The 7E portable baseline passed 1,250 backend executions, 635 frontend tests, 115 Vue checks and six installer checks. Native Windows compilation, native Docker starter verification, owner-level Oracle audit, live browser testing, native query plans/performance and multi-session transaction tests remain pending. Programming outcome reporting is not a complete failure taxonomy; no comprehensive security or production certification is implied. Function-signature grading, isolated SQL assessment, course-wide gradebook reconciliation, peer review and further accessibility work remain open.

Keep private environment files, dependencies, generated frontend builds and evidence outside Git. Review source and permissions before public redistribution. Do not upload private .env files or copy them into the frontend bundle.
