from utils import vx6336
from utils.rfid_frequency import capabilities, decode_frequency, rf_fingerprint


def info(max_freq=0x13, min_freq=0x40, power=13):
    # Probe of 2026-10-16: firmware 2.32, type 0xD1, DMaxFre 0x13, DMinFre 0x40.
    return vx6336.ReaderInfo((2, 32), 0xD1, 0x03, max_freq, min_freq, power, 0xFF)


def test_historical_bytes_decode_to_chinese_band2_hopping_range():
    freq = decode_frequency(0x13, 0x40)
    assert freq["band"] == "chinese_band2" and freq["decode_status"] == "documented"
    assert (freq["min_mhz"], freq["max_mhz"], freq["channels"]) == (
        920.125,
        924.875,
        20,
    )
    assert freq["hopping"]
    # 920.125..922.875 inside 920-923 MHz; 923.125..924.875 (8 centres) outside
    assert freq["channels_outside_reference_band"] == 8


def test_fixed_channel_reserved_band_and_bad_index():
    fixed = decode_frequency(0x05, 0x45)
    assert fixed["channels"] == 1 and not fixed["hopping"]
    assert decode_frequency(0x40, 0x40)["decode_status"] == "reserved_band"
    assert decode_frequency(0x14, 0x40)["decode_status"] == "index_out_of_range"
    assert decode_frequency(0x02, 0x43)["decode_status"] == "index_out_of_range"


def test_capabilities_are_firmware_managed_with_no_allowed_actions():
    caps = capabilities(info())
    assert caps["capability_level"] == "F2"
    assert caps["effective_mode"] == "firmware_managed"
    assert caps["verified_allowed_actions"] == []
    assert not caps["volatile_selection_supported"]
    assert not caps["channel_observation_supported"]
    assert "config_outside_reference_band" in caps["reason_codes"]
    assert capabilities(None)["reason_codes"] == ["no_reader_info"]


def test_fingerprint_tracks_rf_config_not_scan_time():
    assert rf_fingerprint(info()) == rf_fingerprint(info()._replace(scan_time=10))
    assert rf_fingerprint(info()) != rf_fingerprint(info(power=10))
    assert rf_fingerprint(info()) != rf_fingerprint(info(max_freq=0x0B))
    assert rf_fingerprint(None) is None


def test_no_frequency_or_region_command_can_be_built():
    assert 0x22 not in vx6336.SAFE_COMMANDS  # Set Region writes EEPROM
