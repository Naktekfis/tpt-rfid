from __future__ import annotations

import threading

import pytest

from utils.nfc_reader import (
    NFCReaderMock,
    PN532Reader,
    create_nfc_reader,
    normalize_uid,
    parse_target,
)

UID = "04A1B2C3"


@pytest.mark.parametrize(
    "uid", [UID.lower(), bytes.fromhex(UID), bytearray.fromhex(UID)]
)
def test_normalize_uid(uid):
    assert normalize_uid(uid) == UID


@pytest.mark.parametrize("size", [4, 7, 10])
def test_all_iso14443a_uid_lengths(size):
    assert normalize_uid(bytes(range(size))) == bytes(range(size)).hex().upper()


@pytest.mark.parametrize(
    "uid", [None, 123, "", "00", "ZZ123456", "04:A1:B2:C3", "0" * 24]
)
def test_invalid_uid_is_rejected_without_disclosing_it(uid):
    with pytest.raises(ValueError, match="NFC UID"):
        normalize_uid(uid)


def test_debounce_tolerates_missed_read_and_retap_after_absence():
    now = [0.0]
    reader = NFCReaderMock(absent_timeout=1, clock=lambda: now[0])
    assert reader.set_present(UID)["sequence"] == 1
    now[0] = 0.3
    reader.set_present(None)
    now[0] = 0.5
    assert reader.set_present(UID) is None
    now[0] = 1.4
    assert reader.set_present(UID) is None
    now[0] = 2.5
    assert reader.set_present(UID)["sequence"] == 2


def test_explicit_mock_taps_and_sequence_cursor_return_independent_events():
    reader = create_nfc_reader()
    assert reader.latest_event() is None
    assert reader.simulate_scan(UID)["sequence"] == 1
    event = reader.latest_event()
    event["uid"] = "tampered"
    assert reader.latest_event()["uid"] == UID
    assert reader.latest_event(after_sequence=1) is None
    assert reader.simulate_scan(UID)["sequence"] == 2
    assert reader.status() == {
        "mode": "mock",
        "connected": True,
        "sequence": 2,
        "firmware": None,
    }


def test_listener_failure_and_mutation_do_not_break_other_consumers(caplog):
    reader = NFCReaderMock()
    received = []

    def broken(event):
        event["uid"] = "changed"
        raise ValueError(UID)

    reader.add_listener(broken)
    reader.add_listener(received.append)
    reader.simulate_scan(UID)
    assert received[0]["uid"] == UID
    assert reader.latest_event()["uid"] == UID
    assert UID not in caplog.text


def test_thread_reconnects_configures_sam_and_closes_bus_without_logging_uid(caplog):
    attempts = []
    buses = []
    received = threading.Event()

    class Bus:
        closed = False

        def deinit(self):
            self.closed = True

    class Device:
        firmware_version = (0x32, 1, 6, 7)
        ready = False

        def SAM_configuration(self):
            self.ready = True

        def call_function(self, command, params, response_length, timeout):
            assert self.ready
            assert timeout == 0.05 and command == 0x4A
            # Targets, tg, ATQA, SAK, UID length, UID, ATS.
            return bytes.fromhex("0101" + "0004" + "28" + "04" + UID + "0C788071")

    def factory():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError(UID)
        bus = Bus()
        buses.append(bus)
        return Device(), bus

    reader = PN532Reader(device_factory=factory, retry_delay=0.01, poll_timeout=0.05)
    reader.add_listener(lambda event: received.set())
    reader.start()
    try:
        assert received.wait(2)
        assert reader.status()["connected"]
        assert reader.status()["firmware"] == (0x32, 1, 6, 7)
        assert reader.latest_event()["uid"] == UID
        assert reader.latest_event()["card"] == {
            "atqa": "0004",
            "sak": 0x28,
            "ats": "0C788071",
        }
    finally:
        reader.stop()
    assert not reader.status()["connected"]
    assert all(bus.closed for bus in buses)
    assert len(attempts) >= 2
    assert UID not in caplog.text


def test_real_reader_disallows_mock_injection_and_factory_has_no_side_effect():
    calls = []
    reader = create_nfc_reader(enabled=True, device_factory=lambda: calls.append(1))
    assert calls == []
    with pytest.raises(RuntimeError, match="disabled"):
        reader.simulate_scan(UID)
    assert not reader.status()["connected"]


def test_parse_target_handles_empty_and_truncated_answers():
    assert parse_target(None) == (None, None)
    assert parse_target(bytes([0])) == (None, None)
    assert parse_target(bytes.fromhex("0101000428040102")) == (None, None)


def test_crc_a_matches_iso14443_vector():
    from utils.nfc_reader import crc_a

    assert crc_a(b"\x50\x00") == b"\x57\xcd"  # HLTA


def _fake_card(uid: bytes, atqa_wire: bytes, sak: int, ats: bytes = b""):
    """Answers like a card in the field, CRC included where ISO adds it."""
    from utils.nfc_reader import crc_a

    levels = [uid] if len(uid) == 4 else [b"\x88" + uid[:3], uid[3:]]
    sent = []

    def transceive(frame, tx_last_bits=0):
        sent.append(frame)
        if frame == b"\x52":
            assert tx_last_bits == 7
            return atqa_wire
        if frame[0] == 0xE0:
            assert frame[1] == 0x50 and frame[2:] == crc_a(frame[:2])
            return ats + crc_a(ats)
        level = (frame[0] - 0x93) // 2
        part = levels[level]
        if frame[1] == 0x20:
            return part + bytes([part[0] ^ part[1] ^ part[2] ^ part[3]])
        if frame[1] == 0x70:
            assert frame[-2:] == crc_a(frame[:-2])
            last = level == len(levels) - 1
            answer = bytes([sak if last else 0x04])
            return answer + crc_a(answer)
        raise AssertionError(frame)

    return transceive, sent


