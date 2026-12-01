# Preview 6 — consolidated source candidate

Suggested GitHub tag: `v1.0.0-preview.6`. The protected Windows working baseline remains Preview 5. This release incorporates Preview 6A, 6B, 6C and 6E, plus targeted security work performed during consolidation. No original Preview 6D archive was available; this does not represent a recovered or fully completed 6D implementation.

## Changes

- 6A: preserve authentication/throttle protocol headers and prevent redundant token refreshes and cross-account request reuse.
- 6B: batch authorized student schedule and practice recommendation queries, retain per-course and global bounds, and normalize Oracle ranks.
- 6C: progressive course workspace retrieval, workspace-local reuse, selective retry, and cancellation of obsolete reads.
- 6E: integrate the academic task center into study planner, role-aware assignment deep links, local checklist snapshots, scoped search cancellation and stale assignment selection guards.
- Consolidation: shared positive integer validation rejects bools, fractional and non-finite numbers, malformed numeric text and values outside the 38-digit positive range; ordinary integer strings and integral Oracle numeric values are retained. Validation does not change callers' values. Individual assignment feedback now checks authorization before acquiring an assignment lock, rechecks assignment/authorization under the transaction, and updates feedback within the transaction. Practice-mark writes additionally require an ungraded assignment with no rubric in SQL; feedback-only writes remain available. Non-finite configured maximum marks are rejected when recording a numeric score.

## Verification and boundaries

Base: Preview 6E candidate SHA-256 `570bb9b6a2371e17e22466a686248be1c141050c073da538a8bd7dce76895987`; all 756 source hashes verified. Portable cumulative regression: 1,167 backend executions, zero failed groups; 590 frontend tests, no failures, cancellations or skips; 114 Vue SFCs compiled in isolation; six installer structure tests passed. Ten new backend tests cover the validation and transaction/SQL contract using mocked database operations. These are not live Oracle row-lock or privilege verification. Python and Vue compiler dependencies reused from local earlier test environment; the available native frontend build binaries target Windows, so no new full production build was performed here.

Full 6D scope remains open, including comprehensive grade write conflict detection (last-writer-wins is still possible), concurrent quiz finalization, authorization/revocation races, uploads and judge isolation review. No schema/index migration, Oracle data change, new dependency, or Docker worker change. Preview 5's prior Windows acceptance does not establish native compatibility of Preview 6's new queries. Run the separate checksum-pinned Windows build procedure before treating this candidate as a working deployment. Owner-level audit and exhaustive live workflows remain outstanding. GitHub push not performed.

## Packaging

Source only: no real `.env`, virtual environment, node_modules, compiled frontend, database export, or local evidence files. Example configurations retained. Use the original unmodified package for the build gate; copy the private configuration locally from the protected Preview 5 installation. Do not run database installation/migration scripts or rebuild existing judge images for this update.
