# RFID optimization spec v2: Phase A + B foundations (2026-12-10)

Spec: `~/Downloads/TPT_RFID_Optimization_Implementation_Plan_v2_Autonomous.md` (not in repo).
Branch main, changes **uncommitted** (user did not ask to commit/deploy).

## Done (all verified by tests, see below)
- `BeamTurns` (utils/rfid_reader.py): turn expiry separated from the RF lease; no
  overlap when the owner outlasts `wait`; lease held while an inventory has no
  terminal (`_pending_response`) until recovered or guard deadline; stop cancels
  waiters (yield False); counters + lease-wait timings in `MultiReader.diagnostics()["beam"]`.
- Raw rounds carry `accepted_for_presence`; recorder writes `accepted`,
  runtime `scan_mode` (`single`/`strict_alternate`/`mixed`), `recorder_version: 2`,
  per-reader `frequency`; flush every 0.25 s + non-round lines instead of per round.
- ToolPresenceService: heartbeat cannot write "present" for a tag that left (needs
  `_last_write`, set only by new/back/registered); monitor update + enqueue under
  one ingest lock (ordered events); bounded queue 512 with counted overflow;
  worker wakes at next pending-alarm due; beep enqueued before evidence observer;
  boot sweep needs every reader to have inventoried `missing_after`; profile file v2
  `{version, saved_utc, rf_context, bursts}` (v1 read as legacy, malformed -> empty);
  learned gaps reset when a reader's RF fingerprint changes.
- `utils/rfid_frequency.py`: manual-documented decode, F2/firmware_managed capability,
  fingerprint, reference-band check (warning only).
- `scripts/rfid_presence_replay.py`: offline replay, variants, per-tag gaps/hit fraction.
- Bench `scripts/uhf_loss_latency_bench.py` finds the alarm beep as first command after
  the missing event (it assumed last).

## Verification
`scripts/check.sh`: 516 passed, 2 skipped. Py3.8 venv (uv cpython 3.8.20, scratch):
494 passed, 24 skipped. 15 new tests; reader/presence ones fail on the old code.

## Not done (priority order)
1. Phase C: robust gap quantile + gated learning (do not learn from back-after-missing),
   per-reader coverage with decay, suspect/unknown states, return candidate rules.
   Needs recordings with markers to choose parameters (replay script ready).
2. Kiosk event-time/session generation (spec §12.3) untouched.
3. Phase D adaptive scheduler: only after physical paired test (authorization).
4. Physical check of current reader frequency bytes: read `RFID frequency on` log lines
   on the Jetson (needs approval). Decide band policy (8 channels above 923 MHz if the
   2026-10-16 bytes still hold); changing it is a Set Region EEPROM write (gated).

## Update (same day, user: "lanjut aja semua")
- Jetson 10.42.0.14 unreachable over SSH (timeout): current frequency bytes still unchecked.
- Phase C: `utils/presence_v2.py` AdaptivePresence, **shadow only** (`RFID_PRESENCE_ENGINE=shadow`
  default, `legacy` = off). Gated robust-quantile deadline (cold = legacy rule), uncertain returns
  kept apart (>=2 per hour raise the deadline: censoring fix), per-reader decayed hit estimate
  with trusted-miss gating + hysteresis coverage, block evidence that only delays up to the legacy
  cap, return/first sighting = 2 reads >= 0.3 s apart within 2.5 s, common-mode + drift counted,
  drift restarts learning. Persisted under "adaptive" in the v2 profile file; `.bak` checkpoint.
- Phase D: `RFID_SCHEDULER_MODE=adaptive` (default strict): BeamTurns lets the reader that best
  sees suspects keep the turn, max 2 in a row. Unvalidated on hardware.
- Phase F (minimal): worker progress/stuck in diagnostics, profile save failure counter.
- Replay: `--variant v2=v2:1.5:4.5` compares engines on a recording.
- Synthetic sim (scratch, one bursty tag, 15 tool-h, NOT RF evidence): legacy 48 false
  departures, detection 4.17 s mean; v2 72, 4.24 s. v2 is not better here -> stays shadow.
  Host cost per round, 30 tags: v2 ~50 us, legacy ~15 us (x86, not Jetson).
- Checks: scripts/check.sh 533 passed, 2 skipped; Py3.8 511 passed, 24 skipped.

## Next
1. Deploy (needs approval) so shadow learns on the real rack; record sessions with markers
   (S01-S09), replay legacy vs v2, then decide promotion. Promotion = mapping v2 events into
   ToolPresenceService (not built: "lost"/inconclusive handling must be decided first).
2. Read `RFID frequency on` log lines after deploy; decide band policy (EEPROM write is gated).
