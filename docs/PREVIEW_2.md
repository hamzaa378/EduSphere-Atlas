# EduSphere Atlas v1.0.0-preview.2

Repository: https://github.com/hamzaa378/EduSphere-Atlas

This release keeps the 76-table schema. No migration is needed. For a fresh database use `Database/install.sql`; never run it on the current database.

## Authoring and assessment

- Default Core navigation; switch to All tools to access the institutional and productivity workspaces. This changes presentation only.
- Question import: paste or upload CSV/JSON; automatic read-only preview, row-specific errors, remove rows before saving, skip possible duplicates or deliberately retain copies. CSV headers can be reordered, topics are optional, choices A–L can be used, multiple answers can be separated by semicolons (A;C), and TRUE/FALSE without option cells creates true/false questions. Broken CSV quoting or malformed JSON must still be repaired in the source. Each transaction is bounded to 50 questions, 250 KB file input.
- Remove the most recent import or select unused questions to remove from the bank. Only author-owned, unattached questions without responses, grades, version lineage or stored assessment-draft references can be deleted. This is a real delete of the question and its authoring keys; an audit record remains. Removal is all-or-none and needs confirmation. Native Oracle privilege, JSON_TABLE, lock and rollback behavior must still be tested. Historical/attached questions are protected, not silently cascaded.
- Batch attachment allows up to 50 ready authorized questions of any type for ordinary quizzes; existing practice subset pools still accept single-choice only. Official subset pools now permit single-choice, multiple-choice and true/false with fixed per-type allocations and equal maximum raw marks. Difficulty equivalence is still an instructor judgment.
- Coding: weighted behavioral tests grade the output, not similarity to a reference program. More than one algorithm can get full marks. Instructors may set `accepted_outputs` (up to eight additional strings) and `comparison: "tokens"` (ignore whitespace only, preserve token order and case). Default is exact output with line-ending normalization. The editor supports one-line alternatives; JSON also supports multiline alternatives. Blank output is a legitimate expectation. Public examples expose only explicitly public cases. This is not static semantic proof, AI-based logical analysis, or performance equivalence.
- Official quiz coding results remain pending instructor review before student visibility or component-mark synchronization. Instructors inspect code and accept test-derived marks or adjust individual coding marks with feedback within the question maximum. Long-text grading requirements remain. Existing reviewed/released results are retained. Official coding assignments continue using test-based suggestions and the existing manual rubric/gradebook workflows. Practice assignment points retain their existing automatic behavior.

## Rebuild the optional judge

Use Docker Desktop running Linux containers. From repository root:

```powershell
docker build --tag edusphere-quiz-judge:atlas-preview2 .\Backend\quiz\judge
```

Set `QUIZ_JUDGE_ENABLED=true` and `QUIZ_JUDGE_IMAGE=edusphere-quiz-judge:atlas-preview2` in private `Backend/.env` only after the image builds. For optional data science or teaching-library images, rebuild using `--build-arg ATLAS_JUDGE_BASE=edusphere-quiz-judge:atlas-preview2` and the corresponding Dockerfile; configure their image tags separately. An older worker may still grade exact-output configurations, but cannot grade new alternative-output or token-comparison tests: the backend rejects the old worker protocol instead of storing an incorrect mark. No host execution fallback is added.

## Acceptance status

Offline unit/source tests do not establish native Oracle, browser, Docker or fresh installation correctness. Preserve the working Phase 75 HF1 directory, test using the existing synthetic Stage 34 database, and verify import, removal/rollback, official mixed forms, coding suggestions, manual review and grade visibility before treating the release as stable. Persistent exam accommodations and the deferred ERP-style workflows are not implemented in this preview.
