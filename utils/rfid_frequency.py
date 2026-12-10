"""
Read-only frequency awareness for the HW-VX6336 (optimization spec v2, §13).

What this reader offers, from its own manual (docs/hardware/vx6336/
communication-protocol-v1.2.pdf §8.4.1, §8.4.2; demo guide v1.5 step 4):
- Get Reader Info 0x21 returns DMaxFre/DMinFre. Bits 7-6 of the two bytes
  give the band, bits 5-0 the highest/lowest channel index the firmware uses.
  Equal indices = one fixed channel; different = hopping inside that range.
- Set Region 0x22 is the only frequency control. It writes EEPROM
  (nonvolatile) and is gated (GATES.md); nothing here builds or sends it.
- Inventory 0x01 replies carry no channel, RSSI or phase.

So the capability is F2 (persistent config only), the running mode is
firmware-managed, channels are unobservable and there is no safe volatile
control: no per-channel learning or online channel choice is possible. Learning
stays per EPC and reader, keyed by the RF config fingerprint below. The decode
is the manual's; it is not a measured carrier frequency.
"""

from __future__ import annotations

import hashlib
from typing import Optional

from .vx6336 import ReaderInfo

DECODER = "vx6336-manual-v1.2"
# band bits (MaxFre b7 b6, MinFre b7 b6) -> (name, base MHz, step MHz, top index)
BANDS = {
    0b0000: ("user", 902.6, 0.4, 62),
    0b0001: ("chinese_band2", 920.125, 0.25, 19),
    0b0010: ("us", 902.75, 0.5, 49),
    0b0011: ("korean", 917.1, 0.2, 31),
}
# Reference for the band check: KM Kominfo 260/2024 Lampiran Tabel 3, RFID
# 920-923 MHz (as cited in spec v2 §13.2). Channel centres only: bandwidth,
# EIRP and hopping/dwell rules are not checked, so "inside" is not a legal
# clearance, and "outside" is a warning for the developer, never auto-fixed.
REFERENCE_BAND_MHZ = (920.0, 923.0)


def decode_frequency(max_raw: int, min_raw: int) -> dict:
    band_bits = ((max_raw & 0xC0) >> 4) | ((min_raw & 0xC0) >> 6)
    top, bottom = max_raw & 0x3F, min_raw & 0x3F
    result = {
        "raw_max": "0x{:02X}".format(max_raw),
        "raw_min": "0x{:02X}".format(min_raw),
        "decoder": DECODER,
        "band": None,
        "min_index": bottom,
        "max_index": top,
    }
    band = BANDS.get(band_bits)
    if band is None:
        return {**result, "decode_status": "reserved_band"}
    name, base, step, last = band
    if bottom > top or top > last:
        return {**result, "band": name, "decode_status": "index_out_of_range"}
    centres = [base + n * step for n in range(bottom, top + 1)]
    low, high = REFERENCE_BAND_MHZ
    outside = sum(not low <= f <= high for f in centres)
    return {
        **result,
        "band": name,
        "decode_status": "documented",
        "min_mhz": round(centres[0], 3),
        "max_mhz": round(centres[-1], 3),
        "channels": len(centres),
        "hopping": len(centres) > 1,
        "reference_band_mhz": list(REFERENCE_BAND_MHZ),
        "channels_outside_reference_band": outside,
    }


def rf_fingerprint(info: Optional[ReaderInfo]) -> Optional[str]:
    """Short id of what shapes the RF link: firmware, type, band/range, power.
    ScanTime is left out: it bounds a round, it does not change the field."""
    if info is None:
        return None
    key = "{}.{}|{}|{}|{}|{}".format(
        info.version[0],
        info.version[1],
        info.reader_type,
        info.max_freq,
        info.min_freq,
        info.power,
    )
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def capabilities(info: Optional[ReaderInfo]) -> dict:
    """Capability record for one VX6336 from its last reader-info handshake."""
    base = {
        "model": "vx6336",
        "capability_level": "F2",
        "effective_mode": "firmware_managed",
        "channel_observation_supported": False,
        "volatile_selection_supported": False,
        "persistent_config_supported": True,  # 0x22, EEPROM: gated, never sent
        "verified_allowed_actions": [],
    }
    if info is None:
        return {
            **base,
            "rf_config_fingerprint": None,
            "reason_codes": ["no_reader_info"],
        }
    frequency = decode_frequency(info.max_freq, info.min_freq)
    reasons = ["channel_unobservable", "no_safe_volatile_control"]
    if frequency["decode_status"] != "documented":
        reasons.append("frequency_decode_failed")
    elif frequency["channels_outside_reference_band"]:
        reasons.append("config_outside_reference_band")
    return {
        **base,
        "firmware": "{}.{}".format(*info.version),
        "reader_type": "0x{:02X}".format(info.reader_type),
        "power_raw": info.power,
        "frequency": frequency,
        "rf_config_fingerprint": rf_fingerprint(info),
        "reason_codes": reasons,
    }
