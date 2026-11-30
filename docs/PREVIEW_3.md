# EduSphere Atlas v1.0.0-preview.3

Preview 3 improves assessment authoring and suggested coding marks while keeping the same 76-table Oracle database. **Existing installations must not rerun Database/install.sql.** All database source files are unchanged. The repository remains a clean fresh-install distribution, with no historical migration runners.

## Coding evaluation

- Exact text (normalizes CRLF and trailing newlines), ordered whitespace-separated tokens, unordered tokens (multiset: duplicates and case matter), and numeric comparison.
- Numeric mode accepts only finite decimal/scientific-notation tokens of the same count and order. Default absolute and relative tolerances are each 1e-6; each can be zero or between 1e-12 and 0.1. For each pair, `abs(actual-expected) <= max(abs_tol, rel_tol*max(abs(actual),abs(expected)))`. Values must be at most 1e100 in magnitude; underflow to zero from a nonzero literal is rejected. Uses floating point, not arbitrary-precision equality. Choose exact text when precise decimal representation matters.
- Multiple accepted output strings still work. Weighting determines suggested marks, with the instructor retaining the existing adjustment and review workflow. Each coding question's editor shows the contribution of each test to the suggested mark.
- New worker protocol 3 reports bounded per-test outcome categories to the backend; the backend validates outcome counts and weighted totals against the configuration, then stores only aggregate diagnostic notes (no hidden test inputs, expected outputs or case-by-case verdicts in student-facing data). Protocol 2 remains valid for exact/token/alternative output tests, not new modes; the legacy worker without a version is supported for exact-only configurations. Unsupported protocols fail closed, not as zero marks.
- Existing public sample previews show comparison settings. The assignment sample match indicator is advisory; isolated server grading remains authoritative.
- All algorithms are judged on configured behavior; finite tests are not proof of correctness. No LLM analysis or new persistent rubric schema is introduced. Numeric tolerance and unordered token modes must be chosen only when the question permits them.

## Bulk import

Edit staged rows through an MCQ/true-false form or a JSON editor for advanced coding configuration, then revalidate. Download a staged batch for reuse (contains answer keys; keep private). Existing removal, duplicate management and transactional import checks are retained. A question already used by an assessment or referenced by protected history cannot be deleted. Limit 50 per batch; no silent partial import. Single-choice selection is preserved when an earlier answer option is removed. No full saved-bank answer-key export is added.

## Upgrade and judge acceptance

Create a separate project folder and copy private `.env` files from Preview 2 locally; install dependencies and run `python scripts/test_install.py`, `python scripts/test_backend.py`, and the frontend tests/build. The 76-table database is unchanged.

On Windows with the root `.venv` installed and Docker Desktop running:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build-Judges.ps1 -TeachingLibraries -DataScience
```

The builder creates new tags, runs 18 standard native scenarios (10 actual language executions plus 8 grading/diagnostic scenarios), then six teaching-library and one data-science scenario when selected. No old tags are removed and no private configuration is edited. The smoke runner uses fixed trusted programs and restricted Docker options; it is not a security certification. Test reports are written outside the repository to Downloads. Only after successful native checks set in private `Backend/.env`:

```ini
QUIZ_JUDGE_ENABLED=true
QUIZ_JUDGE_IMAGE=edusphere-quiz-judge:atlas-preview3
QUIZ_JUDGE_LIBRARIES_ENABLED=true
QUIZ_JUDGE_LIBRARIES_IMAGE=edusphere-quiz-judge:atlas-preview3-libs
QUIZ_JUDGE_DATA_SCIENCE_ENABLED=true
QUIZ_JUDGE_DATA_SCIENCE_IMAGE=edusphere-quiz-judge:atlas-preview3-ds
```

If an optional profile fails or is skipped, do not activate its new tag. Disable that profile or retain the previous configuration for old supported comparison rules. In particular, existing Python assessment routing selects the data-science image when enabled, so a successful standard build alone is insufficient if DS remains enabled with an old worker. Teaching libraries are available as a scratch runtime profile; this release does not change official assessment image-selection policy. To test the backend against the configured image, from Backend run `..\.venv\Scripts\python.exe scripts/phase66_judge_smoke.py`; the updated smoke accepts aggregate diagnostic notes. Start via the existing launchers. The native smoke does not touch Oracle.

## Remaining scope

Persistent exam accommodations, complete instructor rubric expansion, broader resource organization, general section transfers, and optional ERP features remain outside Preview 3. No new database migration. Native Docker image builds, live Oracle writes, fresh installation, and browser acceptance remain pending for Preview 3 until tested on the target machine. Retain Preview 2 as a verified fallback; newly authored numeric/unordered configurations require Preview 3 and its compatible image.

## HF2 verification update (2026-11-30)

The operator supplied Windows console evidence of 1,022 offline backend executions, 6/6 teaching-library and 1/1 data-science native scenarios passing. The previous HF1 standard judge result was 18/18. All five HF2 patch files are already included in the uploaded source. The operator also reported administrator, instructor and student login and Web Studio working. Remaining live assessment UI tests are deferred. See [package verification](PACKAGE_VERIFICATION.md#hf2-github-source-consolidation) for the separate clean-source checks. No Oracle migration is needed; do not rerun the fresh installer on an existing database.
