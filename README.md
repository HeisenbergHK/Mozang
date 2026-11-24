# Hamzang — 0.1.1

Local-first personal and centralized browser alarms. Development preview, not a production-certified employee monitoring system.

## Run the server (Docker Compose)

1. Copy `.env.example` to `.env` and replace both secrets with long random values.
2. Run `docker compose up -d --build`.
3. Open `http://localhost:8080` and sign in with the configured super administrator credentials.
4. On another computer, use `http://YOUR_SERVER_LAN_IP:8080` (allow the port through the host firewall only for authorized clients). For real deployments use an HTTPS reverse proxy and a trusted certificate. Plain HTTP exposes profile data, keys and alarm events to network interception. Do not expose the default deployment to the public internet.

SQLite data persists in the `hamzang-data` volume. `docker compose down` preserves it; `down -v` removes it. Initial admin credentials are used only on database initialization, not to reset an existing account.

## Install the extension

Prebuilt directories are in `dist/`. Rebuild both packages with `python scripts/build.py` (Python standard library only).

- Chrome: unpack `dist/hamzang-chrome.zip` or use `dist/chrome`. Open `chrome://extensions`, enable Developer mode, choose Load unpacked and select the directory.
- Firefox: unpack `dist/hamzang-firefox.zip` or use `dist/firefox`. Open `about:debugging#/runtime/this-firefox`, choose Load Temporary Add-on and select `manifest.json`. Temporary installations disappear on restart; persistent installation on regular Firefox requires Mozilla signing. These packages are unsigned.

Create a local profile. Settings → enter the server address, registration key and a device name, consent to sharing profile and managed alarm activity, then save. Personal alarms do not require a server. To add another device using the same email, copy the pairing code from the first device's Settings. Keep this code private.

## Architecture

`extension/` contains shared scheduling helpers, background state and scheduling, popup, alarm presentation and overlay. `server/` contains FastAPI, SQLite and the dashboard. `scripts/` builds browser-specific MV3 manifests. `tests/` contains scheduler assertions and an API integration test. No external JS framework is required; the UI uses vanilla JavaScript and CSS. This is a simplification of the earlier proposed React/TypeScript design.

The server does not trigger alarms at the scheduled moment. Devices poll every minute when the browser allows it, fetch the full assigned snapshot (including data-URL media), persist it, reconcile their local browser alarm schedule, acknowledge revisions, then upload queued events. A manual Sync now option is available. Group membership is dynamic. Each device has its own token, revision acknowledgments and activity history. The server compares desired and acknowledged revision maps. Network failures do not intentionally invalidate cached configurations. A server deletion or ban cannot affect an offline device until synchronization resumes.

Personal alarms: three maximum, recurrence and conflict check. One countdown timer. Managed alarms: read-only, unlimited by application policy, per-alarm snooze and time mode, group/individual/everyone targeting. Concurrent alerts share one presentation and play one sound at a time. Sound stops after about 60 seconds; snooze begins at the actual click. Closing a presentation marks outstanding occurrences missed. Browser restart reconciles saved due alarms. Events are queued and deduplicated by event ID. A missing event is unknown, not proof of a missed alarm.

## Tests

From the repository root:

```
node tests/core.test.cjs
python -m pip install -r server/requirements.txt pytest httpx
python -m pytest -q tests/test_server.py
python scripts/build.py
```

## Known limitations / next release priorities

- Both bundles are generated and syntax-checked; no real Chrome/Firefox or Docker runtime was available for end-to-end testing. Test permissions, popup playback, overlay restrictions, restart behavior and cross-browser scheduling before use. Browser scheduling can be delayed; alarms cannot run when the browser or computer is off. Browser/OS autoplay policies can prevent sound. Overlays require broad page permissions and fall back on restricted pages; some browser navigation and focus edge cases need real-browser testing.
- Polling rather than push: changes can take about a minute or longer to arrive. There is no server-side trigger command. The snapshot uses inline media (2 MB per uploaded file in UI), rather than a deduplicated asset store. No strict client clock correction, network backoff or WebSocket support yet.
- Conflict checks on the server inspect a 370-day future horizon using known device timezones; future devices and DST ambiguity can change outcomes. Personal checks are basic. Simultaneous administrator submissions can introduce another conflict between warning and confirmation.
- Dashboard shows recent event timelines and device revision comparisons; advanced report filtering, historical recipient snapshots, unknown-outcome summaries and notifications for misses/sync failures are not implemented. Recent activity display is capped at 2,000 records; stored events remain in SQLite.
- Timer supports start/reset/stop, not pause/resume. Per-alarm volume, sound previews and advanced animation are not implemented. Past one-time alarms first received after their due time are not reported as observed misses. Recurring reconciliation has a bounded catch-up count. Disconnecting removes managed configuration and drops queued reports; avoid disconnecting before a successful sync.
- Registration uses a shared key for first enrollment; first-use email identity is self-asserted. Pairing protects existing accounts but is not email verification. Admin sessions expire after 24 hours; logout clears the local token, not the server session. Production hardening needs rate limiting, stricter request schemas and upload validation, session revocation, event authorization, audit/retention policies and security review. Device-reported events are not proof of employee presence. Use clear notice and consent and do not use this preview for critical alarms.

## Appearance and file uploads (0.1.1)

Choose Automatic, Light or Dark in extension Settings and in the dashboard header. The extension preference applies to alarm windows and overlays. The dashboard preference is stored in the administrator browser. Alarm editing and profile editing open a regular extension tab, so the operating system file chooser cannot destroy the toolbar popup or its form. After saving, close the editor tab if desired. To update, keep the existing extension installation directory and reload it; keep the existing Docker volume and `.env`.
