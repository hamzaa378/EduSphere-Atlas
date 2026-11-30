# Preview 4D — Programming assessment authoring and reference diagnostics

Baseline: Preview 4C cumulative source ZIP SHA-256 `32c9220c94908da569c03d9a625f0663fdf7e5059bb105bdc5815f1f2bd2988a`; all 717 manifest entries verified. This is an LMS source-only increment. No live deployment or GitHub push performed.

## Features

- Instructor coding question editor: JSON-array batch import and export-to-editor for up to 20 cases. Validates shape, UTF-8 size, multiline and blank expected output, weights, visibility, alternative outputs, numeric tolerances and unknown fields before applying the batch to the local draft. Explicit confirmation replaces the draft; the existing authorized save endpoint performs authoritative server-side validation. JSON may contain hidden tests: keep it private; no automatic export or upload. The existing line-based alternative editor cannot represent an empty or multiline alternative on its own; use JSON batch editing for those alternatives.
- Duplicate and reorder cases, inspect public/hidden counts and weight totals, and warn about repeated input and missing public examples. Warnings are advisory. Weighted scoring semantics and student-facing public examples are unchanged.
- Instructor-only reference check: validated protocol-3 case outcomes projected as case number, hidden/public flag, configured weight, earned weight and status. Neither expected output, raw stdout, input nor reference source is returned in diagnostics. Legacy judge protocol returns aggregate-only results. Normal student grading retains the existing three-value return contract and aggregate note. No grading or persistence side effects are added.
- Reference source supports the existing validated multi-file project envelope (up to five flat language-compatible helpers, 12 KB each and 40 KB total encoded source); no new language, path, shell or execution permission. Uses the existing saved-question runtime policy. The client timeout for this preflight is now 260 seconds, covering the existing 240-second data-science Docker timeout plus cleanup overhead; upstream server/proxy limits still apply.
- Prevent overlapping save requests and refuse reference checking while the local grading configuration differs from the loaded saved configuration. Discard results when the selected question, session, reference source, helper files or grading configuration changes. The result reflects the server's saved configuration at execution time, not a guarantee that another instructor has not edited it concurrently. Reject invalid Unicode in backend coding configuration.

## Verification

Portable gate: 1,085 backend executions (10 new tests plus four previously omitted existing instructor reference checks), 511 Node frontend tests (10 new tests), 112 Vue SFCs compiled, six installer structural checks. Judge protocol tests mock Docker; authorization tests use isolated service methods. Native Docker, live Oracle, full Vite production build, and browser interaction remain deferred. No database, Docker worker, runtime dependency or schema changes. Retain migration 34 and the previously verified 76 tables. Do not rerun the installer on the existing schema. No private .env files or generated dependencies included.

## Remaining work

This is a programming authoring and diagnostics increment, not completion of all Preview 4D goals. Explicit per-question runtime pinning, function-harness authoring, isolated SQL assessment design, richer assignment reference diagnostics, performance assessments, advanced partial-credit policies, native concurrency/attempt locking verification and UI acceptance remain open. Existing multi-file student execution is preserved, not newly certified. Preview 4E will extend Web Studio.
