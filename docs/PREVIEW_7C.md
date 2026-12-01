# Preview 7C — Programming practice workbench

Cumulative from Preview 7B, SHA-256 `8302755d8679be2bfc3e7c6bdaa6a01783bb0e7c2575d5083cb6b6c96a502533`. Preview 6 is the protected compiled Windows baseline. No backend, Oracle schema, judge image, or dependency change. Deploy matching frontend/backend together after consolidated Preview 7 because the 7B grading revision precondition still applies.

## Portable console projects

In Web Studio's console workspace, open **Portable console project**. Download an editable JSON project, copy the current project to the JSON editor, or select a JSON file and explicitly apply it after validation and confirmation. The format `EDUSPHERE_CONSOLE_STUDIO_V1` contains only `format`, `language`, `fileMode`, `main`, `files`, `stdin`, `runtimeProfile`, and `cases`. Only the active language and selected layout are exported; dormant helper files in single-file mode and other language/web workspaces are not included. Import replaces the destination language's main and helper source, current input, runtime and local examples, not other languages or web projects. Restore or discard an outstanding protected browser draft before applying a project. No automatic execution or submission, no server persistence or credentials/grade metadata. User-authored source can of course contain private information; review before sharing.

Existing judge limits remain: five flat helper files, 12 KB per helper, 40 KB combined encoded source, 4096-byte stdin and expected output, one to three examples. JSON import/export capped at 420,000 UTF-8 bytes to allow escaping overhead. Only the existing runtime profiles are allowed; data science remains Python-only. The project format is distinct from the existing source ZIP, web-project JSON and examples-only JSON formats. No named persistent multi-project vault is introduced.

## Multi-file starters

All ten supported languages have a standard-profile modular `twice(n)` example with helper source and three public inputs (5, 0, -3) and outputs (10, 0, -6). C and C++ use a helper implementation and header. Other languages use their existing supported flat helper source conventions. Explicit confirmation is required to replace the selected language's current scratch work. These examples demonstrate functions using ordinary stdin/stdout, not authoritative function-signature grading or an instructor starter-project distribution endpoint. SQL-only grading remains out of scope; no direct Oracle execution is added.

## Local examples

Run the full suite or one selected case. Each run replaces the prior displayed results; a single-case run explicitly identifies itself. Stop after current is cooperative: the in-flight request can finish and report, but no further case is dispatched. This is not cancellation of a running Docker process. The existing sequential three-case limit and authenticated throttled scratch API are retained. Changing source, profile, language, mode, cases, account or unmounting invalidates stale results. Expected and actual output are shown; exact comparison reports the first differing line/column in normalized expected text (UTF-16 code-unit coordinates). Exact comparison uses existing CRLF/trailing newline rules. Other comparison modes use their existing logic. Actual output/stderr display is capped at 4096 characters, with a truncation notice; comparison uses full returned stdout. Local comparisons are practice hints, not authoritative official grades.

## Verification

- Baseline ZIP SHA and all 765 manifest entries verified before editing.
- Backend: 1,220 preserved executions in all 42 groups, two isolated batches (905 + 315).
- Frontend: 618 passing tests (21 new), no failures, skips, cancellations or TODOs; 114 Vue SFCs parsed/compiled.
- Installer structural checks: 6/6.
- Trusted built-in starter sources validated by the existing Python project pack/unpack and executed using the existing judge `_program_commands` command catalog on the Linux host, with Go host compiler cache and module network disabled. All ten languages compiled or interpreted; 30/30 expected stdout checks passed. Host execution of bundled examples is not Docker sandbox or Windows native acceptance. No untrusted imported programs were executed in the host verification.
- New frontend tests include round-trip, size and schema/path validation, first mismatch, asynchronous scheduling/stop/staleness, and one source integration assertion. Browser behavior and new production Vite build remain pending.

Remaining planned scope: authoritative function-based assessment, instructor starter distribution, isolated SQL education, richer programming error analytics, named project organization, and native browser/Docker acceptance. No database migration or judge rebuild required by these changes.
