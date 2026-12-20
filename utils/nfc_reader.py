"""Read-only NFC card identity (RC522 SPI or PN532 I2C), independent of UHF tool presence."""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Callable, Optional

from .device_lock import DeviceLock
from .rfid_reader import ScanDebouncer

logger = logging.getLogger(__name__)


def normalize_uid(uid) -> str:
    """Canonical ISO14443A UID; reject malformed values without echoing them."""
    if isinstance(uid, (bytes, bytearray)):
        value = bytes(uid).hex().upper()
    elif isinstance(uid, str):
        value = uid.strip().upper()
    else:
        raise ValueError("NFC UID must be hex text or bytes")
    if len(value) not in (8, 14, 20) or re.fullmatch(r"[0-9A-F]+", value) is None:
        raise ValueError("NFC UID must contain 4, 7 or 10 bytes")
    return value


_CMD_IN_LIST_PASSIVE_TARGET = 0x4A
MAX_CONSECUTIVE_ERRORS = 25  # poll errors in a row before a reconnect
# ISO-DEP cards append their ATS (KTM: 13 bytes); the library default of 19
# bytes truncates that frame and fails its checksum.
_TARGET_RESPONSE_LENGTH = 48


def parse_target(response):
    """(uid, chip data) from an InListPassiveTarget answer; (None, None) if empty."""
    if not response or response[0] != 1 or len(response) < 6:
        return None, None
    uid_length = response[5]
    if len(response) < 6 + uid_length:
        return None, None
    uid = bytes(response[6 : 6 + uid_length])
    card = {
        "atqa": bytes(response[2:4]).hex().upper(),
        "sak": response[4],
        "ats": bytes(response[6 + uid_length :]).hex().upper(),
    }
    return uid, card


class NFCReaderMock:
    """Thread-safe event source; simulate_scan represents one explicit tap."""

    mode = "mock"

    def __init__(
        self, absent_timeout: float = 1.0, clock: Callable[[], float] = time.monotonic
    ):
        if absent_timeout <= 0:
            raise ValueError("absent_timeout must be positive")
        self._clock = clock
        self._lock = threading.Lock()
        self._debouncer = ScanDebouncer(absent_timeout, clock)
        self._sequence = 0
        self._event: Optional[dict] = None
        self._listeners = []
        self._connected = True
        self._firmware = None

    def add_listener(self, callback: Callable[[dict], None]) -> None:
        """Callbacks run on the polling thread; they must return promptly."""
        with self._lock:
            self._listeners.append(callback)

    def latest_event(self, after_sequence: int = 0) -> Optional[dict]:
        with self._lock:
            if self._event is None or self._sequence <= after_sequence:
                return None
            return dict(self._event)

    def status(self) -> dict:
        with self._lock:
            return {
                "mode": self.mode,
                "connected": self._connected,
                "sequence": self._sequence,
                "firmware": self._firmware,
            }

    def _publish(
        self, uid: str, debounce: bool = False, card: Optional[dict] = None
    ) -> Optional[dict]:
        with self._lock:
            if debounce and not self._debouncer.update([uid]):
                return None
            self._sequence += 1
            event = {
                "sequence": self._sequence,
                "uid": uid,
                "card": dict(card) if card else None,
                "observed_at": self._clock(),
            }
            self._event = event
            listeners = list(self._listeners)
        for callback in listeners:
            try:
                callback(dict(event))
            except Exception:  # listener boundary; never log card values
                logger.error("NFC event listener failed")
        return dict(event)

    def simulate_scan(self, uid, card: Optional[dict] = None) -> dict:
        return self._publish(normalize_uid(uid), card=card)

    def set_present(self, uid, card: Optional[dict] = None) -> Optional[dict]:
        """Feed one mock polling observation (None means no card)."""
        if uid is None:
            with self._lock:
                self._debouncer.update([])
            return None
        return self._publish(normalize_uid(uid), debounce=True, card=card)

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass


