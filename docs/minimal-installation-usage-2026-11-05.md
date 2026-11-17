# Minimal installation, country and active-day tracking

The owner approved the same limited desktop tracking scope for Gitterburg and
Datenburg: random installation ID, application/version, country and active UTC
day. One event per active day supports installation counts, country distribution
and usage frequency, without recording launch counts, duration or feature usage.

Gitterburg already implements this daily scope. The delivery transport now checks
PostHog's acknowledgement before marking a day sent; clock rollback no longer
creates a historical active-day record. Existing identity, opt-out, daily UUID
deduplication and hourly checks remain. No new data fields were added.

The existing PostHog country-only transformation also handles Datenburg's new
daily event. Its raw-IP/city/coordinate removal and Gitterburg's privacy boundary
remain intact. The existing dashboards retain installation and country views;
usage summaries show today / last 7 / last 30 days and average days used.

Verification: 19 focused usage tests and changed-file Ruff passed. Paired
Datenburg contract: `D:/MySoftware/Datenburg/docs/minimal-installation-usage-2026-11-05.md`.
No installer or release was published in this change.

Live dashboard: https://eu.posthog.com/project/335079/dashboard/1085299
Usage insight `GvU6Mmzs` shows distinct active installations and average distinct
used days for today / 7 / 30 days. Total insight `SHNauljN` now counts all-time
installation identities; the former 365-day total restriction was removed.
Final live usage table: 1 active installation; 1 day today, 2 days over 7/30 days.
