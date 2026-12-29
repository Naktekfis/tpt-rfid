"""RMT01 driver against a fake serial port (behaviour seen on the Jetson 2026-12-18)."""

from __future__ import annotations

import threading
import time

import pytest

from utils import Tool, Transaction, db, rmt01, vx6336
from utils.presence import PresenceMonitor
from utils.presence_v2 import AdaptivePresence
from utils.rfid_reader import (
    MultiReader,
    RFIDReaderMock,
    VX6336Reader,
    create_rfid_reader,
)
from utils.rmt01_reader import RMT01Reader, VX6336Beeper
from utils.station import Station
from utils.tool_presence import ToolPresenceService

NEAR = "E28068940000401A2C14108B"
FAR = "E2806894000040156B22A597"


def frame(kind, cmd, params):
    body = bytes((kind, cmd, 0, len(params))) + params
    return b"\xbb" + body + bytes((rmt01.checksum(body), 0x7E))


def notice(epc, rssi):
    return frame(
        2, 0x22, bytes((rssi & 0xFF,)) + b"\x30\x00" + bytes.fromhex(epc) + b"\x00\x00"
    )


class FakeRMT01:
    in_waiting = 0

    def __init__(self, fail_cmd=None):
        self.out = b""
        self.streaming = False
        self.sent = []
        self.fail_cmd = fail_cmd

    def reset_input_buffer(self):
        self.out = b""

    def write(self, command):
        cmd = command[2]
        self.sent.append(cmd)
        if cmd == rmt01.CMD_MULTI_INVENTORY:
            self.streaming = True
            return
        if cmd == rmt01.CMD_STOP_MULTI:
            self.streaming = False
            return
        if cmd == self.fail_cmd:
            self.out += frame(1, 0xFF, b"\x17")
            return
        replies = {
            0x03: bytes((command[5],)) + b"M100 26dBm V1.0",
            0xB7: b"\x0a\x28",
            0x0D: b"\x10\x20",
        }
        self.out += frame(1, cmd, replies.get(cmd, b"\x00"))

    def read(self, n):
        if self.streaming:
            time.sleep(0.01)
            return notice(NEAR, -49) + notice(FAR, -70) + frame(1, 0xFF, b"\x15")
        out, self.out = self.out, b""
        return out

    def close(self):
        pass


def test_configure_then_stream_rounds_with_rssi_floor():
    fake = FakeRMT01()
    reader = RMT01Reader(rssi_min=-65, serial_factory=lambda: fake, retry_delay=0.01)
    rounds = []
    reader.add_round_listener(rounds.append)
    reader.start()
    time.sleep(0.4)
    reader.stop()
    assert reader.reader_info.power_cdbm == 2600
    assert (
        reader.status()["rf_config_fingerprint"]
        == "rmt01:M100 26dBm V1.0:M100 26dBm V1.0:p2600:h8-9-10-11:q1020:d1-4-176"
    )
    assert rounds and all(r == [NEAR] for r in rounds)
    assert reader.diagnostics()["below_rssi_total"] > 0
    assert reader.get_current_uid() == NEAR
    # Settings go out before the stream starts.
    assert fake.sent.index(rmt01.CMD_POWER_SET) < fake.sent.index(
        rmt01.CMD_MULTI_INVENTORY
    )


def test_rejected_setting_keeps_reader_disconnected():
    reader = RMT01Reader(serial_factory=lambda: FakeRMT01(fail_cmd=rmt01.CMD_POWER_SET))
    with pytest.raises(rmt01.ProtocolError):
        reader._configure(FakeRMT01(fail_cmd=rmt01.CMD_POWER_SET))
    assert reader.reader_info is None


def test_bad_settings_fail_at_construction():
    with pytest.raises(ValueError):
        RMT01Reader(hop=(8, 12))
    with pytest.raises(ValueError):
        RMT01Reader(power_cdbm=3000)


class FakeBeeperPort:
    def __init__(self):
        self.written = []
        self.done = threading.Event()

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.written.append(bytes(data))
        self.done.set()

    def read(self, n):
        return b""


def test_beeper_sends_only_the_buzzer_command():
    port = FakeBeeperPort()
    reader = RMT01Reader(beeper=VX6336Beeper("/dev/x", serial_factory=lambda: port))
    reader.beep(4, 2, 3)
    assert port.done.wait(1)
    assert port.written == [vx6336.buzzer_command(4, 2, 3, 0)]


