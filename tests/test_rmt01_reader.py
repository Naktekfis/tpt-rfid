"""RMT01 driver against a fake serial port (behaviour seen on the Jetson 2026-12-18)."""

from __future__ import annotations

import threading
import time

import pytest

from utils import rmt01, vx6336
from utils.rfid_reader import MultiReader, RFIDReaderMock, create_rfid_reader
from utils.rmt01_reader import RMT01Reader, VX6336Beeper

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
    # Legacy models ignore the RMT01 options.
    assert (
        create_rfid_reader(
            enabled=True, model="vx6336", rmt01={"power_cdbm": 2000}
        ).mode
        == "vx6336"
    )
