"""Electron EL-UHF-RMT01 (M100 chip) serial protocol. No hardware IO.

Source: docs.electron.id/el-uhf-rmt01 and electron.id/protocol/el-uhf-rmt01-protocol
(read 2026-12-18; not yet checked against a device). Frame:
BB Type Cmd PL_H PL_L Param... Checksum 7E, checksum = low byte of the sum of
Type..last Param. Tag writes, lock, kill, permalock, baud and persistent
settings are never built here.
"""

from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Sequence

BAUDRATE = 115200
# Largest legit frame is a tag notice (RSSI, PC, EPC up to 62 bytes, CRC); 255 is generous.
MAX_FRAME_PARAMS = 255
HEADER = 0xBB
END = 0x7E
TYPE_COMMAND = 0x00
TYPE_RESPONSE = 0x01
TYPE_NOTICE = 0x02

CMD_MODULE_INFO = 0x03
CMD_SETTINGS_MODE = 0x09
CMD_REGION_SET = 0x07
CMD_REGION_GET = 0x08
CMD_QUERY_GET = 0x0D
CMD_QUERY_SET = 0x0E
CMD_SELECT_SET = 0x0C
CMD_SELECT_MODE = 0x12
CMD_INVENTORY = 0x22
CMD_MULTI_INVENTORY = 0x27
CMD_STOP_MULTI = 0x28
CMD_HOP_LIST = 0xA9
CMD_CHANNEL_GET = 0xAA
CMD_CHANNEL_SET = 0xAB
CMD_AUTO_HOP = 0xAD
CMD_POWER_SET = 0xB6
CMD_POWER_GET = 0xB7
CMD_DEMOD_SET = 0xF0
CMD_DEMOD_GET = 0xF1
CMD_BLOCKING_SCAN = 0xF2
CMD_CHANNEL_RSSI = 0xF3
CMD_ERROR = 0xFF
ERROR_NO_TAG = 0x15

# Region 01: f = 920.125 + 0.25 * CH MHz. Only CH 0-11 stay inside 920-923 MHz.
REGION_920 = 0x01
MAX_LEGAL_CHANNEL = 11
MIN_POWER_CDBM, MAX_POWER_CDBM = 1500, 2600
MIN_DEMOD_THRESHOLD = 0x00B0  # factory value on this module

_READ_ONLY = {
    CMD_REGION_GET, CMD_QUERY_GET, CMD_INVENTORY, CMD_STOP_MULTI,
    CMD_CHANNEL_GET, CMD_POWER_GET, CMD_DEMOD_GET, CMD_BLOCKING_SCAN, CMD_CHANNEL_RSSI,
}  # fmt: skip


class ProtocolError(ValueError):
    pass


class Frame(NamedTuple):
    type: int
    cmd: int
    params: bytes


class ReaderInfo(NamedTuple):
    """What the driver read back after configuring; feeds the RF fingerprint."""

    hardware: str
    software: str
    power_cdbm: int
    hop: tuple
    query: int


class Tag(NamedTuple):
    epc: str
    rssi: int  # dBm at the chip input, antenna gain not included
    pc: int


def checksum(body: bytes) -> int:
    return sum(body) & 0xFF


def _frame(cmd: int, params: bytes = b"") -> bytes:
    body = bytes((TYPE_COMMAND, cmd, len(params) >> 8, len(params) & 0xFF)) + params
    return bytes((HEADER,)) + body + bytes((checksum(body), END))


def read_command(cmd: int) -> bytes:
    """Parameterless commands that change nothing on the reader or tags."""
    if cmd not in _READ_ONLY:
        raise ValueError("Not a read-only RMT01 command: 0x{:02X}".format(cmd))
    return _frame(cmd)


def module_info_command(kind: int = 1) -> bytes:
    if kind not in (0, 1, 2):  # hardware, software, manufacturer
        raise ValueError("kind must be 0, 1 or 2")
    return _frame(CMD_MODULE_INFO, bytes((kind,)))


def multi_inventory_command(count: int = 0xFFFF) -> bytes:
    if not 0 <= count <= 0xFFFF:
        raise ValueError("count must be 0..65535")
    return _frame(CMD_MULTI_INVENTORY, bytes((0x22, count >> 8, count & 0xFF)))


