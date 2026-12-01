# Preview 6A — API integration and transport reliability

Based on the Windows-compiled Preview 5D source (SHA-256 `7d0deffcc92a7ca3818300be1c5a67f32c2352d374eebf7258ed0f8ea1081617`). See [consolidated evidence](PREVIEW_5_CONSOLIDATED.md). This is a separate development candidate, not a replacement for the working Windows build.

## Changes

- Shared JSON and binary clients reuse already rotated access tokens on delayed 401 responses, rather than starting unnecessary additional refreshes. The existing single-flight refresh and one-retry limit remain.
- Explicit access-only token changes invalidate pending responses. In-flight identical default GET requests share only within the same account/token generation; GETs with other options remain separate. No persistent cache or mutation coalescence.
- Preserve DRF response objects and their authentication and throttling headers while retaining the application's JSON error envelope. No changes to custom application exception handling.
- Application package version updated to preview.6a; dependency versions and integrity fields unchanged.

## Verification

Portable: 1,144 backend executions (four new), 567 frontend tests (six new), 114 Vue SFCs, six installer checks. Targeted tests simulate late 401s, concurrent refresh, account switches, custom GET options and DRF response metadata. Full backend rerun after initial time limit passed. No Oracle or Docker source changes. No new dependencies or database migration.

No Windows production build, live session-race acceptance, real DRF HTTP integration, owner audit or performance profiling was conducted in this round. Refresh reductions are demonstrated in deterministic mocked transport tests, not measured production latency. Existing retry policy, including one retry of a 401 mutation, is unchanged. Further work: session bootstrap races, refresh failure classification, authorization regression, Oracle execution plans, request cancellation, and broader UI integration.
