# Country-only installation distribution (2026-11-05)

Owner request: country counts and a world map for Datenburg and Gitterburg.

## Collection and privacy boundary

- Clients send `location_scope=country` and permit GeoIP inference from the HTTPS connection. Neither client looks up location through another service or reads device location.
- The existing PostHog GeoIP transformation now branches only for country-marked `datenburg_installation` and `gitterburg_active` events. It constructs a fresh allowlisted properties object, performs GeoIP lookup and retains only country name/code. IP, city, subdivisions, postal code, coordinates and timezone never enter the stored event/profile from this branch. Lookup failure still removes the IP and keeps the report. Unrelated events retain their existing transformation behavior.
- Deployed source: `docs/posthog-country-transform-2026-11-05.hog`; function `01a1a7d8-5ca1-0000-e98c-6b9aade57b44`, project 335079.
- Datenburg Rust owns payload/suppression; Python owns settings, transport and Qt completion. `analytics/country_reported_release` triggers one migration report using the existing installation ID, then suppresses unchanged releases. Only accepted sends acknowledge both release markers. Stale pre-country native payloads are skipped without acknowledging migration.
- Gitterburg keeps its existing random shared ID, opt-out and once-per-UTC-day cadence. Reports now maintain a minimal installation profile with application/version/country. Daily delivery deduplication and retry IDs are unchanged.
- EULA and Gitterburg license/settings disclosure now describe country inference and raw-IP removal. Existing environment/config/settings opt-outs remain.

## Panels

- Datenburg: https://eu.posthog.com/project/335079/dashboard/1085350
  - Country table: `dJ7Z9VVR`; profiles counted once, unknown countries explicitly labeled Bilinmiyor.
  - World map: `asmQP2h0`; all time, unique installations, latest country from query-time person properties, 250-country limit, Other disabled.
- Gitterburg: https://eu.posthog.com/project/335079/dashboard/1085299
  - Country table: `S8IiAcle`; group historical daily events by distinct_id, retain last nonempty country using argMaxIf, then count each ID once. Old reports without profiles remain included as unknown.
  - World map: `D9GinK8o`; all time, unique installations, query-time country properties, 250-country limit, Other disabled.
- Existing totals/version tiles were preserved. Maps omit unknown countries. Country reports reflect last successfully reported connection, including VPN/proxy effects. No historical location is fabricated.

## Verification and delivery

- Native extension rebuilt with BuildOnly, extracted-wheel ABI and all 145 capabilities verified, then installed in the project virtualenv and checked again. A loaded old binary required renaming that binary before installing the new wheel; running processes retain the old module until restart.
- Datenburg: 26 focused reporting/parity tests passed against the installed wheel. Rust crate: 192 tests passed, including three installation-report tests.
- Gitterburg: 15 focused usage-tracking tests passed. Datenburg repository-wide Ruff and Gitterburg changed-file Ruff passed.
- PostHog transformation test: injected city/coordinate properties and a known lookup IP; output retained country SE/Sweden and removed supplied IP/city/coordinates, without creating production test events.
- Live existing installations reported successfully from both applications; PostHog showed TR/Turkiye. Datenburg remained two total installations: one country TR and one unknown. Gitterburg showed one TR installation.
- Live stored-event audit returned one country report per application and zero stored IPs, cities or coordinates for either. Both world maps visibly highlighted Turkiye.
- Build/test/screenshot evidence: `C:/temp_test/posthog-country`.
- Source and live PostHog configuration updated; no installer/package rebuild, publication or distribution performed. End-user collection requires a package containing these changes. Restart existing source processes to load the updated native extension.
