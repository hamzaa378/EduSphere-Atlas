# RC3-G.3: recovery and infrastructure

Cumulative on RC3-G.2; RC2 HF1 is the protected native baseline. Migration 34 remains installed (76 tables); six candidate tables remain disabled. No existing installation SQL, candidate SQL, Oracle credentials, deployment configuration or Docker image contents are changed. The new reverse-proxy example is not an installed configuration.

## Recovery

There is no public password reset endpoint or mail delivery integration. Institutional identity verification and approval are external operator obligations, not validated by a command-line flag. The local operator must already have authorized host/database access. On a disposable staging account only:

```
python manage.py set_lms_password disposable_student --confirm-identity-verified
```

For an administrator, add `--confirm-admin-recovery` after separate approval. Prompts require explicit typed confirmation and a new non-common password of 14–128 characters. No password is passed on the command line. The account must still be active, in the same role and have the same password hash at the time of the locked transaction. All sessions are revoked in that transaction. Password reset does not disable MFA. Securely transfer the replacement credential under institutional policy; self-service recovery and forced first-login rotation are not implemented.

For a lost administrator authenticator, verify the administrator out of band with independent approval. Prepare a candidate in an ACL-restricted directory outside the repository:

```
python manage.py prepare_admin_mfa disposable_admin --output C:\PrivateAtlas\mfa-candidate.env --confirm-identity-verified --confirm-admin-recovery
```

Enter a newly generated canonical unique base32 seed using a trusted authenticator provisioning workflow, and verify its current code. The command writes a new file, never activates the configuration. On Windows, verify restrictive ACLs before running. The candidate includes all configured seeds; never share or commit it. During a controlled maintenance window, reconcile the candidate against the current configuration, back up secrets securely, stop all app workers, revoke target sessions, replace the configuration through the approved secret management procedure, and restart all workers together. Verify all administrator enrollments, old-session denial, replay rejection and new sign-in. No automatic secret rotation, recovery code mechanism, or multi-node atomic activation is implemented. If Redis replay state is lost, fail closed operationally and re-enroll affected administrators before restoring access; the new diagnostic does not automatically enforce this procedure.

## Aggregate security review

Existing optional RC2D_LOCAL_STATE_PATH remains the private single-host SQLite state. On POSIX the directory must be private (0700); on Windows enforce and verify ACLs. No authoritative grades or user details are written here. Operator-only commands from Backend:

```
python manage.py security_review refresh --confirm-review-write
python manage.py security_review list
python manage.py security_review acknowledge --case-id <uuid> --confirm-review-write
python manage.py security_review close --case-id <uuid> --confirm-review-write
```

Review thresholds per UTC hour: auth limited 50, shared auth unavailable 1, MFA rejected 10, upload rejected 20, authorization denied 100. These are initial heuristic settings, not validated detection thresholds. One review per event/hour, peak counts updated idempotently, open → acknowledged → closed, max 500 records, up to 100 displayed; closed records expire after 90 days. A closed signal stays closed for its hour even if its peak grows; subsequent hours can form new cases. Refresh must be run by an operator; no background worker or alert notification is configured. Administrator Profile security diagnostics shows read-only aggregate status, not a verified incident report. No account-level audit trail or distributed incident management is claimed.

## Shared services and practice queue

```
python manage.py audit_shared_services --confirm-native-probe
python manage.py maintain_lab_queue --confirm-queue-maintenance
```

First command reads PING and INFO only for configured Redis services with credentials and loopback or TLS transport; it reports no credentials or raw service metadata. Query-string URL overrides are flagged for review. Healthy AOF, noeviction and primary metadata are not evidence of crash consistency or safe failover. Existing fail-closed rate admission remains unchanged. Native ACL, TLS, persistence and restart/failover testing required. Second command sweeps existing opt-in practice queue, clears expired claims, leaves uncertain execution failed, and does not re-run submissions, kill containers or modify marks. Inspect remaining containers separately.

Upload scanner admission is now capped at two concurrent processes per backend process. Over-capacity uploads are denied before storage. Existing scanner timeout and fail-closed errors remain. No antivirus engine is installed, configured or tested by the release. Distributed admission and hostile-file test acceptance remain separate.

## Infrastructure audit and bounded load test

From source root, against an explicitly selected disposable local staging backend with TLS ingress disabled for this loopback test:

```
python scripts/rc3g3_http_benchmark.py --port 8002 --version 1.0.0-rc.3g.consolidated --requests 100 --workers 4 --confirm-local-staging --report ../health-load.json
python scripts/rc3g3_container_audit.py --image edusphere-quiz-judge:phase10 --confirm-network --report ../container-audit.json
```

Benchmark checks service and version before the run, rejects redirects, limits to 200 health requests and eight workers. It measures only HTTP health, not authenticated Oracle work or real LMS scalability. Container audit requires Docker and Trivy installed, scans an existing local image ID, no automatic image pull; Trivy may access vulnerability databases after explicit network consent. Verify scanner version, database freshness and coverage. Existing `scripts/rc2c_dependency_audit.py` remains the opt-in pip/npm audit. No dependency upgrades or CVE clearance claimed. `deploy/nginx-rc3g3.conf.example` adds conservative header/body/connect/send/keepalive timeouts and suppresses API access logs; error logs still require privacy controls. Adapt sample domain, certificate and path, use loopback-only backend, test large legitimate uploads and judge workloads, check HTTPS redirects and headers, run `nginx -t` in native staging. No TLS is activated by this release.

## Acceptance

Run `scripts/rc3g_release_readiness.py` and `scripts/test_backend.py` after installing runtime dependencies in a disposable environment. Run frontend tests and build after `npm ci`. Source readiness is not native acceptance. Complete all existing Oracle, Redis, Docker, dependency, browser, account recovery, backup/restore and cross-role staging checks before consolidated release. Academic retention enforcement, actual Oracle index optimization, recovery delivery integration and full LMS load testing remain incomplete. Do not activate Migration 35 as part of this checkpoint.
