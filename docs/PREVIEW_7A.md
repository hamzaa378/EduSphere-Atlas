# Preview 7A — Quiz write and grading concurrency hardening

## Protected baseline

Preview 6 GitHub source SHA-256: `821671168c5d245eb065278f1406b24280e35ec6261aba984e7ae4510e9a92b4`. All 758 baseline manifest entries verified. The supplied Windows evidence archive `Atlas_Preview6_Evidence_20261201_155111.zip` has SHA-256 `e34d6e2d9eb92fd51d55c611e728e1699c4922053429165d3e6e2c7fe6854c17`, 27 members, intact CRCs. Summary and individual logs show 1,167 backend executions, 590 frontend tests, 114 Vue components, six installer tests, 116 production files, Django check and Oracle application-account read-only preflight PASS. Native judge receipts contain 18/18 standard, 6/6 teaching libraries and 1/1 data science results. User confirms basic sign-in and navigation. Owner-level Oracle audit and exhaustive live workflows remain unverified. No claim that the evidence represents independently witnessed native execution.

## Changes

- Quiz autosave checks ownership before acquiring the attempt row lock, then checks ownership and state again while locked. This prevents unauthorized requests from needlessly locking another student's attempt through this service.
- Legacy response option append joins the same transactional lock protocol as replacement/autosave, re-reads the response, validates choice-question type, quiz membership and selected pool membership, and disallows a second single-choice option. Identical option append is a no-op while the attempt remains writable. The response contract is unchanged.
- Choice replacement validates positive integer option identifiers before conversion, rejects lossy inputs, and bounds selected option list length by available options.
- Finalization obtains the same attempt lock, checks the state again, and commits submission and activity audit together before calling the potentially expensive judge. Expired/closed attempts may still finalize saved responses. Unknown states fail closed. A grading failure preserves the committed submission and returns the existing RETRY_REQUIRED status without private grading details. Duplicate finalization remains a business-rule error rather than replay success.
- Grade release uses the existing enrollment lock used by manual review and automatic grading. Review and release recheck course ownership after acquisition; missing course contexts fail as not found. Release rechecks grading status before writing. This serializes cooperating service paths; it does not provide optimistic version conflict detection for successive edits, nor lock all instructor membership changes.

## Verification and limitations

29 new portable service tests (mocked repository state transitions, lock-order and transaction boundaries, authorization, legacy option rules, malformed input and grade review/release). First full cumulative run passed 1,194 backend executions. After final two autosave tests and guard changes, 40 discovery groups (1,184 executions) completed with no reported failure; the outer command timed out before the final answer-key suite finished, so that suite was run separately with 12/12 passing. Final combined verified count: 1,196. Frontend 590/590, Vue 114/114, installer 6/6. No new dependencies. Database and Docker judge sources unchanged. Python AST and archive manifest verified separately.

No native Oracle concurrency or live browser testing of 7A, no production Vite build in this round. Continue using Preview 6 as the protected installed baseline. Remaining work includes native concurrent autosave/submit and review/release tests, stale instructor edit detection, assignment submission and upload safety audit, authorization coverage and broader judge isolation review. No migrations or database changes required by this source update.
