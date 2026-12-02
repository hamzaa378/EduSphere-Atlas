# RC1-C — Programming evaluation integrity and opt-in case isolation

Cumulative base: `EduSphere_Atlas_v1.0.0-rc.1B_LMS_Source.zip`, SHA-256 `126fb3b5b8c1ca786e43d492940fd43f6b8be93f88f9ca44806a77cf30f75719`. Protected Windows baseline remains Preview 7. No Oracle schema, grant, migration, judge image or worker changes. No new dependencies.

## Corrections active by default

- All Docker client invocations share the same existing restricted command configuration; explicit UTF-8 encoding/strict decoding prevents Windows locale corruption. Timeout and transport failures are retryable infrastructure failures. Best-effort named-container cleanup is attempted on timeout or launch/decode errors. No shell, mounts or client-controlled image selection.
- Grade and scratch JSON responses reject duplicate fields, nonfinite JSON constants, non-object responses and malformed/oversized responses. Response size checks apply **after** subprocess capture; they are not streaming host-memory limits. Legacy aggregate grade reports must have a feasible weight for the claimed passed-case count. Protocol 3 case-by-case consistency checks remain authoritative for legacy batch execution.
- Authoring validates stdin against the actual worker's 4096 UTF-8 byte limit; expected outputs retain the 8192-character limit and 32768-byte worker limit. The browser's batch authoring validator now rejects oversized multibyte inputs before upload.
- Host `quiz/project_bundle.py` previously lacked TypeScript although the worker and frontend supported it. The host is now byte-identical to the existing worker validator; single-file and multi-file TypeScript source is accepted through normal authenticated APIs subject to assessment language policy. A regression check prevents future host/worker validator divergence.

## Opt-in isolated authoritative grading

`QUIZ_JUDGE_ISOLATED_CASES=false` by default. If explicitly enabled in the server's private `.env`, both quiz and assignment coding grading use host-side comparison. The server launches a fresh existing scratch-mode judge container per case, with only `{mode, language, code, input}`. Expected/alternative outputs, weights, hidden flags and other cases are not transmitted. Host comparator semantics match protocol 3 (exact newline normalization, tokens, unordered multiplicity, numeric tolerances). Weight accounting and instructor-only per-case diagnostic sink reuse the normal report validation and score calculation. Student notes contain aggregated results, not raw stdout, stderr or expected values. Do not infer that all hidden information is protected: the current case's input is necessarily visible to the student program; aggregate results remain observable. This reduces exposure and cross-case writable state, but is not a proof of malicious code isolation.

Each case may compile independently, raising latency and reducing the maximum feasible number of expensive compiled cases. The shared dispatch budget is 90 seconds standard / 240 seconds DS, excluding bounded best-effort cleanup and process startup/host overhead. Exhaustion, malformed/inconsistent replies, launch failure, execution infrastructure failure or a later inconsistent compile failure raise JudgeUnavailable. No partial grade or fallback to batch mode on failure. A first-case compile error retains zero/compile-error behavior. The existing worker's verdict taxonomy is unchanged; Python syntax errors may still be runtime failures. DS selection remains the existing server-side policy; teaching-library scratch remains separate. Distributed rate limiting, streaming response caps, isolation against a hostile same-UID process, function-signature grading, SQL assessment, and durable verdict persistence are outside this implementation.

## Native gate (not executed in source environment)

After consolidated RC1 Windows compilation and before activating isolated grading, run from the RC1 project root using the installed virtual environment:

```powershell
& .\.venv\Scripts\python.exe scripts/test_isolated_judge_native.py --image edusphere-quiz-judge:atlas-preview3 --report isolated_judge_native.json
```

19 fixed scenarios, 26 case outcomes: ten languages, three-case TypeScript multi-file program, weighted partial score, numeric/alternative comparison, unordered multiplicity, UTF-8, runtime and compile failures, cooperative worker time limit and benign file state independence. The report includes timings and expected/actual outcomes, not user submissions. This is a standard-profile functional gate, not a penetration test; optional DS mode and maximum-size compiled assessments require separate native timing/acceptance. Existing 25 native judge and 30 starter checks should still run. Do not enable isolation on live academic submissions until this gate and workload timing checks pass. The `--prepare-only` option validates fixture definitions and produces `PREPARED_NOT_EXECUTED`, not native acceptance.

## Portable verification

New backend unit tests mock the Docker subprocess and cover answer-key omission, unique container names, command restrictions, response consistency, deadlines, timeout cleanup, UTF-8, comparator behavior, legacy weight feasibility and ten-language host validation. New frontend regression checks multibyte stdin authoring. No student code executed on the host. Existing Preview 7 native image acceptance is historical evidence, not RC1-C verification. Native Oracle concurrency and browser acceptance remain pending.
