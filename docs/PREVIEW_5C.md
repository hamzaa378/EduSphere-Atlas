# Preview 5C — Academic analytics and performance optimization

Cumulative update from Preview 5B (SHA-256 `c5118a2ef48f0ceaebf6ce4677795d0627c475cf0a34c41ef9ff839b94cd93b7`). All 732 baseline source hashes matched. No new dependencies, database migration, or judge changes.

## Course assessment reporting

The new authorized read-only endpoint `GET /insights/offerings/<offering_id>/assessment-report/` returns three bounded aggregate reports. It rejects students before database access and checks instructor offering ownership. Existing private/no-store response headers apply.

- Assignment participation: current distinct enrolled learners with at least one submitted/late/graded/returned submission record; resubmissions count once per learner. Finalized group submissions represented by individual records are included. Draft-only learners are not counted as submitted; the complement is not an overdue-work count. Zero enrolled learners means no applicable percentage. Latest 100 assignment IDs, with explicit truncation.
- Quiz score distributions: submitted attempts in the trailing 84 days, by quiz and practice/graded scope; recorded final marks divided by the stored grading maximum, with bands [0,25), [25,50), [50,75), [75,100]. Missing scores excluded, recorded zero retained. Includes provisional grades and retakes, not official marks or unique-learner attainment. Latest 100 quiz IDs, with explicit truncation.
- Question difficulty: observed mean and full-credit percentage from valid stored question-grade snapshots, grouped by quiz and question (including actual graded variants). Top 100 groups by response count, deterministic ties. Not a causal difficulty estimate. Both new score reports suppress score statistics for fewer than three distinct scored learners; aggregate activity counts remain visible. This is limited suppression, not a formal privacy guarantee. Existing reports are separate.
- One authorized report performs three bounded aggregate reads after access checks, rather than making separate queries for each assessment. Assignment and quiz lists are bounded before joining their fact tables. Separate SQL statements do not guarantee an identical read snapshot during concurrent writes.
- Vue report panel offers scope filtering, pagination/search through the existing DataTable, score-band visualization, and CSV exports with formula escaping and truncation metadata. CSV covers the loaded rows for the chosen practice/graded scope, not the table's current page/search. No identities, raw responses, answer keys, source code or test cases in the new report.

## Optimizations and correctness

- Historical question-format, tagged-topic and weekly-topic averages now use the question grading snapshot maximum (`QUIZ_QUESTION_GRADE.MAX_MARKS`) instead of the current quiz attachment maximum. Removes a mutable attachment join from each of those three aggregate queries. Weekly attempt report now allows 26 buckets because a trailing 84-day interval can intersect 13 ISO weeks and two assessment kinds.
- Integrity observations choose the most recent 100 scoped attempts (deterministic tie-breaker) before joining activity logs. The page fetches this optional audit only on demand; initial request count remains six because the new assessment report replaces the previously eager audit call.
- Dashboard reports render as each succeeds rather than waiting for all requests. Refresh, course and account changes invalidate earlier responses; no cross-account caching. Failed schedule is not represented as empty schedule.
- Shared DataTable computes search text once per reactive rows/columns snapshot, and sort normalization once per row per sort rather than twice per comparator. Flagged audit ordering uses linear predicate filtering instead of repeated membership scans. Synthetic numeric sort on 5,000 deterministic rows: 109,452 old key evaluations versus 5,000 new evaluations, identical sorted order. This counts operations, not measured latency; no Oracle execution plans or browser profiling have been run.

## Verification and remaining work

1,136 backend executions (14 new tests and nine newly included legacy analytics tests); 551 frontend tests (six new utility tests); 113 Vue SFCs parsed/compiled; six installer structural checks. No full Vite build, live Oracle or browser verification, Docker execution, Windows deployment or GitHub push. Remaining: programming error-category analysis requires persisted trustworthy outcome evidence; attendance/performance relationship analysis, topic longitudinal privacy improvements, individual trends and richer server-side report pagination remain open. Preview 5D is the UI/accessibility consolidation before the planned full Preview 5 compilation.
