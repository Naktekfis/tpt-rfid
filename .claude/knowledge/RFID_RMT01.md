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
- One RMT01 on the rack (user, 2026-12-18). The factory still builds a MultiReader for several ports, but they would run concurrently on the same `RFID_RMT01_HOP`; untested.

## First reads (2026-12-18, test placement, VX6336 still inventorying)
- 20 s at 26 dBm: 2 EPCs, the near one in 58-70 % of 0.1 s windows (RSSI ~-49), multimeter #1 4-6 % (RSSI ~-63). Placement sweep still to do.
