"""Electron EL-UHF-RMT01 reader thread, plus a VX6336 used only as a buzzer.

The RMT01 streams tag notices (multi-poll 0x27); presence expects rounds, so
the stream is cut into WINDOW-second rounds. Settings are volatile and sent on
every connect (the module forgets them on power-off). The RMT01 has no
buzzer, so alarms beep on a VX6336 that never inventories (it would share the
922 MHz band with the RMT01).
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable, Dict, Optional, Sequence

from . import rmt01, vx6336
from .rfid_reader import ScanDebouncer, _ScanState

logger = logging.getLogger(__name__)


def _open(port: str, baudrate: int):
    import serial  # pyserial; imported lazily so the mock needs nothing

    return serial.Serial(port, baudrate, timeout=0.05)


class VX6336Beeper:
    """Sends only the one-shot buzzer command 0x33; never inventories."""

    def __init__(self, port: str, addr: int = 0, serial_factory=None):
        self.port, self.addr = port, addr
        self._serial_factory = serial_factory or (lambda: _open(port, vx6336.BAUDRATE))
        self._queue: "queue.Queue[bytes]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None

    def beep(self, active: int = 2, silent: int = 2, times: int = 3) -> None:
        self._queue.put(vx6336.buzzer_command(active, silent, times, self.addr))
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._run, name="vx6336-beeper", daemon=True
            )
            self._thread.start()

    def _run(self) -> None:
        ser = None
        while True:
            command = self._queue.get()
            try:
                if ser is None:
                    ser = self._serial_factory()
                ser.reset_input_buffer()
                ser.write(command)
                ser.read(5)  # reply 05 Adr 33 00 CRC; content not needed
            except OSError as e:  # serial.SerialException subclasses OSError
                logger.warning("Beeper on %s unavailable: %s", self.port, e)
                if ser is not None:
                    try:
                        ser.close()
                    except OSError:
                        pass
                ser = None


# Mixer, IF gain, threshold. Factory 2,6,0x00B0 saturates on the strong tags
# of this rack; 1,4 doubles reads of the weak ones and still hears all (probe
# 2026-12-18). Less gain (0,x) loses tags below about -58 dBm.
DEMOD_DEFAULT = (1, 4, 0x00B0)


class RMT01Reader(_ScanState):
    mode = "rmt01"
    scan_mode = "stream"
    WINDOW = 0.1  # s of stream that counts as one inventory round
    REARM_AFTER = 1.0  # s without any frame: restart multi-poll
    LOST_AFTER = 5.0  # s without any frame: reconnect

    def __init__(
        self,
        port: str = "/dev/ttyUSB0",
        absent_timeout: float = 2.5,
        scan_duration: float = 30.0,
        retry_delay: float = 3.0,
        power_cdbm: int = 2600,
        hop: Sequence[int] = (8, 9, 10, 11),
        query: Sequence[int] = (4, 0, 0),
        demod: Sequence[int] = DEMOD_DEFAULT,
        rssi_min: Optional[int] = None,
        beeper: Optional[VX6336Beeper] = None,
        serial_factory: Optional[Callable[[], object]] = None,
    ):
        super().__init__(scan_duration)
        self.port = port
        self.retry_delay = retry_delay
        self.rssi_min = rssi_min
        self.hop = tuple(hop)
        self.beeper = beeper
        # Built now so a bad setting fails at start-up, not in the thread.
        self._setup = [
            rmt01.volatile_settings_command(),
            rmt01.set_region_command(),
            rmt01.hop_list_command(list(hop)),
            rmt01.auto_hop_command(True),
            rmt01.set_power_command(power_cdbm),
            rmt01.set_query_command(*query),
            rmt01.set_demod_command(*demod),
            rmt01.select_mode_command(1),  # no Select; undoes a probe run
        ]
        self.demod = tuple(demod)
        self._serial_factory = serial_factory or (lambda: _open(port, rmt01.BAUDRATE))
        self.debouncer = ScanDebouncer(absent_timeout)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.connected = False
        self.reader_info: Optional[rmt01.ReaderInfo] = None
        self.generation = 0
        self._rf_fingerprint: Optional[str] = None
        self._counts: Dict[str, int] = {
            "rounds_total": 0,
            "tag_reads_total": 0,
            "below_rssi_total": 0,
            "rearms_total": 0,
            "reconnects_total": 0,
            "dropped_bytes_total": 0,
        }

    # ---- public ----

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="rmt01-reader", daemon=True
        )
        self._thread.start()
        logger.info("RFID reader: RMT01 on %s", self.port)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def beep(self, active: int = 2, silent: int = 2, times: int = 3) -> None:
        if self.beeper is None:
            logger.warning("RMT01 has no buzzer and no RFID_BEEPER_PORT is set")
            return
        self.beeper.beep(active, silent, times)

    def status(self) -> dict:
        return {
            "mode": self.mode,
            "port": self.port,
            "active_port": self.port if self.connected else None,
            "connected": self.connected,
            "rf_config_fingerprint": self._rf_fingerprint,
        }

    def diagnostics(self) -> dict:
        info = self.reader_info
        return {
            **self.status(),
            **self._counts,
            "info": info._asdict() if info else None,
            "rssi_min": self.rssi_min,
            "window_s": self.WINDOW,
            "buzzer": self.beeper.port if self.beeper else None,
        }

    # ---- thread ----

    def _run(self) -> None:
        while not self._stop.is_set():
            ser = None
            try:
                ser = self._serial_factory()
                self._configure(ser)
                self.connected = True
                self._stream(ser)
            except (OSError, rmt01.ProtocolError) as e:
                if self.connected:
                    logger.warning("RMT01 on %s lost: %s", self.port, e)
                else:
                    logger.debug("RMT01 on %s unavailable: %s", self.port, e)
            except Exception:  # thread boundary
                logger.exception("RMT01 reader thread error")
            finally:
                if self.connected:
                    self._counts["reconnects_total"] += 1
                self.connected = False
                if ser is not None:
                    try:
                        ser.write(rmt01.read_command(rmt01.CMD_STOP_MULTI))
                        ser.close()
                    except OSError:
                        pass
            self._stop.wait(self.retry_delay)

    def _transact(self, ser, command: bytes) -> rmt01.Frame:
        """Send one command; return its reply. Error replies raise."""
        ser.reset_input_buffer()
        ser.write(command)
        splitter = rmt01.FrameSplitter()
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            for frame in splitter.feed(ser.read(ser.in_waiting or 1)):
                if frame.type != rmt01.TYPE_RESPONSE:
                    continue  # tag notices left over from an earlier stream
                code = rmt01.error_code(frame)
                if code is not None:
                    raise rmt01.ProtocolError(
                        "RMT01 0x{:02X} failed: 0x{:02X}".format(command[2], code)
                    )
                if frame.cmd == command[2]:
                    return frame
        raise OSError("RMT01: no reply to 0x{:02X}".format(command[2]))

    def _configure(self, ser) -> None:
        ser.write(rmt01.read_command(rmt01.CMD_STOP_MULTI))  # a stream left running
        time.sleep(0.1)
        for command in self._setup:
            self._transact(ser, command)
        hw = self._transact(ser, rmt01.module_info_command(0)).params[1:]
        sw = self._transact(ser, rmt01.module_info_command(1)).params[1:]
        power = rmt01.parse_power(
            self._transact(ser, rmt01.read_command(rmt01.CMD_POWER_GET))
        )
        query = rmt01.parse_query(
            self._transact(ser, rmt01.read_command(rmt01.CMD_QUERY_GET))
        )
        info = rmt01.ReaderInfo(
            hw.decode("ascii", "replace"),
            sw.decode("ascii", "replace"),
            power,
            self.hop,
            query["raw"],
        )
        fingerprint = "rmt01:{}:{}:p{}:h{}:q{:04x}:d{}".format(
            info.hardware,
            info.software,
            power,
            "-".join(map(str, self.hop)),
            info.query,
            "-".join(map(str, self.demod)),
        )
        if self._rf_fingerprint not in (None, fingerprint):
            logger.warning(
                "RMT01 on %s: RF config changed (%s -> %s)",
                self.port,
                self._rf_fingerprint,
                fingerprint,
            )
        self._rf_fingerprint = fingerprint
        self.reader_info = info
        self.generation += 1
        logger.info("RMT01 on %s ready: %s", self.port, fingerprint)

    def _stream(self, ser) -> None:
        splitter = rmt01.FrameSplitter()
        ser.write(rmt01.multi_inventory_command())
        window_start = last_frame = last_arm = time.monotonic()
        seen: Dict[str, int] = {}
        while not self._stop.is_set():
            chunk = ser.read(ser.in_waiting or 1)
            now = time.monotonic()
            for frame in splitter.feed(chunk):
                last_frame = now
                if frame.type != rmt01.TYPE_NOTICE:
                    continue  # FF 15 = a poll without tags
                tag = rmt01.parse_tag(frame)
                self._counts["tag_reads_total"] += 1
                if self.rssi_min is not None and tag.rssi < self.rssi_min:
                    self._counts["below_rssi_total"] += 1
                    continue
                seen[tag.epc] = max(tag.rssi, seen.get(tag.epc, -128))
            if now - window_start >= self.WINDOW:
                self._finish_round(window_start, now, list(seen))
                seen = {}
                window_start = now
            if now - last_frame > self.LOST_AFTER:
                raise OSError("RMT01 stream silent")
            if min(now - last_frame, now - last_arm) > self.REARM_AFTER:
                # The docs do not say how a finished 0x27 ends; restart it.
                self._counts["rearms_total"] += 1
                ser.write(rmt01.read_command(rmt01.CMD_STOP_MULTI))
                ser.write(rmt01.multi_inventory_command())
                last_arm = now
            self._counts["dropped_bytes_total"] = splitter.dropped

    def _finish_round(self, t0: float, t1: float, epcs: list) -> None:
        self._counts["rounds_total"] += 1
        self._emit_raw_round(
            {
                "t0": t0,
                "t1": t1,
                "statuses": [],
                "no_response": False,
                "complete": True,
                "valid": True,
                "epcs": epcs,
            }
        )
        self._emit_round(epcs)
        for epc in self.debouncer.update(epcs):
            self.report(epc)