class PN532Reader(NFCReaderMock):
    """Reconnectable I2C poller. Only firmware, SAM and passive UID commands."""

    mode = "pn532"

    def __init__(
        self,
        absent_timeout: float = 1.0,
        retry_delay: float = 3.0,
        poll_timeout: float = 0.5,
        device_factory: Optional[Callable] = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        super().__init__(absent_timeout, clock)
        if retry_delay <= 0 or poll_timeout <= 0:
            raise ValueError("NFC polling and retry intervals must be positive")
        self.retry_delay = retry_delay
        self.poll_timeout = poll_timeout
        self._device_factory = device_factory or self._open_device
        self._connected = False
        self._errors = 0
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lifecycle_lock = threading.Lock()
        self._device_lock = DeviceLock("nfc")

    @staticmethod
    def _open_device():
        # Optional imports: mocks run without GPIO or CircuitPython libraries.
        import board
        import busio
        from adafruit_pn532.i2c import PN532_I2C

        bus = busio.I2C(board.SCL, board.SDA)
        try:
            return PN532_I2C(bus, address=0x24, debug=False), bus
        except Exception:  # resource boundary: construction may fail in driver
            bus.deinit()
            raise

    @staticmethod
    def _setup(device) -> tuple:
        firmware = tuple(device.firmware_version)
        if not firmware or firmware[0] != 0x32:
            raise RuntimeError("Reader firmware is not PN532")
        device.SAM_configuration()
        return firmware

    def start(self) -> None:
        with self._lifecycle_lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run, name=self.mode + "-reader", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        with self._lifecycle_lock:
            self._stop.set()
            if self._thread and self._thread is not threading.current_thread():
                self._thread.join(timeout=self.poll_timeout + 3)

    def poll_once(self, device) -> Optional[dict]:
        try:
            response = device.call_function(
                _CMD_IN_LIST_PASSIVE_TARGET,
                params=[0x01, 0x00],
                response_length=_TARGET_RESPONSE_LENGTH,
                timeout=self.poll_timeout,
            )
        except RuntimeError as error:  # one corrupt frame; the next poll retries
            self._errors += 1
            if self._errors >= MAX_CONSECUTIVE_ERRORS:  # hung chip: reconnect
                self._errors = 0
                raise OSError("PN532 gives only errors") from error
            return None
        self._errors = 0
        uid, card = parse_target(response)
        return self.set_present(uid, card)

    def simulate_scan(self, uid, card: Optional[dict] = None) -> dict:
        raise RuntimeError("Mock scans are disabled for the real NFC reader")

    def _run(self) -> None:
        while not self._stop.is_set():
            bus = None
            try:
                # Held while connected; busy (OSError) during a HUP overlap.
                self._device_lock.acquire()
                device, bus = self._device_factory()
                firmware = self._setup(device)
                with self._lock:
                    self._firmware = firmware
                    self._connected = True
                while not self._stop.is_set():
                    self.poll_once(device)
                    # Bound CPU use when the reader answers immediately.
                    self._stop.wait(0.02)
            except (OSError, RuntimeError, ValueError, ImportError) as error:
                logger.warning("NFC reader unavailable (%s)", type(error).__name__)
            except Exception:  # background thread boundary
                logger.error("Unexpected NFC reader failure")
            finally:
                with self._lock:
                    self._connected = False
                    self._firmware = None
                if bus is not None:
                    try:
                        bus.deinit()
                    except Exception:  # driver cleanup boundary
                        logger.error("NFC bus cleanup failed")
                self._device_lock.release()
            self._stop.wait(self.retry_delay)


# MFRC522 registers and commands (NXP MFRC522 datasheet, section 9).
_COMMAND, _COM_IRQ, _ERROR, _FIFO_DATA, _FIFO_LEVEL = 0x01, 0x04, 0x06, 0x09, 0x0A
_BIT_FRAMING, _COLL, _MODE, _TX_MODE, _RX_MODE = 0x0D, 0x0E, 0x11, 0x12, 0x13
_TX_CONTROL, _TX_ASK, _MOD_WIDTH, _VERSION = 0x14, 0x15, 0x24, 0x37
_T_MODE, _T_PRESCALER, _T_RELOAD_H, _T_RELOAD_L = 0x2A, 0x2B, 0x2C, 0x2D
_IDLE, _TRANSCEIVE, _SOFT_RESET = 0x00, 0x0C, 0x0F
RC522_RST_PIN = 22  # BOARD numbering; SPI1 CS0 (pin 24) is /dev/spidev0.0


class CardError(Exception):
    """One garbled or colliding frame; the next poll retries."""


def crc_a(data: bytes) -> bytes:
    """ISO 14443-3 CRC_A, least significant byte first."""
    crc = 0x6363
    for byte in data:
        byte ^= crc & 0xFF
        byte = (byte ^ (byte << 4)) & 0xFF
        crc = (crc >> 8) ^ (byte << 8) ^ (byte << 3) ^ (byte >> 4)
    return bytes([crc & 0xFF, crc >> 8])


def _without_crc(frame: Optional[bytes], size: Optional[int] = None) -> bytes:
    if frame is None or len(frame) < 3 or crc_a(frame[:-2]) != frame[-2:]:
        raise CardError("bad CRC")
    if size is not None and len(frame) - 2 != size:
        raise CardError("bad frame length")
    return frame[:-2]


def read_card(transceive: Callable[..., Optional[bytes]]):
    """(uid, chip data) of the card in the field, (None, None) if none.

    transceive(frame, tx_last_bits=0) returns the answer or None on timeout.
    Chip data matches what the PN532 reports (ATQA MSB first, ATS with its
    length byte), so KTM profiles and stored card profiles stay valid.
    """
    atqa = transceive(b"\x52", 7)  # WUPA also wakes a halted card
    if atqa is None:
        return None, None
    if len(atqa) != 2:
        raise CardError("bad ATQA, {} bytes".format(len(atqa)))
    uid = b""
    for select in (0x93, 0x95, 0x97):
        answer = transceive(bytes([select, 0x20]))
        if answer is None or len(answer) != 5:
            got = "no answer" if answer is None else "{} bytes".format(len(answer))
            raise CardError("anticollision failed, " + got)
        if answer[4] != answer[0] ^ answer[1] ^ answer[2] ^ answer[3]:
            raise CardError("bad BCC")
        frame = bytes([select, 0x70]) + answer
        sak = _without_crc(transceive(frame + crc_a(frame)), 1)[0]
        if not sak & 0x04:  # UID complete
            uid += answer[:4]
            break
        if answer[0] != 0x88:
            raise CardError("missing cascade tag")
        uid += answer[1:4]
    else:
        raise CardError("UID too long")
    ats = b""
    if sak & 0x20:  # ISO 14443-4: RATS, FSD 64, CID 0
        rats = b"\xe0\x50"
        ats = _without_crc(transceive(rats + crc_a(rats)))
    card = {"atqa": atqa[::-1].hex().upper(), "sak": sak, "ats": ats.hex().upper()}
    return uid, card


class RC522:
    """MFRC522 over spidev. Only REQA/WUPA, anticollision, SELECT and RATS go
    to the card: no authentication, no reads or writes of card memory."""

    # 0x91/0x92 NXP; 0x88 FM17522, 0x12/0xB2 common clones, 0x82 the station's module.
    VERSIONS = frozenset((0x12, 0x82, 0x88, 0x91, 0x92, 0xB2))

    def __init__(self, spi, release: Callable[[], None] = lambda: None):
        self.spi = spi
        self._release = release
        self._answered = False

    def _write(self, register: int, *values: int) -> None:
        # One transfer per byte: the station's 0x82 clone keeps only the first
        # byte of a burst, so 2-byte frames (anticollision) never left the FIFO.
        for value in values:
            self.spi.xfer2([(register << 1) & 0x7E, value])

    def _read(self, register: int, count: int = 1) -> list:
        address = 0x80 | (register << 1)
        return self.spi.xfer2([address] * count + [0])[1:]

    def version(self) -> int:
        return self._read(_VERSION)[0]

    def init(self) -> int:
        self._write(_COMMAND, _SOFT_RESET)
        time.sleep(0.05)
        version = self.version()
        if version not in self.VERSIONS:
            raise RuntimeError("RC522 not answering")
        for register, value in (
            (_TX_MODE, 0x00),
            (_RX_MODE, 0x00),
            (_MOD_WIDTH, 0x26),
            (_T_MODE, 0x80),  # timer auto-starts after sending
            (_T_PRESCALER, 0xA9),  # 40 kHz ticks, reload 1000: 25 ms timeout
            (_T_RELOAD_H, 0x03),
            (_T_RELOAD_L, 0xE8),
            (_TX_ASK, 0x40),  # 100 % ASK
            (_MODE, 0x3D),  # CRC preset 6363h (CRC_A)
            (_COLL, 0x00),  # keep bits after a collision readable
            (_TX_CONTROL, 0x83),  # antenna on
        ):
            self._write(register, value)
        return version

    def transceive(self, frame: bytes, tx_last_bits: int = 0) -> Optional[bytes]:
        self._write(_COMMAND, _IDLE)
        self._write(_COM_IRQ, 0x7F)
        self._write(_FIFO_LEVEL, 0x80)
        self._write(_FIFO_DATA, *frame)
        self._write(_BIT_FRAMING, tx_last_bits)
        self._write(_COMMAND, _TRANSCEIVE)
        self._write(_BIT_FRAMING, 0x80 | tx_last_bits)  # StartSend
        deadline = time.monotonic() + 0.1
        while True:
            irq = self._read(_COM_IRQ)[0]
            if irq & 0x30:  # RxIRq or IdleIRq
                break
            if irq & 0x01:  # TimerIRq: no card answered
                return None
            if time.monotonic() > deadline:
                raise RuntimeError("RC522 stopped answering")
        error = self._read(_ERROR)[0]
        if error & 0x1B:  # buffer overflow, collision, parity, protocol
            raise CardError("receive error 0x{:02X}".format(error))
        self._answered = True
        count = self._read(_FIFO_LEVEL)[0] & 0x7F
        return bytes(self._read(_FIFO_DATA, count)) if count else b""

    def read(self):
        if self._answered:
            # A card selected (or in ISO-DEP) last poll ignores WUPA until
            # its field drops; cycling the field lets a resting card be seen.
            self._answered = False
            self._write(_TX_CONTROL, 0x80)
            time.sleep(0.005)
            self._write(_TX_CONTROL, 0x83)
            time.sleep(0.005)
        return read_card(self.transceive)

    def deinit(self) -> None:
        try:
            self._write(_TX_CONTROL, 0x80)
        finally:
            self.spi.close()
            self._release()


class RC522Reader(PN532Reader):
    """Reconnectable SPI poller for an MFRC522 on SPI1 CS0 with RST on pin 22."""

    mode = "rc522"

    @staticmethod
    def _open_device():
        # Optional imports: mocks run without spidev or Jetson.GPIO.
        import Jetson.GPIO as GPIO
        import spidev

        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BOARD)
        GPIO.setup(RC522_RST_PIN, GPIO.OUT, initial=GPIO.LOW)  # hard reset
        time.sleep(0.01)
        GPIO.output(RC522_RST_PIN, GPIO.HIGH)
        time.sleep(0.05)
        spi = spidev.SpiDev()
        try:
            spi.open(0, 0)
            spi.mode = 0
            spi.max_speed_hz = 1000000  # jumper wires; the chip allows 10 MHz
        except Exception:  # resource boundary: release the pin and the bus
            spi.close()
            GPIO.cleanup(RC522_RST_PIN)
            raise
        device = RC522(spi, lambda: GPIO.cleanup(RC522_RST_PIN))
        return device, device

    @staticmethod
    def _setup(device) -> tuple:
        return (device.init(),)

    _failure_logged_at = float("-inf")

    def poll_once(self, device) -> Optional[dict]:
        try:
            if device.version() not in RC522.VERSIONS:
                raise RuntimeError("RC522 not answering")
            uid, card = device.read()
        except RuntimeError:
            # A brownout (the UHF buzzer at session start) resets the chip for
            # a moment. Re-initialise in place: reporting a disconnect showed
            # the "reader not connected" banner and, after the 3 s reconnect,
            # read the resting card as a second tap. init() raises if the chip
            # is really gone, and the thread then reconnects.
            device.init()
            return None
        except CardError as error:  # one bad frame; the next poll retries
            if self._clock() - self._failure_logged_at >= 5:
                self._failure_logged_at = self._clock()
                logger.info("NFC card seen but not read (%s)", error)
            return None
        return self.set_present(uid, card)


