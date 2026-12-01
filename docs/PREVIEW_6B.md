# Preview 6B — Backend query batching for student planning

Protected Windows baseline: Preview 5 consolidated. Development base: Preview 6A source archive SHA-256 `ea1dc390fdb39c3a0c6025925b195f52fcdafb5c982ff648dc09fa471eb78ba8`; all 748 manifest entries verified before modification.

## Implementation

- Schedule: retrieve the database-derived course scope once, then batch assignment, quiz and examination activity reads into three bound queries instead of three per offering. `ROW_NUMBER()` partitions by offering, retaining each course's first 150 records plus an overflow sentinel for each activity family. Overall 250-event limit and truncation reporting retained. Quiz and exam ordering now has a deterministic ID tie-breaker when dates coincide. Quiz open/close filtering uses one request-local clock value.
- Practice recommendations: batch both existing practice queries across at most 12 authorized courses, retaining the first 40 candidates per course and activity family before participation filtering, the original ranking rules and maximum 12 suggestions. Existing participation subqueries are retained; no new caching or authorization shortcuts.
- Deduplicate enrolled offering IDs at the database before the 100-course limit. Bound all offering IDs and student IDs as query parameters. Validate result scope and per-course ranks, accepting integral Oracle NUMBER values but rejecting malformed, fractional, duplicate and out-of-scope ranks.
- Preserve effective individual assignment deadlines, including latest-revision grant/revocation semantics, before filtering and ranking. Preserve role restrictions, no hidden tests/answer keys/marks, assignment practice distinction and existing response shape.
- Frontend version metadata updated to preview.6b; no frontend behavior or dependency resolution changes.

## Query-count contract

The portable mocks demonstrate three activity queries for schedule and two for recommendations regardless of nonempty course count within existing limits. For six courses: schedule 18 -> 3 and recommendations 12 -> 2, excluding course-scope lookup and separate submission-evidence enrichment. For 100 courses the schedule changes 300 -> 3. For 12 courses recommendations change 24 -> 2. Empty course scope performs no activity queries. These are application-level database call counts, not measured Oracle CPU, physical reads, execution times or end-to-end latency. Partitioned ranking may require sorting a larger combined population; native Oracle execution plans and workload measurements are required to establish performance improvement. Existing per-course row budgets remain, so this is not a reduction in the maximum number of rows retrieved.

## Verification and limits

Eight new targeted tests exercise query count/binds, effective dates, per-course and global bounds, scope/rank validation, numeric conversion, quiz windows/exam times, empty scope and recommendation ranking. Five legacy recommendation tests were repaired/adapted and added to the cumulative runner (previously omitted); existing schedule tests were updated to reflect the partitioned query contract and include rank metadata. These are portable tests with mocked database results and SQL-shape assertions, not actual Oracle execution. No schema, migration, Docker worker or new dependency changes. Windows build, native SQL correctness and performance, live academic workflow acceptance, owner audit and native concurrency testing remain pending. No database changes or GitHub push performed.

Final portable gate: 1,157 backend executions, zero failed groups; 567 frontend tests, zero failures/skips; 114 Vue SFCs; 393 Python syntax checks; six installer structural checks.
