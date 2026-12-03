# EduSphere Atlas v1.0.0-rc.2 — consolidated release

Cumulative RC2-A through RC2-E. Application logic retained from RC2-E. RC1 is the protected working Windows baseline. No Oracle migrations, mandatory dependencies, grant changes or Docker worker modifications. Existing Oracle stage 34 / 76-table installation and three pinned judge images remain the targets. This is not a production security certification.

## Included batches

- RC2-A: bounded judge transport, experimental Ruby functions, structured assessment security, private verdict evidence, latency benchmarks and activation planning.
- RC2-B: gradebook reconciliation and publication/amendment gates, released-mark protection and atomic authentication admission.
- RC2-C: optional distributed authentication, administrator TOTP, session locking, permission audit, upload screening and native security tools.
- RC2-D: learning recommendations, course verdict history, discussion acknowledgment, optional local state and scanner, absolute session age.
- RC2-E: assigned discussion peer review, validated rubric reuse, authoring safeguards, administrator reconciliation, security readiness, local state backup rehearsal and coordinated native gate.

## Windows build

Use the separately distributed, checksum-pinned `BUILD_ATLAS_RC2_WINDOWS.ps1`, not the template in this repository. Place it and `EduSphere_Atlas_v1.0.0-rc.2_GitHub_Source.zip` in Downloads; verify both published SHA-256 digests. The launcher creates `Atlas_RC2_Consolidated/EduSphere-Atlas` and a separate timestamped evidence directory. It copies the protected RC1 `Backend/.env` only after offline verification. Use Python 3.12 x64 and supported Node versions specified by the launcher; Docker Desktop must be using the existing Linux images. Do not run Database/install.sql, create_users.sql or Django migrations on the existing Oracle database.

Portable targets: 1,513 backend executions, 678 frontend tests, 120 Vue components, six installer tests, eight recovery tests and six activation tests. Native target: 110 outcomes, with three additional language benchmark reports. Windows evidence must confirm success. Production assets are inventoried at build time. The gate runs read-only Oracle app-account stage 34 compatibility checks; it does not establish owner privileges, concurrency, triggers, backups or restore acceptance.

The launcher requires experimental execution, Redis, MFA, production TLS, private verdict capture, scanner, local-state persistence and assigned review settings to remain disabled. Absolute session limits apply by default, so previously issued sessions may require sign-in. No live grade writes or automatic activation. Existing requirements contain version ranges; Windows pip resolution may differ from portable test dependencies.

## Recovery

Preserve failure logs and original installation. Use only the applicable launcher mode: `-ResumeExtractedSource` (before dependencies), `-ResumeInstalledDependencies` (installed dependencies and before private configuration/production output), or `-ResumeNativeFrom <original-evidence-directory>` (compiled output and prior runtime preflight available). The latter verifies source, portable logs, asset hashes and unchanged private configuration before rerunning native tests. Other failures require review before creating a fresh destination. Never delete or overwrite RC1 to recover RC2.

## Separate controlled acceptance

See [RC2-E integration and acceptance](RC2E_INTEGRATION_AND_ACCEPTANCE.md) for tooling and restrictions. Run native Redis, Oracle privileges, locking, disposable grade-service transaction races, live role tests, Playwright, dependency advisories and isolated backup/restore separately. Never run grading-write races on a live academic database. The native programming gate is not a comprehensive penetration test. Do not expose private configuration, tokens or student evidence in shared archives.

Open limitations: comprehensive object-level authorization and hostile-code testing, per-language and per-profile activation, complete official grading transaction acceptance, assigned private-file peer assessment, distributed operational state, independent security incident records, secure MFA recovery, real antivirus integration, full accessibility and Oracle backup/restore rehearsal. Preserve RC1 until RC2 build, native gate and basic live acceptance succeed.

## Windows fixture hotfix HF1 (2026-12-03)
The Windows offline regression reached 1,513 executions but failed two groups due to host-specific fixture construction. ZIP writers normalize backslashes on Windows; the unsafe-path test now sets the exact raw filename in both ZIP headers and verifies it before asserting rejection. Transport fixtures now write exact binary LF and CRLF payloads and verify acceptance at the raw byte cap and rejection above it. Concurrent pipe draining is checked with both newline styles. Runtime upload and judge transport code, database, dependencies and version metadata are unchanged. Resume the existing offline-stage installation using the pinned HF1 launcher; it verifies the original source, preserves the changed original files, installs only the verified fixture/documentation changes, then resumes with the installed dependencies. Native acceptance remains required.