class PN532UARTReader(PN532Reader):
    """PN532 on a USB-serial adapter (HSU); everything else as the I2C reader."""

    mode = "pn532_uart"

    def __init__(self, port: str = "/dev/ttyUSB0", **kwargs):
        super().__init__(**kwargs)
        self.port = port

    def _open_device(self):
        import serial
        from adafruit_pn532.uart import PN532_UART

        uart = serial.Serial(self.port, 115200, timeout=0.1)
        try:
            return PN532_UART(uart, debug=False), _Closer(uart)
        except Exception:  # resource boundary: construction may fail in driver
            uart.close()
            raise


class _Closer:
    """Gives a serial port the deinit() that _run calls on an I2C bus."""

    def __init__(self, port):
        self.deinit = port.close


NFC_READERS = {
    "rc522": RC522Reader,
    "pn532": PN532Reader,
    "pn532_uart": PN532UARTReader,
}


def create_nfc_reader(enabled: bool = False, model: str = "pn532", **kwargs):
    """Construct a reader without starting any hardware access."""
    port = kwargs.pop("port", None)
    if enabled:
        if model not in NFC_READERS:
            raise ValueError("NFC_READER_MODEL must be rc522, pn532 or pn532_uart")
        if model == "pn532_uart" and port:
            kwargs["port"] = port
        return NFC_READERS[model](**kwargs)
    return NFCReaderMock(
        absent_timeout=kwargs.get("absent_timeout", 1.0),
        clock=kwargs.get("clock", time.monotonic),
    )
