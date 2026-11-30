# Preview 5B — Collaborative learning and course discussions

Cumulative source update from Preview 5A (`2296f7738cc3225810ea2f900a85eb13f43911af56fb8d2717eaeb56adfc2fd9`). All 729 baseline source hashes verified. LMS scope only; no schema migration, new runtime dependency or Docker judge change.

## Discussions and Q&A

- Community overview now fetches 50 root topics independently of replies. Each topic carries a course-scoped reply count. Up to 200 recent replies to those topics provide a bounded preview, rather than sharing a limit that could omit root topics.
- Two additive read-only endpoints, `GET /collaboration/offerings/<offering_id>/topics/?before=<id>` and `GET /collaboration/offerings/<offering_id>/topics/<post_id>/replies/?after=<id>`, retrieve older topics and successive reply pages (50 each). Existing course membership/ownership authorization applies; a reply page must belong to a root in the specified offering. Cursor IDs are validated and bound. The UI deduplicates appended pages. Root ordering is by descending post ID, reply ordering ascending; concurrent changes are not a frozen snapshot.
- Search covers loaded topic and reply text/author, returning the parent topic for matching replies. Open Q&A without replies is identified by the server's count, not an empty preview. Counts and scope are explicit; search is not yet server-wide. Refresh and successful writes reload the recent topic page.
- Replies lock their root row inside the transaction and check the locked status before insertion, serializing with topic status updates. Blank parent input is normalized to null. Instructor confirmation is required before locking a topic in the UI. The existing flat reply model, 50-contribution daily quota and allowed topic statuses remain; quota enforcement across simultaneous root posts is not newly certified.

## Practice collaboration and session safety

- Membership changes and new revisions recheck open-team status and access while holding the team row lock, reducing races with archival and membership removal. Existing practice-only and official-grade isolation remains. Review forms prefill the saved feedback/score instead of opening blank; archived membership controls are disabled. The latest-20-revision and latest-30-event limits are labelled.
- Course and account changes clear loaded topics, notes, practice teams, drafts, filters and outstanding request generations. Request guards include the authentication epoch, and team detail loads use their own generation. Official-group child views remount on context changes. Local topic/reply drafts are cleared only if unchanged after a successful write. These are source-level safeguards, not native concurrency or browser certification.

## Verification and open work

1,113 portable backend executions (13 new tests, nine newly included legacy collaboration tests); 545 frontend tests (eight new utility/source-contract tests); 112 Vue SFCs parsed and compiled; six installer structural checks. Database and judge files unchanged. No production Vite build, Windows deployment, native Oracle execution, Docker execution, or live UI acceptance. Keep Migration 34 and previously verified 76 tables. Private configuration and generated dependencies excluded. Persistent unread markers, pinned posts/announcements, deeper nested replies, assignment/lesson-linked discussion metadata, formal peer review, team revision comparison and official group workflow extensions remain open. Preview 5C: academic analytics/reporting; 5D: consolidated UI/accessibility; compile after the full Preview 5 series.
