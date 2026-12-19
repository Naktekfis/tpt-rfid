# 2026-12-19 Flaky tags: stop false "tidak ada" (software only)

Goal: units physically on the rack must not show "tidak ada"; theft detection no slower when the camera sees activity or is unknown. Hardware is final.
User approved (2026-12-19): 1 gate decides display, 2 one-read return when quiet, 3 startup grace ~15 s, 4 three states (ada / belum terbaca / tidak ada), 5 RMT01 scan tuning incl. reader commands. Jetson: RFID_RSSI_MODE=enforce since 19:43 WIB (backup .env.bak-2026-12-19-rssi). At approval all tools were on the rack.
Lead decisions on the planner's open questions: removal during a reader outage judged one limit after reconnect = accepted (alarms are off). Person at the rack while a tag fades → today's rules = accepted. "Stable darkness counts as quiet" = behind a flag RFID_RACK_GATE_DARK_QUIET, default off, pending user.

## Findings (code, planner; device unverified, SSH down)
1. RackActivity.moved (utils/rack_activity.py _check_moved ~398) sticks until zones re-saved; dark room drops phase response < MOVE_MIN_RESPONSE 0.2 → "moved" → every verdict unknown.
2. Night: frame_condition (utils/security.py:91) mean<18 or std<3 → suspected_obstruction → unknown.
3. RackGate.check re-judges [last_seen-5, now]; any gap >1 s or past BUFFER_SECONDS 600 → unknown → alarm. Long holds can only end as false alarms.
4. RETURN_HITS/DWELL/WINDOW = 2/0.3/2.5 (presence_v2.py:68); weak tags rarely meet it.
5. _boot_sweep (tool_presence.py:375) uses monitor.missing_after 1.5 s; _restart runs it too.
6. Three states already exist: presence present/missing/unknown (models.py:176); JS maps unknown → "belum terbaca" grey (board.js:17, station.js:40, admin_monitor.js:140).
7. One gunicorn worker, 4 threads; app.py:243 sets presence_service.gate = RackGate(...): direct calls, no IPC.

## WP A presence + gate (owns utils/tool_presence.py, utils/presence_v2.py, utils/rack_activity.py, utils/station.py getter, config.py, app.py wiring, tests/test_tool_presence.py, test_presence_v2.py, test_rack_activity.py)
- A1 (enforce only): due passes + still quiet → presence "unknown", no alarm, record held open, finish(...,"faded"). RackGate.check_since(record, now) judges only [checked_to-1, now] and advances checked_to. Unknown releases a hold only after >= RFID_ALARM_MAX_SECONDS continuous (lights-on warmup). Activity or sustained unknown → missing + alarm at once.
- A2: _check_moved skips dark/flat background (18/3); 3 passing checks in a row clear moved (keep the warning log).
- A3: AdaptivePresence.set_quiet(epc, on) under _lock; MISSING/CANDIDATE + quiet returns on 1 read. Set while a quiet record is held and at boot sweep for available units if camera quiet; clear on release-to-alarm, _restart, lost. Never for borrowed units.
- A4: ToolPresenceService(boot_grace=15.0), RFID_BOOT_GRACE_SECONDS, used in _boot_sweep. Reconnect: in update, if now - _reader_round[source] > 1.0 shift last_seen of PRESENT/SUSPECT tags covered only by that reader; count blind_shift_total.
- A5: _check_holds must not session-borrow a held unit whose last_seen < session start - WINDOW_BEFORE; Station.session_started_at() getter.
- Flag RFID_RACK_GATE_DARK_QUIET (default false): stable dark frames (frames arriving, no global jump, no foreground) count as quiet.
- Tests: quiet hold → grey at 60 s no alarm; activity at 10 min → alarm; sustained unknown → alarm; 3 s warmup → none; 1-read return only quiet+available; borrowed still 2 reads; grace 15 s; blind shift; session + pre-session fade not borrowed; deleted/unregistered no-ops; camera moved → today's rules; dark flag on/off.

## WP B display (owns static/js/{station,board,admin_monitor,admin_welcome}.js, static/css/ui.css, demo/, tests/test_station_page.py)
- One vocabulary: ada di rak / belum terbaca / tidak ada. "Diambil tanpa izin" only with an open AlarmEvent (station.js:232 uses it for every missing today).
- Counts: grey is neither present nor missing (station.js summarize, admin_welcome.js:57).
- Demo: add an unknown unit; rebuild scripts/build_demo.py.

## WP C RMT01 scan tuning (Jetson; owns scripts/rmt01_probe.py; C2 utils/rmt01{,_reader}.py, tests/test_rmt01*.py, RFID_RMT01.md)
- Probe --expect FILE → EPCs with zero reads. App must be stopped for the probe (systemctl stop/start tpt-rfid).
- Matrix 60 s each, power 26: Q 4/5/6; S0 A, S1 dual target toggle 1 s / 2 s, S2 dual; hop 8–11 vs 0–11; demod 1,4,0xB0 vs 3,6,0x1B0. Pick max of min window_pct, min longest_gap over the 6 worst units.
- C2 only if S1/S2 dual wins: driver flips target every N s; select_epc_command must target the inventory session (today S0).
- Query change resets learned gaps (RF fingerprint). Apply via RFID_RMT01_QUERY/HOP/DEMOD env.

## WP D backtest (owns scripts/presence_backtest.py, scripts/rfid_presence_replay.py, tests/test_rfid_presence_replay.py)
- D1 read-only export: alarm_events(id, tool_id, started_at, ended_at, ended_by) (never student_id), tools(id,name,unit_no,status), instance/rack_gate.jsonl reasons per hour, journal grep "Rack gate|Presence:|RMT01|Started|ALARM", obstruction times. Answers the night question and when "moved" began.
- D2: episodes within 20 s of a service start; episodes with gate quiet; lower/upper bound.
- D3 (after A): record 2–4 h; replay variants :quiet1 :grace :blind --gate-display; --inject-removal EPC@T:activity|unknown|quiet asserting time-to-left equals baseline for activity/unknown.

## Order and deploy
D1 + C1 when the Jetson is reachable (SSH tpt-jetson failed 2026-12-19 ~20:00 with "websocket: bad handshake"). A and B in parallel now; D3 after A. Re-save zones in daylight after A2 deploys. RACK_GATE_MODE=enforce on the device after deploy.
Verify: ruff check . ; .venv/bin/python -m py_compile app.py config.py utils/*.py routes/*.py scripts/*.py ; .venv/bin/python -m pytest -q ; end: scripts/check.sh.
Deploy: commit, git tag -a v2026.12.19.6, push main + tag, scripts/deploy_jetson.sh v2026.12.19.6.
