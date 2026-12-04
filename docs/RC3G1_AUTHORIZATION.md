# RC 3G.1 — Authorization and cross-account hardening

Cumulative on RC 3G. Original four Oracle candidate scripts, install and verification SQL, feature flags, and worker deployment are unchanged. This is a development checkpoint, not a certified security release.

## Changes

- Central role permissions now deny unauthenticated, inactive, unknown-role, invalid numeric identity, and ambiguous student/instructor principals. Public endpoints are unchanged. Native DRF route matrix and browser acceptance remain required.
- Assignment content SELECT checks the current offering relationship in the very statement that returns text or binary data; official assignments resolve through the grading scheme and practice assignments through their direct offering. Students additionally require an exact submission-owner predicate. Instructor reads require a current teaching assignment. No unscoped content repository call is allowed. Service-layer role/identity checks precede lookup and returned identifiers are checked. This reduces the authorization-to-read race for this endpoint; it does not claim to eliminate all races in other modules.
- The authenticated browser fetch client rejects redirects on ordinary requests, refreshes, downloads and logout. Direct exact API paths must be used; verify proxy behavior on staging.
- Paired-account native read-only authorization audit across assignments, materials, learning paths, teaching archives, reconciliation and security summary. It confirms five distinct active identities, requires positive controls and reports only case names/statuses. It cannot establish all object access permissions from a status alone and must use a deliberately prepared synthetic fixture.

## Portable checks

From the extracted project root:

```powershell
Push-Location Backend
python -m unittest discover -s security_tests -p 'test_rc3g1*.py' -v
python -m unittest discover -s security_tests -p test_rc3g_operations.py -v
Pop-Location
Push-Location Frontend
node --test src/services/preview6a_transport.test.mjs
Pop-Location
python scripts/rc3g_release_readiness.py --report ../RC3G1_Source_Readiness.json
```

The focused authorization tests execute extracted source functions with synthetic SQLite and mocks; SQLite is not Oracle. Full dependency-backed backend and frontend checks use the existing `scripts/test_backend.py` and `npm run build` workflows. No credentials, .env files or native binaries are bundled.

## Native paired-account audit (optional)

Use only a separately authorized disposable staging instance at localhost. Prepare two distinct synthetic offerings, students A/B enrolled only in their corresponding offering, instructors A/B assigned only to the corresponding offering, an administrator, one existing assignment with a submission by the corresponding student and one published material per offering. Ensure both courses have functioning learning paths, archives and reconciliation before running. Replace the illustrative IDs below with actual synthetic fixture IDs. Do not use real student records. Save as `rc3g1_fixture.json` outside the source directory:

```json
{"student_a":101,"student_b":102,"teacher_a":103,"teacher_b":104,"admin":105,"offering_a":201,"offering_b":202,"assignment_a":301,"assignment_b":302,"submission_a":401,"submission_b":402,"material_a":501,"material_b":502}
```

```powershell
python scripts/test_rc3g1_cross_account_native.py --fixture ../rc3g1_fixture.json --report ../RC3G1_Cross_Account.json --port 8002 --confirm-synthetic-staging-read
```

The program prompts separately for five bearer tokens (never printed or written), contacts localhost without proxy or redirects, performs GET only and does not read private response bodies apart from bounded identity responses. A failed identity stops all object checks. A 403/404 only counts as denial when the full positive-control matrix succeeds; 401 with an intended valid account, 5xx, redirects and network failures fail acceptance. Tokens should be revoked separately after the test. This test is not automatically run by the portable gate.

## Revised sequence

- RC 3G.1: authorization hardening and account boundaries (this checkpoint).
- RC 3G.2: database candidate consolidation, privileges, restore readiness, query/index and concurrency diagnostics.
- RC 3G.3: recovery and incident workflows, distributed security and worker resilience, dependency/deployment and scale readiness.
- Consolidated RC 3G: combined source and complete acceptance evidence, including explicit list of any blocked native gates. No RC 3G.4 or .5.

Migration 35 stays unapplied until separate approval and disposable native rehearsal. Full cross-module write and object-level coverage, Oracle/Redis/Docker, native browser and TLS acceptance are still pending.
