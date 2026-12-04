# RC3-D — Academic integrity and outcome quality

## Scope

Cumulative college LMS checkpoint based on RC3-C. No Oracle DDL, grants, official grading procedure changes, judge changes, or mandatory dependency changes. RC2 HF1 remains the protected Windows baseline. Existing course/program outcome plans, program reports, grade publication approval and amendments, attendance, registration and prior optional candidates remain intact. This release does not make institutional ERP changes.

## Published course quality report

`GET /api/academic-suite/offerings/<offering_id>/published-quality/`

Requires the existing academic extension (`EDU45_ACADEMIC_ENABLED`), a saved current course outcome plan linked to the current program revision, and an authorized instructor or administrator. Uses existing reconciliation including linked submission and best eligible quiz evidence. The private collector rejects duplicate or unexpected enrollment/component pairs, over 200 eligible enrollments, over 200 components, or over 10,000 grade cells. No partial whole-course report. Duplicate learners are rejected. Existing 50-enrollment reconciliation page API remains compatible.

A learner is assessed for a CLO only when the course grade row exists, the enrollment passes reconciliation, and all mapped components have valid positive-weight evidence. The score is the equal-weight mean of each mapped component's marks divided by its maximum (not the official gradebook weighting). Attainment = 100 * number meeting the saved threshold / number assessed. Coverage = 100 * number assessed / ENROLLED or COMPLETED roster size. No imputation, no treating missing as zero. Zero-weight formative components do not count. A mapped zero-weight component excludes the learner from that CLO. Report identifies unpublished-ready and blocked enrollments, category-level expected/missing/review/advisory/published-valid cells and blocker counts. Counts are diagnostic, not individually identifying reports. Attainment statistics suppressed below 5 assessed learners; entire grade distribution suppressed when any represented grade bucket has fewer than 5 learners. This is not a general anonymization or differential privacy guarantee. Reports contain no individual student or enrollment identifiers. Saved mapping revisions are checked again after collection. The component evidence query is one SQL statement; preceding roster, mapping and scale reads are separate statements. No claim of a transaction-wide historical snapshot or accreditation evidence; native Oracle read consistency/locking still requires review. Published grade means an existing COURSE_GRADE row whose grade code agrees with reconciliation, not independently verified publication history or timestamp.

Instructor/admin outcome editor displays report and allows aggregate JSON evidence download. Private evidence is not an official certified transcript. Existing historical program snapshot workflow is not modified.

## Private CSV comparison

`POST /api/academic-suite/offerings/<offering_id>/grade-comparison/` accepts exactly `{"csv":"enrollment_id,component_id,marks_obtained\n1,2,3.50"}`. Exact header, 1–200 unique records, 32 KiB UTF-8 cap, positive identifiers, nonnegative decimal up to two places. Any out-of-course enrollment/component rejects the entire request, without partial disclosure. Staff-only scoped, no-store. Reports matching, differing, missing, over-maximum or evidence requiring review; no imports or mark writes. The instructor Academic Suite accepts pasted CSV; this is not a general-purpose import or commit path. Official corrections remain in the existing amendment workflow.

## Fixed-form item quality

`GET /api/quizzes/<quiz_id>/item-quality/` is staff-only, no-store. Rejects configured question draw/subset forms; uses latest submitted released attempt per currently ENROLLED/COMPLETED learner, excluding future/null releases. Requires exact current question IDs, maxima and total marks. Malformed/incomplete attempts are excluded, not imputed. Cap 200 learners, 2–100 questions, 20,000 grade rows. At least 10 complete learners for statistics. Normalize each item by its maximum; corrected item-rest Pearson correlation uses the sum of other normalized items, Cronbach alpha uses normalized-item variances and total variance. Undefined statistics return null; negative estimates are retained. Current form compatibility does not prove historical question wording was identical. No raw responses, source, keys or identities returned. These are advisory diagnostics, not evidence of validity, causality, or a suitable grading threshold. Existing question-statistics endpoint unchanged. Question Bank provides a separate button for this report.

## Verification and activation

Portable cumulative backend and frontend suites, focused policy, DRF permission and SQLite-adapted relational checks are included. Native Oracle/Docker/Redis/browser acceptance not performed. `scripts/test_rc3d_quality_native.py --help` prepares an explicit loopback staging test: three routes each for authorized instructor, unrelated instructor and student, no academic writes. Requires a current saved course outcome plan, fixed-form quiz, eligible CSV cell and three valid staging access tokens; the unrelated instructor must not own either selected resource. Report contains only Boolean results. No credentials written. Do not run against a protected installation without staging verification.

## Remaining RC3-D work

Dedicated gradebook hierarchy and category weights, excused mark policy, authoritative formative/summative model, delegated grading and independent second-marker evidence, question/rubric-level outcome mappings and published-only program rollups, full historical snapshots, gradebook import commit, appeals improvements and live publication/concurrency acceptance remain outstanding. Current aggregation reuses saved component-level CLO/PLO mapping. No new candidate schema is introduced in this batch; three earlier candidate tables remain unapplied.
