"""Frames copied from the vendor docs (docs.electron.id/el-uhf-rmt01), not captures."""

from __future__ import annotations

import pytest

from utils import rmt01

EPC = "E28068940000401A2C141084"


def h(s):
    return bytes.fromhex(s)


@pytest.mark.parametrize(
    "built, documented",
    [
        (rmt01.read_command(rmt01.CMD_INVENTORY), "BB00220000227E"),
        (rmt01.read_command(rmt01.CMD_STOP_MULTI), "BB00280000287E"),
        (rmt01.read_command(rmt01.CMD_POWER_GET), "BB00B70000B77E"),
        (rmt01.module_info_command(0), "BB0003000100047E"),
        (rmt01.multi_inventory_command(10000), "BB00270003222710837E"),
        (rmt01.set_power_command(2000), "BB00B6000207D08F7E"),
        (rmt01.hop_list_command([1, 2, 3, 4, 5]), "BB00A90006050102030405C37E"),
        (rmt01.auto_hop_command(True), "BB00AD0001FFAD7E"),
        (rmt01.set_demod_command(3, 6, 0x01B0), "BB00F000040306 01B0AE7E"),
        (rmt01.set_channel_command(1), "BB00AB000101AD7E"),
        (rmt01.select_mode_command(1), "BB0012000101147E"),
        (rmt01.select_all_command(), "BB000C0007 01 00000020 00 00 34 7E"),
    ],
)
def test_builders_match_vendor_examples(built, documented):
    assert built == h(documented.replace(" ", ""))


def test_query_encoding_matches_vendor_example():
    # Vendor: 10 20 = DR8, M1, TRext, S0, Target A, Q4.
    assert rmt01.set_query_command(4, 0, 0)[5:7] == h("1020")
    frame = rmt01.Frame(rmt01.TYPE_RESPONSE, rmt01.CMD_QUERY_GET, h("1320"))
    assert rmt01.parse_query(frame) == {
        "q": 4,
        "session": 3,
        "target": 0,
        "sel": 0,
        "raw": 0x1320,
    }


@pytest.mark.parametrize(
    "cmd", [0x09, 0x11, 0x39, 0x49, 0x65, 0x82, 0xD3, 0xE1, 0x07, 0xB6]
)
def test_writes_and_settings_are_not_read_commands(cmd):
    with pytest.raises(ValueError):
        rmt01.read_command(cmd)


@pytest.mark.parametrize(
    "call",
    [
        lambda: rmt01.set_power_command(2601),
        lambda: rmt01.set_power_command(1499),
        lambda: rmt01.set_channel_command(12),  # 923.125 MHz, outside 920-923
        lambda: rmt01.hop_list_command([8, 12]),
        lambda: rmt01.hop_list_command([8, 8]),
        lambda: rmt01.set_demod_command(3, 6, 0x00AF),
        lambda: rmt01.set_query_command(16),
        lambda: rmt01.select_mode_command(3),
    ],
)
def test_out_of_range_settings_are_refused(call):
    with pytest.raises(ValueError):
        call()


def test_volatile_mode_only():
    assert rmt01.volatile_settings_command() == h("BB0009000100 0A7E".replace(" ", ""))


def notice(rssi=0xC9, epc=EPC):
    params = bytes((rssi,)) + h("3000") + h(epc) + h("ABCD")
    body = bytes((2, 0x22, 0, len(params))) + params
    return b"\xbb" + body + bytes((rmt01.checksum(body), 0x7E))


def test_tag_notice_and_power_reply():
    frame = rmt01.parse_frame(notice())
    assert rmt01.parse_tag(frame) == rmt01.Tag(EPC, -55, 0x3000)
    assert rmt01.parse_power(rmt01.parse_frame(h("BB01B7000207D0917E"))) == 2000


def test_splitter_resyncs_and_joins_chunks():
    stream = b"\x00\x7e" + notice()[:-1] + notice() + h("BB01280001002A7E")
    stream = b"\xbb\x02\x22\x00\x11" + stream  # truncated garbage frame start
    splitter = rmt01.FrameSplitter()
    frames = splitter.feed(stream[:9]) + splitter.feed(stream[9:])
    tags = [f for f in frames if f.type == rmt01.TYPE_NOTICE]
    assert len(tags) == 1 and rmt01.parse_tag(tags[0]).epc == EPC
    assert frames[-1] == rmt01.Frame(1, rmt01.CMD_STOP_MULTI, b"\x00")
    assert splitter.dropped > 0


def test_error_reply():
    frame = rmt01.parse_frame(h("BB01FF000115167E"))
    assert rmt01.error_code(frame) == rmt01.ERROR_NO_TAG
    assert rmt01.channel_mhz(11) == 922.875


def test_select_epc_matches_the_vendor_example():
    assert rmt01.select_epc_command("30751FEB705C5904E3D50D70") == h(
        "BB000C0013 01 00000020 60 00 30751FEB705C5904E3D50D70 AD7E".replace(" ", "")
    )


@pytest.mark.parametrize("bad", ["", "XYZ", "ABC", "00" * 32, None])
def test_select_epc_refuses_bad_masks(bad):
    with pytest.raises(ValueError):
        rmt01.select_epc_command(bad)


def test_splitter_skips_stray_header_with_huge_length():
    good = notice()
    splitter = rmt01.FrameSplitter()
    frames = splitter.feed(b"\xbb\x02\x22\xff\xff" + good)
    assert [rmt01.parse_tag(f).epc for f in frames] == [EPC]
