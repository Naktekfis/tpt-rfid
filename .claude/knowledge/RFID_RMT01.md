# RFID reader: Electron EL-UHF-RMT01

Source: docs.electron.id/el-uhf-rmt01, electron.id/protocol/el-uhf-rmt01-protocol (vendor web pages, no PDF in the repo). Plan and history: `.claude/handoff/2026-12-18-rmt01-plan.md`.

## Hardware (checked on the Jetson 2026-12-18)
- Module answers `M100 26dBm V1.0`, software `V2.3.5`, manufacturer `MagicRf`. 3.3 V TTL UART, 115200 8N1, via a CP2102 (`10c4:ea60`, serial `0001`, not unique → udev by USB port). 180 mA at 26 dBm.
- Factory: region 01, channel 14 (923.625 MHz, outside 920-923), 26 dBm, Query `1020` (Q4 S0 A), demod mixer 2 / IF 6 / threshold `0x00B0` (below the vendor's "minimum" `01B0`; `set_demod_command` still refuses < `01B0`).
- No buzzer command. Alarms beep on a VX6336 that only gets `0x33` (`VX6336Beeper`).

## Protocol
- Frame `BB Type Cmd PL_H PL_L Param CRC 7E`; CRC = low byte of the sum Type..Param. Type 00 command, 01 response, 02 tag notice. Error reply cmd `FF` + code (`15` no tag).
- Multi-poll `0x27 22 CNT_H CNT_L` streams notices `BB 02 22 .. RSSI PC(2) EPC CRC(2) 7E`; each empty poll answers `FF 15`, the stream keeps going. Stop `0x28`. RSSI is a signed dBm byte.
- Settings (all volatile after `0x09 00`; `0x09 01` is never built): region `0x07`, hop list `0xA9`, auto hop `0xAD`, power `0xB6` (0.01 dBm, 1500-2600), Query `0x0E`, demod `0xF0`. Channels limited to 0-11 (920.125-922.875 MHz).
- Never built: tag Write/Lock/Kill/Permalock, NXP/Impinj, baud `0x11`, persistent settings.

## Driver
- `utils/rmt01_reader.py`: on every connect stop any stream, send the settings, read back info (fingerprint `rmt01:hw:sw:pPOWER:hHOP:qQUERY`), start `0x27 FFFF`; cut the stream into 0.1 s rounds for presence; restart the stream after 1 s silence, reconnect after 5 s. `RFID_RMT01_RSSI_MIN` drops weak reads.
- Every round also leaves `last_round_rssi` ({epc: max dBm}) on the reader; presence passes it to the v2 engine and the recorder writes it on round lines (registered EPCs only, `recorder_version` 3).
- RSSI rules (`RFID_RSSI_MODE` off|shadow|enforce, default off; `utils/presence_v2.py`): per link median/spread of the last 64 reads, reader floor = p5 of the last 512 reads of all tags. With >= 20 reads, a tag whose best link median is < 6 dB above the floor, or whose last 3 reads fell >= 3 dB below its median, is not let go on evidence; it waits for the cap (`RFID_ALARM_MAX_SECONDS` - confirm). Shadow only counts (`rssi_would_hold_*`, `rssi_hold_saved/real_total`); handling (RSSI swing) and strong abrupt stops are counted only. Replay: `--variant x=v2:1.5:14.5:rssi`.
- Select confirm (`RFID_SELECT_CONFIRM_MODE` off|shadow|enforce, default off; `RFID_SELECT_CONFIRM_SECONDS` 1.0; one RMT01 only, otherwise forced off): a suspect near its deadline is offered to the reader (`AdaptivePresence.next_confirm`), at most one every 2 s of stream, never while another tag's decision falls inside the pause. Sequence (~1.3 s): `0x28` stop, 0.1 s, `0x0C` Select (SelParam 01 = S0, action 000, EPC bank, Ptr 0x20, MaskLen 8 x bytes, Truncate 0, the whole EPC; `rmt01.select_epc_command`, golden frame from the vendor page in tests), `0x12 00` (Select before every poll), single polls `0x22` (each ends on a notice, `FF 15` or 80 ms quiet) until the tag answers or the budget ends, then `0x12 01` and `0x27` again. Restore reasoning: the Gen2 S0 flag is volatile (lost when the carrier/PA goes off), so nothing on the tags needs undoing; only the reader's Select mode must go back to 01, and a reply error mid-sequence reconnects, where `_configure` sends `0x12 01` anyway. Enforce: a read cancels the departure (tag present, gap learned, link hit stats untouched) unless it is > 3 dB below the link's p10 (maybe carried off); silence or no answer by the cap lets "left" go with its normal reason. Shadow: "left" as before, outcome counted (`confirm_would_cancel/confirmed/timeout/...` in presence diagnostics). The recorder writes `confirm` lines. Probe: `scripts/rmt01_probe.py --confirm EPC --duration S` (P(hit within 0.25/0.5/1/2 s)); not yet run on the device.
- One RMT01 on the rack (user, 2026-12-18). The factory still builds a MultiReader for several ports, but they would run concurrently on the same `RFID_RMT01_HOP`; untested.

## First reads (2026-12-18, test placement, VX6336 still inventorying)
- 20 s at 26 dBm: 2 EPCs, the near one in 58-70 % of 0.1 s windows (RSSI ~-49), multimeter #1 4-6 % (RSSI ~-63). Placement sweep still to do.