def test_factory(monkeypatch):
    monkeypatch.setattr("serial.Serial", lambda *a, **k: pytest.fail("no hardware"))
    assert isinstance(create_rfid_reader(enabled=False, model="rmt01"), RFIDReaderMock)
    one = create_rfid_reader(
        enabled=True, model="rmt01", port="/dev/a", beeper_port="/dev/b", addr=0
    )
    assert isinstance(one, RMT01Reader) and one.beeper.port == "/dev/b"
    two = create_rfid_reader(
        enabled=True,
        model="rmt01",
        ports=["/dev/a", "/dev/c"],
        rmt01={"power_cdbm": 2000},
        port_fallback=True,
    )
    assert isinstance(two, MultiReader) and all(r.beeper is None for r in two.readers)
    dual = create_rfid_reader(
        enabled=True,
        model="rmt01",
        port="/dev/a",
        beeper_port="/dev/v",
        vx6336_ports=["/dev/v"],
    )
    assert [r.mode for r in dual.readers][1] == "vx6336"
    assert dual.readers[1].port == "/dev/v" and not dual.readers[1].port_fallback
    # The inventorying VX6336 beeps; no second handle on its port.
    assert dual.primary is dual.readers[1] and dual.readers[0].beeper is None
    # Legacy models ignore the RMT01 options.
    assert (
        create_rfid_reader(
            enabled=True, model="vx6336", rmt01={"power_cdbm": 2000}
        ).mode
        == "vx6336"
    )


# ---- RSSI per round and targeted Select confirm ----

# Every command the driver may send; 0x09 only with 00 (volatile).
ALLOWED = {0x03, 0x07, 0x09, 0x0C, 0x0D, 0x0E, 0x12, 0x22, 0x27, 0x28, 0xA9, 0xAD, 0xB6}
ALLOWED |= {0xB7, 0xF0}


class ConfirmFake(FakeRMT01):
    """Answers a single poll 0x22 with the target's notice (answer = dBm) or FF 15."""

    def __init__(self, answer=None, leak=None, **kw):
        super().__init__(**kw)
        self.frames = []
        self.answer, self.leak = answer, leak

    def write(self, command):
        self.frames.append(bytes(command))
        if command[2] == rmt01.CMD_INVENTORY and not self.streaming:
            self.sent.append(rmt01.CMD_INVENTORY)
            if self.leak:
                self.out += notice(self.leak, -50)
            self.out += (
                notice(NEAR, self.answer)
                if self.answer is not None
                else frame(1, 0xFF, b"\x15")
            )
            return
        super().write(command)


def assert_safe(fake):
    for command in fake.frames:
        assert command[2] in ALLOWED, hex(command[2])
        if command[2] == rmt01.CMD_SETTINGS_MODE:
            assert command[5] == 0x00  # never 0x09 01 (persistent)


def confirm_reader(fake, source=lambda: None, **kw):
    reader = RMT01Reader(serial_factory=lambda: fake, retry_delay=0.01, **kw)
    results = []
    reader.set_confirm(source, lambda *a: results.append(a), seconds=0.3)
    return reader, results


def test_round_rssi_reaches_presence_and_the_raw_round():
    fake = ConfirmFake()
    reader, _ = confirm_reader(fake)
    raw, seen = [], []
    reader.add_raw_round_listener(raw.append)
    reader.add_round_listener(lambda epcs: seen.append(dict(reader.last_round_rssi)))
    reader.start()
    time.sleep(0.3)
    reader.stop()
    assert seen and seen[0] == {NEAR: -49, FAR: -70}
    assert raw[0]["rssi"] == {NEAR: -49, FAR: -70} and raw[0]["accepted_for_presence"]


def test_confirm_sequence_hit_exits_early_and_restores_the_stream():
    fake = ConfirmFake(answer=-52, leak=FAR)
    fake.streaming = True
    reader, results = confirm_reader(fake)
    raw = []
    reader.add_raw_round_listener(raw.append)
    start = time.monotonic()
    reader._confirm(fake, NEAR)
    assert time.monotonic() - start < 0.3  # did not wait for the budget
    cmds = [c[2] for c in fake.frames]
    assert cmds == [0x28, 0x0C, 0x12, 0x22, 0x12, 0x27]
    assert fake.frames[1] == rmt01.select_epc_command(NEAR)
    assert fake.frames[2][5] == 0 and fake.frames[4][5] == 1  # mode 00, back to 01
    ((epc, hit, rssi, t0, t1),) = results
    assert (epc, hit, rssi) == (NEAR, True, -52) and t0 < t1
    assert reader.diagnostics()["select_leak_total"] == 1
    assert raw[-1]["kind"] == "confirm" and raw[-1]["seen"] is True
    assert fake.streaming
    assert_safe(fake)


def test_confirm_miss_polls_until_the_budget():
    fake = ConfirmFake(answer=None)
    reader, results = confirm_reader(fake)
    start = time.monotonic()
    reader._confirm(fake, NEAR)
    assert time.monotonic() - start >= 0.3
    assert results[0][1:3] == (False, None)
    assert [c[2] for c in fake.frames][-2:] == [0x12, 0x27]
    assert fake.frames.count(rmt01.read_command(rmt01.CMD_INVENTORY)) > 1