# Configuration builders below: volatile settings only, range-checked, used by
# scripts/rmt01_probe.py and the reader start-up (user-approved 2026-12-18).


def volatile_settings_command() -> bytes:
    """0x09 00: settings are lost on power-off. 0x09 01 (keep) is never built."""
    return _frame(CMD_SETTINGS_MODE, b"\x00")


def set_power_command(centi_dbm: int) -> bytes:
    if not MIN_POWER_CDBM <= centi_dbm <= MAX_POWER_CDBM:
        raise ValueError("power must be 1500..2600 (0.01 dBm)")
    return _frame(CMD_POWER_SET, bytes((centi_dbm >> 8, centi_dbm & 0xFF)))


def set_region_command() -> bytes:
    """Only region 01 (920-925 MHz); channels are limited to 920-923 MHz below."""
    return _frame(CMD_REGION_SET, bytes((REGION_920,)))


def _check_channel(ch: int) -> None:
    if not 0 <= ch <= MAX_LEGAL_CHANNEL:
        raise ValueError(
            "channel must be 0..{} (920-923 MHz)".format(MAX_LEGAL_CHANNEL)
        )


def set_channel_command(ch: int) -> bytes:
    _check_channel(ch)
    return _frame(CMD_CHANNEL_SET, bytes((ch,)))


def hop_list_command(channels: Sequence[int]) -> bytes:
    if not channels or len(set(channels)) != len(channels):
        raise ValueError("hop list needs distinct channels")
    for ch in channels:
        _check_channel(ch)
    return _frame(CMD_HOP_LIST, bytes((len(channels), *channels)))


def auto_hop_command(on: bool) -> bytes:
    return _frame(CMD_AUTO_HOP, b"\xff" if on else b"\x00")


def set_query_command(q: int = 4, session: int = 0, target: int = 0) -> bytes:
    """DR=8, M=1, TRext on, Sel=All (vendor example 10 20 = Q4, S0, A).

    M100 V2.3.5 acks Miller 2/4/8 but reads back M=1 (2026-12-18), so M stays 1.
    """
    if not (0 <= q <= 15 and 0 <= session <= 3 and target in (0, 1)):
        raise ValueError("q 0..15, session 0..3, target 0 (A) or 1 (B)")
    value = 0x1000 | session << 8 | target << 7 | q << 3
    return _frame(CMD_QUERY_SET, bytes((value >> 8, value & 0xFF)))


def set_demod_command(mixer: int, if_gain: int, threshold: int) -> bytes:
    if not (0 <= mixer <= 6 and 0 <= if_gain <= 7):
        raise ValueError("mixer 0..6, if_gain 0..7")
    if not MIN_DEMOD_THRESHOLD <= threshold <= 0xFFFF:
        raise ValueError("threshold must be at least 0x00B0")
    return _frame(
        CMD_DEMOD_SET, bytes((mixer, if_gain, threshold >> 8, threshold & 0xFF))
    )


def select_all_command() -> bytes:
    """Select: every tag's S0 inventoried flag back to A (empty EPC mask).

    SelParam 01 = Target S0, Action 000, MemBank EPC; Ptr 0x20; MaskLen 0;
    Truncate off. With S0 + Target A, tags flip to B once read and stay
    silent while the carrier is on; this wakes them every round.
    """
    return _frame(CMD_SELECT_SET, bytes.fromhex("01 00000020 00 00"))


def select_epc_command(epc_hex: str) -> bytes:
    """Select one tag by its whole EPC (targeted re-query before "left").

    SelParam 01 = Target S0, Action 000 (match -> A, others -> B), MemBank EPC;
    Ptr 0x20 (after CRC+PC); MaskLen = 8 x bytes; Truncate off; mask = the EPC.
    Only the volatile S0 inventoried flag changes; nothing is written to a tag.
    """
    try:
        mask = bytes.fromhex(epc_hex)
    except (TypeError, ValueError):
        raise ValueError("EPC must be hex") from None
    if not 1 <= len(mask) <= 31:
        raise ValueError("EPC mask must be 1..31 bytes")
    return _frame(
        CMD_SELECT_SET, b"\x01\x00\x00\x00\x20" + bytes((8 * len(mask), 0)) + mask
    )