def test_rc522_reads_ktm_like_the_pn532():
    from utils.nfc_reader import read_card

    ats = bytes.fromhex("0D78007003990200D103042201")
    transceive, sent = _fake_card(bytes.fromhex(UID), b"\x04\x00", 0x28, ats)
    uid, card = read_card(transceive)
    assert uid.hex().upper() == UID
    # Same (ATQA, SAK, ATS) the PN532 measured on a KTM (utils/nfc_policy.py).
    assert card == {"atqa": "0004", "sak": 0x28, "ats": ats.hex().upper()}
    assert sent[-1][:2] == b"\xe0\x50"


def test_rc522_cascades_seven_byte_uid_and_skips_rats_for_classic():
    from utils.nfc_reader import read_card

    uid7 = bytes.fromhex("04112233445566")
    uid, card = read_card(_fake_card(uid7, b"\x44\x03", 0x08)[0])
    assert uid == uid7
    assert card == {"atqa": "0344", "sak": 0x08, "ats": ""}


def test_rc522_no_card_and_garbled_frame():
    from utils.nfc_reader import CardError, read_card

    assert read_card(lambda frame, bits=0: None) == (None, None)
    with pytest.raises(CardError):
        read_card(lambda frame, bits=0: b"\x04\x00" if frame == b"\x52" else b"\x01")


def test_rc522_reader_publishes_and_reconnects_when_chip_vanishes(caplog):
    from utils.nfc_reader import RC522Reader

    received = threading.Event()
    devices = []

    class Device:
        closed = False
        polls = 0

        def init(self):
            if self.polls >= 3:
                raise RuntimeError("RC522 not answering")
            return 0x92

        def version(self):
            self.polls += 1
            return 0x92 if self.polls < 3 else 0xFF  # unplugged on poll 3

        def read(self):
            return bytes.fromhex(UID), {"atqa": "0004", "sak": 0x28, "ats": ""}

        def deinit(self):
            self.closed = True

    def factory():
        device = Device()
        devices.append(device)
        return device, device

    reader = create_nfc_reader(
        enabled=True, model="rc522", device_factory=factory, retry_delay=0.01
    )
    assert isinstance(reader, RC522Reader)
    reader.add_listener(lambda event: received.set())
    reader.start()
    try:
        assert received.wait(2)
        assert reader.latest_event()["uid"] == UID
        for _ in range(200):
            if len(devices) >= 2:
                break
            threading.Event().wait(0.01)
    finally:
        reader.stop()
    assert len(devices) >= 2 and all(d.closed for d in devices)
    assert UID not in caplog.text


def test_unknown_reader_model_is_rejected():
    with pytest.raises(ValueError, match="NFC_READER_MODEL"):
        create_nfc_reader(enabled=True, model="acr122")


def test_pn532_uart_model_is_selected_with_port():
    reader = create_nfc_reader(enabled=True, model="pn532_uart", port="/dev/ttyUSB7")
    assert reader.mode == "pn532_uart" and reader.port == "/dev/ttyUSB7"
    assert create_nfc_reader(enabled=True, model="pn532").mode == "pn532"


def test_rc522_writes_fifo_one_byte_per_transfer():
    from utils.nfc_reader import RC522

    class Spi:
        transfers = []

        def xfer2(self, data):
            self.transfers.append(list(data))
            return [0] * len(data)

    spi = Spi()
    RC522(spi)._write(0x09, 0x93, 0x20)
    assert spi.transfers == [[0x12, 0x93], [0x12, 0x20]]


def test_rc522_brownout_reinitialises_without_disconnect_or_second_tap():
    from utils.nfc_reader import RC522Reader

    now = [0.0]

    class Device:
        inits = 0
        glitch = True

        def init(self):
            self.inits += 1
            return 0x82

        def version(self):
            if self.glitch:
                self.glitch = False
                return 0x00  # chip reset by a supply dip
            return 0x82

        def read(self):
            return bytes.fromhex(UID), {"atqa": "0004", "sak": 0x28, "ats": ""}

    reader = RC522Reader(clock=lambda: now[0])
    device = Device()
    assert reader.poll_once(device) is None
    assert device.inits == 1
    assert reader.poll_once(device)["sequence"] == 1
    now[0] = 0.5
    assert reader.poll_once(device) is None  # still the same tap


def test_pn532_reconnects_after_many_consecutive_errors():
    from utils.nfc_reader import MAX_CONSECUTIVE_ERRORS

    class Device:
        fail = True

        def call_function(self, *a, **k):
            if self.fail:
                raise RuntimeError("hung")
            return b""  # no card

    reader, device = PN532Reader(), Device()
    for _ in range(MAX_CONSECUTIVE_ERRORS - 1):
        assert reader.poll_once(device) is None
    device.fail = False
    reader.poll_once(device)  # a normal reply resets the count
    device.fail = True
    for _ in range(MAX_CONSECUTIVE_ERRORS - 1):
        assert reader.poll_once(device) is None
    with pytest.raises(OSError):
        reader.poll_once(device)
