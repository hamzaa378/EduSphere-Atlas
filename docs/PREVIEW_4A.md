# Preview 4A — Core LMS improvement pass

Baseline: Preview 3 HF2 GitHub source SHA-256 `18a7d5bf2574dbb4aff3ff5c5a1e2c24c164ced4c062b72e5284ad5da7b95886`. The product scope is teaching, learning, assessment, feedback and course administration. No new ERP functions.

## Implemented

- Course delivery readiness: assigned instructors and administrators can explicitly request an advisory report from the course Overview tab. Reports count drafts, published and future-scheduled modules, lessons and content suggestions (missing outcome, empty module, blank content/link, unresolved prerequisite). Report is limited to the existing authorized learning path (100 modules, 5,000 lessons), no writes, no learner identities or grade information, no lesson bodies or resource URLs returned. Scheduling uses the existing local-naive class time convention; not a publication gate.
- Chained module prerequisites: a descendant remains locked if any prerequisite ancestor is locked, even if a previous completion record still exists. Missing or cyclic prerequisites fail closed. Locked lesson body and resource are redacted as previously; completion records are preserved, and recorded completion totals are not reinterpreted. Existing completion service uses the corrected path to check eligibility.
- Course resource discovery: title search and material-type filter, count of visible/total rows. No new upload or resource storage mechanism.
- Assignments: combined practice/graded, format (text/file, coding, web project), title filters. Grading Center links directly to the existing assignment review panel; only an instructor and an assignment in that offering's authorized list can trigger review. Existing review APIs continue enforcing permissions.
- Quizzes: explicit practice/graded and title filters. Existing readiness and grading controls are retained.
- Web Studio: local examples now support exact, whitespace-insensitive, unordered-token and numeric comparisons (existing default tolerances). Inputs and expected outputs have a 4,096 UTF-8 byte limit; at most three examples. Entire batch, source, language and profile are captured before requests, and results are invalidated when edits or session changes make them stale. Running request is not cancelled server-side. These examples are advisory, not official grades.
- Course navigation: protect against overlapping course/authentication loads; clear stale records, capture the requested offering, and respect the URL tab on course changes. Grade entry: guard asynchronous submission-version selection against changed student/component and clear stale mark previews.

## Compatibility and verification

No changes to Database/, Docker worker or images, existing migrations, Oracle tables, runtime selection policy or dependency versions. The 76-table Migration 34 baseline is retained. Frontend package version is updated. Do not run the fresh installer on an existing database. Keep private `.env` files outside Git; retain existing judge image tags. This is a cumulative clean source package, not a production deployment.

Independent portable checks: 1,030 backend executions (including repeated legacy checks), 478 frontend tests, 110 Vue SFC parse/compile, 6 installer structural checks, 383 Python syntax checks. Eight new backend and eight new frontend tests; frontend wiring checks are source contracts, not browser automation. Previous native judge and login results are inherited, not rerun. No live Oracle, Docker, full Vite production build, or browser acceptance run in this pass.

## Still open

This is the first high/very-high-priority pass, not completion of all roadmap items. Persistent assignment draft/version policy expansion, advanced grading and rubrics, question-bank authoring, additional assessment/question types, official runtime selection, function/project grading expansion, gradebook enhancements, collaboration, analytics and full UI automation need separate implementation and compatibility checks. Existing features in these areas are retained. No schema changes are proposed here.
