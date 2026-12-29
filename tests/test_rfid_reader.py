import time

import pytest

from tests.test_vx6336 import EPC_A, EPC_B, inventory_data, response_frame
from utils import vx6336
from utils.rfid_reader import (
    BeamTurns,
    MultiReader,
    ReaderSightings,
    RFIDReaderMock,
    ScanDebouncer,
    VX6336Reader,
    create_rfid_reader,
)


class FakeSerial:
    """Answers each command with the next scripted list of response frames."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.written = []
        self._out = b""
        self.closed = False

    @property
    def in_waiting(self):
        return len(self._out)

    def reset_input_buffer(self):
        self._out = b""

    def write(self, data):
        self.written.append(bytes(data))
        if self.replies:
            self._out += b"".join(self.replies.pop(0))

    def read(self, n):
        chunk, self._out = self._out[:n], self._out[n:]
        return chunk

    def close(self):
        self.closed = True


def inv(*epcs, status=0x01):
    return response_frame(0x01, status, inventory_data(*epcs))


NO_TAG = response_frame(0x01, vx6336.STATUS_NO_TAG)
BEEP_OK = response_frame(0x35, 0x00)


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_debouncer_reports_once_per_presence():
    clock = Clock()
    d = ScanDebouncer(absent_timeout=2.0, clock=clock)
    assert d.update([EPC_A]) == [EPC_A]
    clock.t = 1.0
    assert d.update([EPC_A]) == []
    clock.t = 2.5  # still within 2 s of the last sighting at t=1
    assert d.update([EPC_A, EPC_B]) == [EPC_B]
    clock.t = 5.0  # both gone long enough
    assert d.update([]) == []
    assert d.update([EPC_A]) == [EPC_A]


def make_reader(replies):
    reader = VX6336Reader(port="fake", absent_timeout=10)
    reader.response_timeout = 0.2
    return reader, FakeSerial(replies)


def test_poll_reports_new_epc_and_debounces():
    reader, ser = make_reader([[inv(EPC_A)], [inv(EPC_A)], [NO_TAG]])
    assert reader.poll_once(ser) == [EPC_A]
    assert reader.get_current_uid() == EPC_A
    assert ser.written[0] == vx6336.inventory_command()
    assert reader.poll_once(ser) == []
    assert reader.poll_once(ser) == []


def test_clear_does_not_rereport_tag_still_on_reader():
    """Student card left on the reader must not be taken as the tool tag."""
    reader, ser = make_reader([[inv(EPC_A)], [inv(EPC_A)], [inv(EPC_A, EPC_B)]])
    reader.poll_once(ser)
    reader.clear()
    reader.poll_once(ser)
    assert reader.get_current_uid() is None
    reader.poll_once(ser)
    assert reader.get_current_uid() == EPC_B


def test_multi_frame_inventory_collected():
    reader, ser = make_reader([[inv(EPC_A, status=0x03), inv(EPC_B, status=0x01)]])
    assert reader.poll_once(ser) == [EPC_A, EPC_B]


def test_no_reply_times_out_cleanly():
    reader, ser = make_reader([])
    assert reader.poll_once(ser) == []
    assert reader.diagnostics()["no_response_total"] == 1


def test_round_diagnostics_separate_serial_and_listener_delay(monkeypatch):
    clock = Clock()
    monkeypatch.setattr("utils.rfid_reader.time.monotonic", clock)
    reader, ser = make_reader([[inv(EPC_A)], [inv(EPC_A)]])
    transact = reader._transact

    def measured_transact(*args):
        responses = transact(*args)
        clock.t += 0.025
        return responses

    def slow_listener(epcs):
        clock.t += 0.3

    monkeypatch.setattr(reader, "_transact", measured_transact)
    reader.add_round_listener(slow_listener)
    reader.poll_once(ser)
    reader.poll_once(ser)
    diagnostics = reader.diagnostics()
    assert diagnostics["inventory"]["mean_ms"] == 25
    assert diagnostics["listeners"]["mean_ms"] == 300
    assert diagnostics["total"]["mean_ms"] == 325
    assert diagnostics["round_hz"] == 3.077
    assert diagnostics["round_errors_total"] == 0
    assert EPC_A not in str(diagnostics)


def test_round_diagnostics_are_bounded_and_count_errors(monkeypatch):
    reader, ser = make_reader([[NO_TAG]] * 125)
    for _ in range(125):
        reader.poll_once(ser)
    diagnostics = reader.diagnostics()
    assert diagnostics["rounds_total"] == 125
    assert diagnostics["inventory"]["samples"] == 120

    def disconnected(*args):
        raise OSError("serial disconnected")

    monkeypatch.setattr(reader, "_transact", disconnected)
    with pytest.raises(OSError):
        reader.poll_once(ser)
    assert reader.diagnostics()["round_errors_total"] == 1
    assert reader.diagnostics()["rounds_total"] == 126


@pytest.mark.parametrize(
    "failure",
    [
        [],
        [response_frame(0x01, 0xFF)],
        [inv(EPC_B, status=0x03)],
        [inv(EPC_B, status=0x02)],
        [response_frame(0x01, 0x01)],
    ],
)
def test_failed_or_partial_inventory_does_not_advance_presence(failure, monkeypatch):
    from utils.presence import PresenceMonitor

    clock = Clock()
    reader, ser = make_reader([[inv(EPC_A)], failure, [NO_TAG]])
    reader.response_timeout = 0
    monitor = PresenceMonitor(missing_after=5, clock=clock)
    events = []
    reader.add_round_listener(lambda epcs: events.extend(monitor.update(epcs)))
    # Script the transaction without waiting on the real monotonic clock.
    replies = [
        [vx6336.parse_response(frame) for frame in frames]
        for frames in [[inv(EPC_A)], failure, [NO_TAG]]
    ]
    monkeypatch.setattr(reader, "_transact", lambda *args: replies.pop(0))
    reader.poll_once(ser)
    clock.t = 10
    reader.poll_once(ser)
    assert [event.kind for event in events] == ["new"]
    assert monitor.snapshot()[EPC_A]["state"] == "present"
    assert reader.diagnostics()["skipped_presence_rounds_total"] == 1
    reader.poll_once(ser)
    assert [event.kind for event in events] == ["new", "left"]


def test_thread_reads_info_then_polls_and_survives_missing_port():
    info = response_frame(0x21, 0x00, bytes((3, 1, 0x0C, 2, 0x4E, 0, 0x1A, 3)))
    attempts = []

    def factory():
        attempts.append(1)
        if len(attempts) == 1:
            raise OSError("no such port")
        return FakeSerial([[info], [BEEP_OK], [inv(EPC_A)]])

    reader = VX6336Reader(port="fake", retry_delay=0.01, serial_factory=factory)
    reader.start()
    try:
        deadline = time.monotonic() + 3
        while reader.get_current_uid() is None and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        reader.stop()
    assert reader.get_current_uid() == EPC_A
    assert reader.reader_info.scan_time == 3
    assert len(attempts) >= 2


def test_connect_reads_beep_mode_without_changing_settings():
    info = response_frame(0x21, 0x00, bytes((3, 1, 0x0C, 2, 0x4E, 0, 0x1A, 3)))
    ser = FakeSerial([[info], [BEEP_OK], [NO_TAG]])
    reader = VX6336Reader(port="fake", retry_delay=0.01, serial_factory=lambda: ser)
    reader.start()
    try:
        deadline = time.monotonic() + 3
        while len(ser.written) < 3 and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        reader.stop()
    assert ser.written[0] == vx6336.reader_info_command()
    assert ser.written[1] == vx6336.beep_mode_command(0x00)
    assert ser.written[2] == vx6336.inventory_command()
    assert all(command[2] in (0x21, 0x35, 0x01) for command in ser.written)
    assert all(command[3] == 0x00 for command in ser.written if command[2] == 0x35)


def test_round_listener_gets_every_round_and_survives_errors():
    reader, ser = make_reader([[inv(EPC_A, EPC_B)], [NO_TAG]])
    rounds = []

    def boom(epcs):
        raise RuntimeError("listener bug")

    reader.add_round_listener(boom)
    reader.add_round_listener(rounds.append)
    reader.poll_once(ser)
    reader.poll_once(ser)
    assert rounds == [[EPC_A, EPC_B], []]
    assert reader.diagnostics()["listener_errors_total"] == 2


def test_completed_empty_inventory_is_a_valid_presence_round():
    reader, ser = make_reader([[inv()]])
    rounds = []
    reader.add_round_listener(rounds.append)
    reader.poll_once(ser)
    assert rounds == [[]]
    assert reader.diagnostics()["skipped_presence_rounds_total"] == 0


def test_uhf_diagnostics_endpoint_requires_admin_and_returns_aggregates(client):
    denied = client.get(
        "/api/admin/diagnostics/uhf", headers={"Accept": "application/json"}
    )
    assert denied.status_code == 401
    with client.session_transaction() as session:
        session["admin_logged_in"] = True
    response = client.get("/api/admin/diagnostics/uhf")
    assert response.status_code == 200
    data = response.get_json()
    assert data["reader"]["mode"] == "mock"
    assert "missing_after_s" in data["presence"]
    assert "sighting_gap" in data["presence"]
    assert "unknown_epcs" not in data["presence"]


def test_beep_is_queued_and_sent_between_rounds():
    reader, ser = make_reader([[response_frame(0x33, 0x00)], [NO_TAG]])
    reader.beep(2, 2, 3)
    assert ser.written == []
    reader.poll_once(ser)
    assert ser.written[0] == vx6336.buzzer_command(2, 2, 3)
    assert ser.written[1] == vx6336.inventory_command()


def test_mock_set_present_emits_rounds_and_stops():
    reader = RFIDReaderMock()
    rounds = []
    reader.add_round_listener(rounds.append)
    assert reader._round_thread is None
    reader.set_present([EPC_A])
    try:
        deadline = time.monotonic() + 3
        while not rounds and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        reader.stop()
    assert rounds[0] == [EPC_A]
    reader.beep()


def test_factory_returns_mock_by_default():
    reader = create_rfid_reader(enabled=False, port="/dev/null")
    assert isinstance(reader, RFIDReaderMock)
    reader.simulate_scan("ABC")
    assert reader.get_current_uid() == "ABC"
    reader.clear()
    assert reader.get_current_uid() is None


def test_rfid_status_endpoint(client):
    data = client.get("/api/rfid/status").get_json()
    assert data == {"success": True, "mode": "mock"}


def test_buzzer_backlog_interleaves_with_inventory_in_fifo_order():
    beep_ok = response_frame(0x33, 0x00)
    reader, ser = make_reader(
        [[beep_ok], [inv(EPC_A)], [beep_ok], [inv(EPC_B)], [beep_ok], [NO_TAG]]
    )
    patterns = [(1, 2, 3), (4, 5, 6), (7, 8, 9)]
    rounds = []
    reader.add_round_listener(rounds.append)
    for pattern in patterns:
        reader.beep(*pattern)

    assert reader.poll_once(ser) == [EPC_A]
    assert ser.written == [
        vx6336.buzzer_command(*patterns[0]),
        vx6336.inventory_command(),
    ]
    assert reader.poll_once(ser) == [EPC_B]
    assert ser.written[2:] == [
        vx6336.buzzer_command(*patterns[1]),
        vx6336.inventory_command(),
    ]
    reader.poll_once(ser)
    assert ser.written[4:] == [
        vx6336.buzzer_command(*patterns[2]),
        vx6336.inventory_command(),
    ]
    assert reader._commands.empty()
    assert rounds == [[EPC_A], [EPC_B], []]


def test_buzzer_backlog_delays_inventory_by_only_one_transaction(monkeypatch):
    clock = Clock()
    monkeypatch.setattr("utils.rfid_reader.time.monotonic", clock)
    reader, ser = make_reader([[response_frame(0x33, 0x00)], [inv(EPC_A)]])
    transact = reader._transact
    inventory_started = []

    def slow_buzzer_transaction(serial, command, expect_cmd):
        if expect_cmd == vx6336.CMD_INVENTORY:
            inventory_started.append(clock.t)
        responses = transact(serial, command, expect_cmd)
        if expect_cmd == vx6336.CMD_ACOUSTO_OPTIC:
            clock.t += 0.15
        return responses

    monkeypatch.setattr(reader, "_transact", slow_buzzer_transaction)
    for _ in range(8):
        reader.beep()

    assert reader.poll_once(ser) == [EPC_A]
    assert inventory_started == [0.15]
    assert reader._commands.qsize() == 7
    assert reader.diagnostics()["queued_commands"]["mean_ms"] == 150
    buzzer = reader.diagnostics()["buzzer"]
    assert buzzer["enqueued_total"] == 8
    assert buzzer["dequeued_total"] == 1
    assert buzzer["write_calls_total"] == buzzer["write_returns_total"] == 1
    assert buzzer["responses_total"] == buzzer["success_responses_total"] == 1
    assert buzzer["timings"]["transaction"]["mean_ms"] == 150


def test_buzzer_diagnostics_distinguish_timeout_and_keep_no_identifiers():
    reader, ser = make_reader([[]])
    reader.beep()
    reader._send_queued(ser)
    diagnostics = reader.diagnostics()["buzzer"]
    assert diagnostics["enqueued_total"] == diagnostics["dequeued_total"] == 1
    assert diagnostics["write_calls_total"] == diagnostics["write_returns_total"] == 1
    assert diagnostics["no_response_total"] == 1
    assert diagnostics["responses_total"] == 0
    assert "epc" not in str(diagnostics).lower()


def test_buzzer_diagnostics_count_dequeue_blocked_by_recovery(monkeypatch):
    reader, ser = make_reader([])
    reader.beep()
    monkeypatch.setattr(reader, "_recover_pending", lambda serial: False)
    reader._send_queued(ser)
    diagnostics = reader.diagnostics()["buzzer"]
    assert diagnostics["dequeued_total"] == 1
    assert diagnostics["dequeued_without_write_total"] == 1
    assert diagnostics["write_calls_total"] == 0


class _StubReader(RFIDReaderMock):
    def __init__(self, connected=True):
        super().__init__()
        self.connected = connected
        self.beeps = []
        self.started = False

    def start(self):
        self.started = True

    def beep(self, active=2, silent=2, times=3):
        self.beeps.append((active, silent, times))

    def status(self):
        return {"mode": "stub", "connected": self.connected}


def test_multi_reader_forwards_rounds_from_every_reader():
    from utils.presence import PresenceMonitor

    now = [0.0]
    monitor = PresenceMonitor(missing_after=1.5, clock=lambda: now[0])
    a, b = _StubReader(), _StubReader()
    multi = MultiReader([a, b])
    multi.add_round_listener(monitor.update)
    for _ in range(10):  # EPC_B only ever on reader b, rounds interleaved
        a._emit_round([EPC_A])
        b._emit_round([EPC_B])
        now[0] += 0.5
    snap = monitor.snapshot()
    assert snap[EPC_A]["state"] == "present"
    assert snap[EPC_B]["state"] == "present"


def test_multi_reader_beeps_primary_and_merges_status():
    a, b = _StubReader(), _StubReader(connected=False)
    multi = MultiReader([a, b], primary=1)
    multi.start()
    assert a.started and b.started
    multi.beep(times=7)
    assert b.beeps == [(2, 2, 7)] and a.beeps == []
    status = multi.status()
    assert status["mode"] == "multi" and status["connected"] is False
    assert [r["connected"] for r in status["readers"]] == [True, False]
    multi.report("ABC")
    assert multi.get_current_uid() == "ABC"
    multi.clear()
    assert multi.get_current_uid() is None
    with pytest.raises(ValueError):
        MultiReader([a], primary=1)


def test_create_rfid_reader_with_ports():
    multi = create_rfid_reader(
        enabled=True, ports=["/dev/null1", "/dev/null2"], primary=1, absent_timeout=1
    )
    assert isinstance(multi, MultiReader)
    assert [r.port for r in multi.readers] == ["/dev/null1", "/dev/null2"]
    assert multi.primary is multi.readers[1]
    single = create_rfid_reader(enabled=True, port="/dev/x", ports=["/dev/only"])
    assert isinstance(single, VX6336Reader) and single.port == "/dev/only"
    assert isinstance(
        create_rfid_reader(enabled=False, ports=["a", "b"]), RFIDReaderMock
    )


def test_multi_reader_current_uid_is_newest_scan_of_any_reader():
    a, b = _StubReader(), _StubReader()
    multi = MultiReader([a, b])
    a.report("FROM_A")
    time.sleep(0.01)
    b.report("FROM_B")
    assert multi.get_current_uid() == "FROM_B"
    b.clear()
    assert multi.get_current_uid() == "FROM_A"


def test_reader_sightings_rate_and_age_over_window():
    now = [0.0]
    sightings = ReaderSightings(window=10, clock=lambda: now[0])
    for i in range(20):  # EPC_A every round, EPC_B every 4th round
        sightings.add([EPC_A] + ([EPC_B] if i % 4 == 0 else []))
        now[0] += 0.5
    snap = sightings.snapshot()
    assert snap[EPC_A]["rate"] == 100
    assert snap[EPC_B]["rate"] == 25
    assert snap[EPC_B]["age_s"] == 2.0
    now[0] += 11  # window passes with no rounds
    assert sightings.snapshot() == {}


def test_multi_reader_sightings_per_reader():
    a, b = _StubReader(), _StubReader()
    multi = MultiReader([a, b])
    a._emit_round([EPC_A])
    b._emit_round([EPC_A, EPC_B])
    b._emit_round([])
    sightings = multi.sightings()
    assert sightings[EPC_A][0]["rate"] == 100 and sightings[EPC_A][1]["rate"] == 50
    assert sightings[EPC_B][0] is None and sightings[EPC_B][1]["rate"] == 50


def test_claim_reader_port_falls_back_to_free_bridge(tmp_path, monkeypatch):
    from utils import rfid_reader as rr

    monkeypatch.setattr(rr, "_configured_ports", set())
    monkeypatch.setattr(rr, "_claimed_ports", set())
    a, b = tmp_path / "ttyUSB0", tmp_path / "ttyUSB1"
    a.write_text("")
    b.write_text("")
    named = tmp_path / "rfid-reader-2"
    named.symlink_to(b)
    missing = str(tmp_path / "rfid-reader-1")
    rr._configured_ports.update({missing, str(named)})
    devices = lambda: [str(a), str(b)]  # noqa: E731

    assert rr.claim_reader_port(missing, False, devices) is None
    # The bridge behind reader 2's name is not taken by the fallback.
    assert rr.claim_reader_port(missing, True, devices) == str(a)
    assert rr.claim_reader_port(str(named), True, devices) == str(named)
    # Both held: nothing left for another missing name.
    assert rr.claim_reader_port(str(tmp_path / "rfid-reader-3"), True, devices) is None
    rr.release_reader_port(str(a))
    assert rr.claim_reader_port(missing, True, devices) == str(a)


def test_reader_serial_devices_reads_usb_ids(tmp_path):
    from utils.rfid_reader import reader_serial_devices

    sys_tty = tmp_path / "class"
    sys_tty.mkdir()
    for name, vid in (("ttyUSB0", "1a86"), ("ttyUSB1", "10c4")):
        usb = tmp_path / "devices" / name / "1-2.1"
        interface = usb / "1-2.1:1.0"
        (interface / name).mkdir(parents=True)
        (usb / "idVendor").write_text(vid + "\n")
        (usb / "idProduct").write_text("7523\n")
        (sys_tty / name).mkdir()
        (sys_tty / name / "device").symlink_to(interface / name)
    assert reader_serial_devices(str(sys_tty)) == ["/dev/ttyUSB0"]


def test_beam_turns_alternate_and_skip_a_disconnected_reader():
    import threading
    from types import SimpleNamespace

    readers = [SimpleNamespace(connected=True), SimpleNamespace(connected=True)]
    turns = BeamTurns(readers, wait=5.0)
    order, inside = [], []

    def run(index):
        for _ in range(5):
            with turns.turn(index):
                inside.append(index)
                assert len(inside) == 1  # never two inventories at once
                order.append(index)
                time.sleep(0.002)
                inside.pop()

    threads = [threading.Thread(target=run, args=(i,)) for i in (1, 0)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert order == [0, 1] * 5

    readers[1].connected = False  # reader 1 gone: reader 0 does not wait
    started = time.monotonic()
    for _ in range(3):
        with turns.turn(0):
            pass
    assert time.monotonic() - started < 1.0


def _hold_turn(turns, index, seconds, log):
    with turns.turn(index) as granted:
        log.append(("in", index, granted))
        time.sleep(seconds)
        log.append(("out", index))


def test_beam_turns_never_overlap_when_the_owner_outlasts_the_turn_wait():
    import threading
    from types import SimpleNamespace

    readers = [SimpleNamespace(connected=True), SimpleNamespace(connected=True)]
    turns = BeamTurns(readers, wait=0.05)  # turn expiry far below the inventory
    log = []
    a = threading.Thread(target=_hold_turn, args=(turns, 0, 0.4, log))
    a.start()
    time.sleep(0.05)
    b = threading.Thread(target=_hold_turn, args=(turns, 1, 0, log))
    b.start()
    a.join(2)
    b.join(2)
    assert log == [("in", 0, True), ("out", 0), ("in", 1, True), ("out", 1)]


def test_beam_turns_hold_rf_until_an_unfinished_inventory_is_recovered():
    import threading
    from types import SimpleNamespace

    owner = SimpleNamespace(connected=True, _pending_response=None)
    other = SimpleNamespace(connected=True, _pending_response=None)
    turns = BeamTurns([owner, other], wait=0.05)
    with turns.turn(0):  # inventory times out: no terminal frame seen
        owner._pending_response = (vx6336.CMD_INVENTORY, None, time.monotonic() + 5)
    log = []
    b = threading.Thread(target=_hold_turn, args=(turns, 1, 0, log))
    b.start()
    time.sleep(0.3)
    assert log == []  # the owner may still transmit
    with turns.turn(0) as granted:  # the owner itself may go on to recover
        assert granted
        owner._pending_response = None  # late terminal drained
    b.join(2)
    assert log[0] == ("in", 1, True)
    snapshot = turns.snapshot()
    assert snapshot["recovery_holds_total"] == 1
    assert snapshot["scan_mode"] == "strict_alternate"


def test_beam_turns_recovery_hold_ends_at_the_guard_deadline():
    from types import SimpleNamespace

    owner = SimpleNamespace(connected=True, _pending_response=None)
    turns = BeamTurns([owner, SimpleNamespace(connected=True)], wait=0.05)
    with turns.turn(0):  # then the owner is unplugged, nobody recovers it
        owner._pending_response = (vx6336.CMD_INVENTORY, None, time.monotonic() + 0.2)
    owner.connected = False
    started = time.monotonic()
    with turns.turn(1) as granted:
        assert granted
    assert 0.15 <= time.monotonic() - started < 1.0


def test_beam_turns_stop_cancels_a_waiting_reader():
    import threading
    from types import SimpleNamespace

    stop = threading.Event()
    readers = [
        SimpleNamespace(connected=True),
        SimpleNamespace(connected=True, _stop=stop),
    ]
    turns = BeamTurns(readers, wait=0.05)
    log = []
    a = threading.Thread(target=_hold_turn, args=(turns, 0, 1.0, log))
    a.start()
    time.sleep(0.05)
    started = time.monotonic()
    stop.set()
    with turns.turn(1) as granted:
        assert not granted  # no lease: the transaction must not write
    assert time.monotonic() - started < 0.5
    a.join(2)
    assert turns.snapshot()["cancelled_waits_total"] == 1


def test_inventory_round_carries_accepted_flag_only_after_parsing(monkeypatch):
    reader, ser = make_reader([])
    replies = [
        [vx6336.parse_response(frame) for frame in frames]
        for frames in [[inv(EPC_A, status=0x03)], [inv(EPC_A)]]
    ]
    monkeypatch.setattr(reader, "_transact", lambda *args: replies.pop(0))
    raw = []
    reader.add_raw_round_listener(raw.append)
    reader.poll_once(ser)
    reader.poll_once(ser)
    assert [r["accepted_for_presence"] for r in raw] == [False, True]


def test_beam_turns_priority_keeps_the_turn_at_most_twice_in_a_row():
    from types import SimpleNamespace

    readers = [SimpleNamespace(connected=True), SimpleNamespace(connected=True)]
    turns = BeamTurns(readers, wait=0.05)
    turns.priority = lambda: 0  # reader 0 sees the suspect tag
    order = []
    for _ in range(6):
        nxt = turns._next
        with turns.turn(nxt):
            order.append(nxt)
    assert order == [0, 0, 1, 0, 0, 1]
    assert turns.snapshot()["priority_turns_total"] == 2
    turns.priority = lambda: None  # no suspects: plain alternation
    order = []
    for _ in range(4):
        nxt = turns._next
        with turns.turn(nxt):
            order.append(nxt)
    assert order == [0, 1, 0, 1]


def test_multi_reader_beam_turns_ignore_readers_without_beam():
    class Child:
        connected = True
        _pending_response = None

        def __init__(self, beam=False):
            if beam:
                self.beam = None

        def add_round_listener(self, fn):
            pass

    plain, beamer = Child(), Child(beam=True)
    MultiReader([plain, beamer])
    t0 = time.monotonic()
    with beamer.beam() as granted:
        assert granted
    with beamer.beam() as granted:  # second round: no 0.5 s skip wait
        assert granted
    assert time.monotonic() - t0 < 0.4


def test_vx6336_beep_queue_is_bounded():
    reader = VX6336Reader(port="/dev/null")
    for _ in range(20):
        reader.beep()
    assert reader._commands.qsize() == 8


def test_claim_is_released_while_its_alias_is_gone(tmp_path, monkeypatch):
    """B-06: on unplug the udev alias vanishes before the port is released."""
    from utils import rfid_reader as rr

    monkeypatch.setattr(rr, "_configured_ports", set())
    monkeypatch.setattr(rr, "_claimed_ports", set())
    a, b = tmp_path / "ttyUSB0", tmp_path / "ttyUSB1"
    a.write_text("")
    b.write_text("")
    alias = tmp_path / "rfid-reader-1"
    alias.symlink_to(a)

    assert rr.claim_reader_port(str(alias), False) == str(alias)
    alias.unlink()
    rr.release_reader_port(str(alias))
    alias.symlink_to(a)
    assert rr.claim_reader_port(str(alias), False) == str(alias)

    # The alias moved: releasing it leaves another reader's claim alone.
    alias.unlink()
    alias.symlink_to(b)
    assert rr.claim_reader_port(str(b), False) == str(b)
    rr.release_reader_port(str(alias))
    assert rr.claim_reader_port(str(a), False) == str(a)
    assert rr.claim_reader_port(str(b), False) is None
