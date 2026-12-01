# Preview 7B — Conflict-safe quiz grading and release reconciliation

## Baseline

Preview 7A source ZIP SHA-256 `2808423b5ca28b44a9f8632a7f4b634060189fb5e17a3d11807664cb9c96b4e7`. All 760 source hashes verified before modifications. The protected Windows installation remains Preview 6 (compiled and basic navigation smoke-tested). No Windows installation, Oracle migration, or Docker image change in this round.

## Changes

- Instructor quiz grading detail reads the header and question records in a transaction under the existing enrollment lock, after verifying access and rechecking it after lock acquisition. Returns `grading_revision`, a deterministic SHA-256 fingerprint of the raw header and sorted question rows. The fingerprint is a version precondition, not authentication or a signature. The lock is held only during the detail service transaction; native contention and lock privileges need verification.
- PATCH quiz grading and POST quiz grading release now require `expected_revision` from the most recently opened authorized detail. Both re-read the snapshot under the same lock, recheck authorization and compare the revision before writing. Missing, malformed or stale versions yield `GradingConflictError` (HTTP 409). No automatic retries of the write. A current revision does not override other business rules. Older clients omitting this field must upgrade with the backend. No new table or persisted revision column.
- Grade release validates finite nonnegative final and question marks, their maxima, nonempty question grades, unique question IDs, and official question sum equality to the final mark. Intentional bounded practice total overrides remain permitted. This does not verify completeness against every historical quiz question or reconcile the entire course gradebook. Legacy inconsistent records may require authorized review before release; no silent repair or data mutation.
- Instructor notes validated as text of at most 1000 UTF-8 bytes; review list cannot exceed number of reviewable questions.
- Grading screen submits the revision on review and release, tracks unsaved edits and requires saving before release. Conflicts and uncertain network/server outcomes retain the form and require explicit reload. Reload/navigation to a different attempt asks before discarding unsaved edits. A successful write requires a refreshed snapshot before further writes. Account, quiz and selection generations guard delayed reads and write completion handlers; grading detail and activity evidence resolve independently. Existing separate release confirmation preserved. Queue summary reports attempt counts by grading state, not unique students or official component grades. Previously reviewed long-text feedback is repopulated from the stored grading note.

## Verification

Final cumulative portable backend gate: all 42 groups, 1,220 executions, run in two consecutive isolated batches (905 and 315) after the earlier monolithic command timed out. 23 new revision/service tests plus one HTTP-409 regression. Earlier HTTP-409 mock import identity failure corrected by using the class from the loaded handler; final run passed. Existing 7A and Preview 2 review tests retain their assertions and now supply valid revision fixtures. Frontend 597/597 tests, 114 Vue SFCs, six installer checks. No new dependencies. No schema or judge-worker changes. Frontend additions include four utility behavior tests and three source-integration assertions, not browser end-to-end acceptance.

## Remaining work

Native Oracle multi-session and lock duration tests, browser conflict recovery/confirmation, native production build, full gradebook reconciliation, assignment grading version checks, examination authoring/lifecycle enhancements and upload audit remain pending. Revisions only guard cooperating quiz grading paths; other direct database writers are not covered by this protocol. No claim of full security certification. Compile matching frontend/backend together at Preview 7 consolidated.
