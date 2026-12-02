# Consolidated RC1

Cumulative RC1-A through RC1-E, release v1.0.0-rc.1. Application code is unchanged from RC1-E except release metadata. Matching frontend/backend required.

## Windows acceptance

Preserve the working Preview 7 installation and copy its private Backend/.env only into a separate RC1 directory. No migrations, grants, judge rebuilds or credential changes. Use the companion BUILD_ATLAS_RC1_WINDOWS.ps1; it checks the exact release archive and manifest, runs portable gates, compiles Vite, verifies Oracle app-account visibility at Migration 34 and invokes the native recovery verifier against the just-built evidence. The native gate verifies the three existing judge image IDs. If native execution fails, use the same launcher with -ResumeNativeFrom and the original evidence directory. No dependencies or production assets are overwritten in that mode.

Targets: 1347 backend executions, 662 frontend tests, 118 Vue components, 6 installer tests, 8 recovery tests. Native target: 25 existing judge scenarios, 30 modular starter cases, 26 isolated case outcomes and 10 structured/policy scenarios (91 mixed checks). This is a build and preflight gate, not full production acceptance.

Experimental isolated cases and structured assessments, and Redis admission, must remain disabled in the working configuration until separately accepted. The native runners activate modes only in their fixed test processes. No Redis installation is required. Browser smoke, Redis contention, Oracle owner audit, multi-session write concurrency, full gradebook reconciliation and comprehensive security testing are separate pending gates.

See RC1_A.md through RC1_E.md for implementation boundaries and limitations.