def select_mode_command(mode: int) -> bytes:
    """0 = Select before every tag operation, 1 = never, 2 = only before non-inventory."""
    if mode not in (0, 1, 2):
        raise ValueError("select mode must be 0, 1 or 2")
    return _frame(CMD_SELECT_MODE, bytes((mode,)))


# Parsing


def parse_frame(raw: bytes) -> Frame:
    if len(raw) < 7 or raw[0] != HEADER or raw[-1] != END:
        raise ProtocolError("Bad RMT01 frame bounds")
    length = raw[3] << 8 | raw[4]
    if len(raw) != length + 7:
        raise ProtocolError("RMT01 length mismatch")
    if checksum(raw[1:-2]) != raw[-2]:
        raise ProtocolError("RMT01 checksum mismatch")
    return Frame(raw[1], raw[2], bytes(raw[5:-2]))


class FrameSplitter:
    """Reassemble frames from the byte stream; garbage is dropped byte by byte."""

    def __init__(self) -> None:
        self._buf = bytearray()
        self.dropped = 0

    def feed(self, chunk: bytes) -> List[Frame]:
        self._buf.extend(chunk)
        out = []
        while True:
            start = self._buf.find(HEADER)
            if start < 0:
                self.dropped += len(self._buf)
                self._buf.clear()
                return out
            if start:
                self.dropped += start
                del self._buf[:start]
            if len(self._buf) < 7:
                return out
            total = (self._buf[3] << 8 | self._buf[4]) + 7
            if total > MAX_FRAME_PARAMS + 7:  # stray header: do not wait for 64 KB
                del self._buf[0]
                self.dropped += 1
                continue
            if len(self._buf) < total:
                return out
            try:
                out.append(parse_frame(bytes(self._buf[:total])))
            except ProtocolError:
                del self._buf[0]
                self.dropped += 1
                continue
            del self._buf[:total]

    def reset(self) -> None:
        self._buf.clear()


def error_code(frame: Frame) -> Optional[int]:
    """The reader's error code, or None when the frame is not an error reply."""
    if frame.cmd == CMD_ERROR and frame.params:
        return frame.params[0]
    return None


def parse_tag(frame: Frame) -> Tag:
    """Inventory notice (also sent for 0x27): RSSI, PC, EPC, tag CRC."""
    p = frame.params
    if frame.type != TYPE_NOTICE or frame.cmd != CMD_INVENTORY or len(p) < 5:
        raise ProtocolError("Not an RMT01 tag notice")
    pc = p[1] << 8 | p[2]
    epc_len = (pc >> 11) * 2
    if epc_len == 0 or len(p) != 5 + epc_len:
        raise ProtocolError("RMT01 EPC length does not match PC")
    rssi = p[0] - 256 if p[0] > 127 else p[0]
    return Tag(p[3 : 3 + epc_len].hex().upper(), rssi, pc)


def _response(frame: Frame, cmd: int, size: int) -> bytes:
    if frame.type != TYPE_RESPONSE or frame.cmd != cmd or len(frame.params) != size:
        raise ProtocolError("Unexpected RMT01 reply to 0x{:02X}".format(cmd))
    return frame.params


def parse_power(frame: Frame) -> int:
    p = _response(frame, CMD_POWER_GET, 2)
    return p[0] << 8 | p[1]


def parse_query(frame: Frame) -> Dict[str, int]:
    p = _response(frame, CMD_QUERY_GET, 2)
    v = p[0] << 8 | p[1]
    return {
        "q": v >> 3 & 0xF,
        "session": v >> 8 & 3,
        "target": v >> 7 & 1,
        "sel": v >> 10 & 3,
        "raw": v,
    }


def parse_demod(frame: Frame) -> Dict[str, int]:
    p = _response(frame, CMD_DEMOD_GET, 4)
    return {"mixer": p[0], "if_gain": p[1], "threshold": p[2] << 8 | p[3]}


def parse_channel_levels(frame: Frame, cmd: int) -> List[int]:
    """0xF2 / 0xF3: one signed dBm byte per channel."""
    if frame.type != TYPE_RESPONSE or frame.cmd != cmd:
        raise ProtocolError("Unexpected RMT01 channel scan reply")
    return [b - 256 if b > 127 else b for b in frame.params]


def channel_mhz(ch: int) -> float:
    return 920.125 + 0.25 * ch
