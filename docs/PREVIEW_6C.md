# Preview 6C — Progressive course workspace loading and request cancellation

Protected Windows baseline: Preview 5 consolidated. Source base: Preview 6B SHA-256 `ac12c1583bed0d84f7b6d0131fa1a8632f3411530bf17cf5df4a3d5bbd6ddcad`; 750 original manifest entries verified.

## Changes

- Preserve sequential offering and grading access checks, including student enrollment-required behavior. Render course header and navigation immediately after both succeed; do not wait for all activity lists.
- The hero requests assignments, quizzes and materials. Other activity lists (announcements, sessions, exams, student attendance and staff roster) load on demand according to selected tab and role. Direct tab links prioritize their prerequisites. The staff assignment/community/roster and attendance-recording dependencies remain explicit.
- A workspace-local coordinator deduplicates pending section reads and reuses successful data while the same workspace generation remains mounted. Failed reads have an explicit retry, independent of successful reads. The selected tab waits for its own required lists, preventing false empty data and disabling dependent editing until they load. Hero distinguishes loading deadlines from unavailable deadlines and zero records.
- Scope resets, logout, account change, full refresh after existing write workflows and unmount abort the workspace reads, clear data and invalidate old response handlers. HTTP client avoids dispatch when a signal is already aborted. Other callers retain existing coalescing when no signal is supplied. Cancellation does not guarantee that a server-side query already started will stop.
- No persistent cache, polling, prefetching of unrelated lists, new dependencies, backend logic changes or Oracle/Docker changes. Existing full refresh after writes is intentionally preserved to avoid stale grading or enrollment metadata. No changes to access-control rules.

## Request-count model

Previous initial parent workspace: two access reads plus seven activity-list reads (nine total) for student/instructor/admin. New overview: two access reads plus three hero activity lists (five total): four fewer activity requests, 57.1% fewer activity reads, 44.4% fewer parent reads. Direct tabs can request additional lists. Visiting every tab still requires the relevant lists; these counts exclude child component requests, shell calls, retries and refreshes. Test coordinator demonstrates no duplicate reads within one generation, independent completion and cancellation. No native browser latency or memory benchmark; production Vite build deferred. Portable component compilation does not establish live UI behavior. Full cross-module API cancellation, table virtualization, search debounce and Web Studio performance work remain open.

## Verification

Portable checks: 1,157 backend executions, zero failed groups; 577 frontend tests, zero failed/cancelled/skipped/todo; 114 Vue SFC checks; 393 Python syntax checks; six installer tests. Ten new frontend tests cover tab plan/role dependencies, pending and completed reuse, independent completion, selective retry, stale account/cancel suppression, new-scope isolation, pre-aborted HTTP and cancellation before late success/401. One older source assertion updated to match new section state representation. Existing Preview 5 compiled app and GitHub release untouched. No native build or Oracle owner audit performed in this round.
