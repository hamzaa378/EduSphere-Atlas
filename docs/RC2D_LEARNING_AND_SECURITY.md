# RC2-D development checkpoint

This cumulative checkpoint keeps Oracle Migration 34, 76 tables, and the existing judge images. RC1 remains the native working baseline. Do not deploy the new optional features as production-ready merely because the portable suite passes.

## Learning and instructor productivity
- Student path responses now include available/completed counts, six module states and up to five deterministic next lessons, omitting locked and incomplete modules from recommendations. Self-reported completion is not mastery. Existing lesson completion records remain authoritative.
- Instructor assignment reuse previews copy written/file or web metadata into an independent practice draft; no deadlines, official components, marks, files, rubric or hidden coding tests copied. The API requires access to the destination and source instructor ownership. Explicit creation still uses the existing service. Coding config reuse remains separately authorized; no bulk live assignment duplication.
- Independent practice assessment draft fork reuses the authorized question IDs; original remains unchanged. Recheck source question access during save. This is a plan fork, not independent cloning of every question.
- Public peer feedback is an explicit type of course discussion reply. Not assigned, anonymous, private, rubric-scored or official peer assessment. No private submissions are exposed. Moderation transitions use a transaction and audit event.

## Optional private local state
Set RC2D_LOCAL_STATE_PATH to an absolute `.sqlite3` file in a private operator-controlled directory on a **single host**, with Windows ACLs restricted to the service account. Do not place it in source, static files, a shared network filesystem or inside a student execution container. Acknowledge the current thread snapshot explicitly; new higher-ID replies show unread. Marker retention is 180 days, capacity 100,000. Read status is a high-water marker, not proof a user read every reply. Daily security counters are retained for 90 UTC days; no usernames, addresses, credentials or raw requests. These are counters, not durable individual incident investigation records. Optional store failure is visible; logging failure must not bypass auth. Backup separately from Oracle, using a consistent SQLite backup or service shutdown, protect the file as private data. No production distributed-state guarantee.

## Staff verdict evidence
The existing PROGRAMMING_VERDICT_V1 audit records are validated and scoped by the authenticated staff role, offering, and actual submission/attempt relationship. The last 84 days can be browsed in 50-row pages; the summary processes up to 2,000 matching records and explicitly flags truncation. It counts recorded runs, not unique official grades. No answer keys, source or raw execution output returned. Capture still requires RC2-A's disabled-by-default flag and native transactional acceptance. Oracle JSON_VALUE query must be exercised natively with authorized staging data.

## Account security
Absolute session maximum defaults to 30 days (administrator 1 day); refresh cannot extend it. Set JWT_ADMIN_REAUTH_MINUTES to a value from 1 to 1440 to require a fresh login for administrator unsafe API methods other than session revocation. Default 0 preserves current staging operation. Fresh login is password plus MFA when required; refresh is not reauthentication. Check expired sessions, refresh, and account-change races against Oracle.

MFA preparation command: `python manage.py prepare_admin_mfa <administrator-username> --output <private-absolute-new-file>` from Backend with the existing private staging configuration. Use a newly generated unique cryptographically random Base32 seed from a trusted operator tool, enroll it in the authenticator, privately enter seed and current code. The command verifies the active admin identity and code, writes a candidate config to a new file only, never changes `.env` or database. For recovery/rotation, verify operator authority out of band; prepare a replacement seed and coordinate all workers. Preserve at least one separately enrolled administrator, private encrypted recovery materials and tested rollback. Revoke previous sessions and verify MFA/Redis replay after rotation. No self-service recovery codes or WebAuthn. Never share candidate files or seed in release artifacts.

## Upload quarantine hook
RC2D_UPLOAD_SCAN_REQUIRED=true plus RC2D_UPLOAD_SCANNER=<absolute trusted local executable> rejects before Oracle BLOB storage unless scanner exits 0. Exit 1 denotes rejected, all other exits/unavailable/15-second timeout fail closed. Fixed temporary filename, minimal inherited environment, no shell, no captured scanner output; temporary directory removed. Scanner must be operator-provisioned, safe for untrusted files and never upload to an external service. The hook is not itself malware detection or a retained forensic quarantine. Windows requires an executable, not a batch file. Keep off until scanner tested with benign fixtures and error paths.

## Performance and backup
Reconciliation validates a fixed scale once per page and preaggregates foreign marks per enrollment. No claim of Oracle plan or latency improvement until the native benchmark and query-plan review. `scripts/rc2d_backup_readiness.py <zip> --sha256 <trusted digest>` checks archive hash and ZIP CRC without extraction. Does not validate a restore or create Oracle backups. Run the existing owner audit, Data Pump backup and restore rehearsal separately on disposable storage; do not run installation SQL or alter production grants.

## Pending native acceptance
1. All RC1/RC2 native judge groups; separate Redis and Oracle acceptance.
2. Use two instructor accounts, one unrelated offering and two student accounts to verify history and assignment reuse authorization.
3. With a private disposable local store, verify discussion marker persistence across restarts, unread after new reply, moderation auditing and daily counter persistence.
4. Run scanner with benign local fixture and configured error cases, confirm no stored attachment on refusal. Do not use real student files for security tests.
5. Verify absolute session expiration and optional administrator write reauthentication in a disposable staging installation; provision MFA and verify recovery with a second enrolled admin.
6. Verify backup integrity and separately rehearse database restore. Do not alter RC1 installation.