def test_confirm_runs_between_rounds_at_most_every_two_seconds():
    fake = ConfirmFake(answer=-50)
    reader, results = confirm_reader(fake, source=lambda: NEAR)
    rounds = []
    reader.add_round_listener(rounds.append)
    reader.start()
    time.sleep(0.8)
    reader.stop()
    assert len(results) == 1 and len(rounds) > 2  # streaming resumed after it
    assert reader.diagnostics()["rearms_total"] == 0
    assert_safe(fake)


def test_confirm_error_reconnects_and_resends_select_mode_01():
    fake = ConfirmFake(fail_cmd=rmt01.CMD_SELECT_SET)
    offered = []

    def once():
        offered.append(1)
        return NEAR if len(offered) == 1 else None

    reader, results = confirm_reader(fake, source=once)
    reader.start()
    time.sleep(0.5)
    reader.stop()
    assert results == [] and reader.diagnostics()["reconnects_total"] >= 1
    after = fake.frames[[c[2] for c in fake.frames].index(0x0C) + 1 :]
    assert rmt01.select_mode_command(1) in after  # _configure undid mode 00
    assert_safe(fake)


def test_select_builders_refuse_bad_input():
    with pytest.raises(ValueError):
        RMT01Reader(hop=(11, 12))  # 923 MHz+ is outside the band
    with pytest.raises(ValueError):
        rmt01.set_channel_command(12)


def test_bad_pc_notice_is_skipped_without_reconnect():
    class BadPC(FakeRMT01):
        def read(self, n):
            if self.streaming:
                bad = frame(2, 0x22, b"\xc0\x30\x00\x01\x02\x00\x00")  # PC says 12 bytes
                return bad + super().read(n)
            return super().read(n)

    reader = RMT01Reader(serial_factory=lambda: BadPC(), retry_delay=0.01)
    reader.start()
    time.sleep(0.4)
    d = reader.diagnostics()  # before stop(): stopping counts as a disconnect
    reader.stop()
    assert d["bad_tag_notice_total"] > 0 and d["rounds_total"] > 0
    assert d["reconnects_total"] == 0


# ---- B-03: a silent stream is no evidence that tools left ----


class Clock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    __call__ = monotonic


@pytest.mark.parametrize("in_session", [False, True])
@pytest.mark.parametrize("answers", [False, True])
def test_only_answered_windows_count_as_rounds(
    app, database, monkeypatch, answers, in_session
):
    """answers: the module keeps replying FF 15 (rack really empty) after the
    tool is gone. Otherwise it goes mute while the VX6336 keeps inventorying."""
    clock = Clock()
    monkeypatch.setattr("utils.rmt01_reader.time", clock)

    class Port(FakeRMT01):
        def read(self, n):
            if clock.t >= 20:
                rmt._stop.set()
                return b""
            clock.t += 0.125
            vx._emit_round([])  # sees nothing, ever
            if clock.t <= 2:
                return notice(NEAR, -49)
            return frame(1, 0xFF, b"\x15") if answers else b""

    rmt = RMT01Reader()
    vx = VX6336Reader(port="/dev/none")
    multi = MultiReader([rmt, vx], primary=1, clock=clock)
    beeps = []
    multi.beep = lambda *a: beeps.append(a)
    station = Station(app, database, clock=clock)
    ToolPresenceService(
        app,
        database,
        multi,
        PresenceMonitor(1.5, clock=clock, max_missing_after=4.5),
        True,
        clock=clock,
        station=station,
        shadow=AdaptivePresence(1.5, 4.5, clock=clock),
        shadow_acts=True,
    )
    tool = database.create_tool({"name": "T", "rfid_uid": NEAR, "category": "x"})
    if in_session:
        student = database.create_student(
            {
                "name": "Budi",
                "nim": "12345678",
                "email": "budi@example.com",
                "phone": "08123456789",
                "rfid_uid": "01020301",
                "nfc_uid": "01020301",
            }
        )
        assert station.on_card(student["rfid_uid"]) == "session"
    try:
        rmt._stream(Port())
    except OSError:  # silent stream: the driver reconnects
        while clock.t < 20:
            clock.t += 0.125
            vx._emit_round([])
    status = db.session.get(Tool, int(tool["tool_id"])).status
    borrowed = Transaction.query.count()
    if not answers:
        assert (status, borrowed, beeps) == ("available", 0, [])
    elif in_session:
        assert (status, borrowed, beeps) == ("borrowed", 1, [])
    else:
        assert borrowed == 0 and len(beeps) == 1
