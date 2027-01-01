"""PFTC.COM against the mock server, black box: LCD text and VRAM glyphs
plus the mock's request log. Menu keys: Atari opens the root menu, Enter
selects, Esc backs out; menus and dialogs are drawn progressively, so the
tests use ``pftc.wait`` (needle, then a stable screen)."""

import os
import re

import pytest

import mock_pftc

pytestmark = pytest.mark.pofo_exp("smartcable")

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "pftc")

FULL, EMPTY = 0xDB, 0xB0


def _define(name):
    with open(os.path.join(SRC, name)) as f:
        return f.read()


def expected_title():
    ver = _define("version.h")
    v = [re.search(rf"PFTC_VERSION_{k} (\d+)", ver).group(1) for k in ("MAJOR", "MINOR", "PATCH")]
    bid = int(re.search(r"PFTC_BUILD_ID (0x[0-9A-Fa-f]+)", _define("build_id.h")).group(1), 16)
    return "PFTC v{}.{}.{} ({:08X})".format(*v, bid)


def line(rows, r, c, n):
    return rows[r][c:c + n]


def item(label, value):
    """Needle: a settings menu row with ``label`` and its ``value`` (the
    ROM draws values right-aligned, right of the item)."""
    pat = re.compile(r"(^|\s){}\s+{}(\s|$)".format(re.escape(label), re.escape(value)))
    return lambda rows: any(pat.search(r) for r in rows)


# -- start / dashboard --------------------------------------------------------

def test_start(pftc, artifacts):
    rows = pftc.screen.read()
    artifacts.screenshot()
    assert rows[0].strip() == expected_title()
    assert rows[7].strip() == "Connected v0.0.0 (FFFF0000)"
    hello = pftc.wait_log(r"PFTC HELLO")
    assert hello


def test_dashboard(pftc, artifacts):
    pftc.wait_log(r"PFTC GET_DASHBOARD mode=0")
    rows = pftc.stable()
    artifacts.screenshot()
    assert line(rows, 1, 2, 14) == "SSID: MockSSID"
    assert line(rows, 2, 2, 19) == "IP: 192.168.1.42/24"
    assert line(rows, 3, 2, 15) == "GW: 192.168.1.1"
    assert line(rows, 4, 2, 16) == "DNS: 192.168.1.1"
    assert line(rows, 5, 2, 3) == "CH6"
    # separator and signal bar for rssi -45: 9 of 10 blocks filled
    raw = rows.raw_row(1)
    bar = bytes([FULL] * 9 + [EMPTY])
    assert raw[26:28] == b"\xb3 "
    assert raw[28:38] == bar


# -- root menu ----------------------------------------------------------------

def test_root_menu(pftc, artifacts):
    rows = pftc.open_root_menu()
    artifacts.screenshot()
    assert rows[1].strip() == "PFTC"
    # dashboard text may show to the right of the menu box
    assert [rows[r][4:14].strip() for r in range(2, 6)] == [
        "Interfaces", "Reconnect", "Info", "Exit"]
    pftc.keys.press("esc")
    pftc.screen.wait_gone("Interfaces")
    rows = pftc.stable()
    artifacts.screenshot()
    assert rows[1].strip().startswith("SSID: MockSSID")   # dashboard restored


def test_info(pftc, artifacts):
    pftc.open_root_menu()
    pftc.keys.press("down", "down", "enter")
    rows = pftc.wait("Not supported yet.")
    artifacts.screenshot()
    assert rows.has("Not supported yet.")
    pftc.keys.press("enter")
    pftc.wait("Interfaces")


# -- interfaces ---------------------------------------------------------------

def test_interfaces_list(pftc, artifacts):
    pftc.open_root_menu()
    pftc.keys.press("enter")
    rows = pftc.wait("WiFi client")
    artifacts.screenshot()
    assert rows[2].strip().startswith("WiFi client")
    assert pftc.wait_log(r"PFTC GET_NETIFS$")


def test_interface_menu(pftc, artifacts):
    rows = pftc.open_interface_menu()
    artifacts.screenshot()
    assert rows[1].strip() == "WiFi client"
    assert [rows[r].strip() for r in range(2, 6)] == [
        "Status", "Network settings", "IP settings", "Apply"]
    assert pftc.wait_log(r"PFTC GET_NETIF interface=0$")


def test_interface_detail(pftc, artifacts):
    pftc.open_interface_menu()
    pftc.keys.press("enter")
    rows = pftc.wait("Interface Detail")
    artifacts.screenshot()
    assert [rows[r].strip() for r in range(2, 6)] == [
        "SSID: MockSSID", "RSSI: -45 dBm", "Channel: 6", "IP: 192.168.1.42/24"]
    # menu shows five lines; the rest scrolls into view
    pftc.keys.press("down", "down", "down", "down", "down", "down")
    rows = pftc.wait("DNS: 192.168.1.1")
    artifacts.screenshot()
    assert rows.has("GW: 192.168.1.1")
    pftc.keys.press("esc")
    pftc.wait("Network settings")


# -- Wi-Fi scan -----------------------------------------------------------------

SECURITY = ["    open", "    WPA2", "    WPA3", "     WEP", "WPA/WPA2",
            "     WPA", "  WPA2/3", "     OWE", "     EAP"]


def scan_entry(ssid, rssi, security):
    """Expected 33-byte menu text: SSID(18) sp security(8) sp bar(5)."""
    name = ssid if ssid else b"<hidden>"
    level = sum(1 for t in (-80, -70, -60, -50, -40) if rssi >= t)
    sec = SECURITY[security].encode() if security < len(SECURITY) else b"     UNK"
    return (name[:18].ljust(18) + b" " + sec + b" "
            + bytes([FULL] * level + [EMPTY] * (5 - level)))


def open_scan(pftc):
    pftc.open_interface_menu()
    pftc.keys.press("down", "enter")        # Network settings
    pftc.wait(item("Enabled", "Yes"))
    pftc.keys.press("down", "enter")        # Scan
    return pftc.wait("Scan results", timeout=60)


def test_wifi_scan(pftc, artifacts):
    open_scan(pftc)
    pftc.wait_log(r"PFTC GET_WIFISCAN interface=0$")
    seen = set()
    for _ in range(len(mock_pftc.mock_wifiscan_results)):
        rows = pftc.stable()
        artifacts.screenshot()
        assert rows[1].strip() == "Scan results"
        seen.update(rows.raw_row(r) for r in range(2, 7))
        pftc.keys.press("down")
    expected = [scan_entry(e.ssid, e.rssi, e.security) for e in mock_pftc.mock_wifiscan_results]
    for e in expected:
        assert any(e in raw for raw in seen), f"missing {e!r}"


def test_wifi_scan_edge_cases(pftc, artifacts):
    """Empty SSID -> <hidden>, EAP label, unknown security -> UNK, UTF-8
    SSID bytes passed through, long SSID cut to 18."""
    open_scan(pftc)
    seen = []
    for _ in range(10):
        rows = pftc.stable()
        artifacts.screenshot()
        seen += [rows.raw_row(r) for r in range(2, 7)]
        pftc.keys.press("down")
    blob = b"\n".join(seen)
    assert blob.count(b"<hidden>") >= 2
    assert b"     EAP" in blob and b"     UNK" in blob
    assert "Rebels🍻".encode() in blob
    assert b"O2-Internet-661  " in blob       # 15 chars padded to 18


def test_wifi_scan_select_sets_ssid_psk(pftc, artifacts):
    """Picking a secured network fills SSID and opens the PSK editor; the
    values reach SET_NETIF on Apply."""
    open_scan(pftc)
    pftc.keys.press("down", "down", "enter")   # PastaLove
    pftc.wait("PSK")
    pftc.keys.type_text("secret123")
    pftc.keys.press("enter")
    rows = pftc.wait(item("SSID", "PastaLove"))
    artifacts.screenshot()
    assert item("PSK", "secret123")(rows)
    pftc.keys.press("down", "enter")           # Done
    pftc.wait("Apply")
    with pftc.screen.expect("Applied.", timeout=5.0):
        pftc.keys.press("down", "down", "down", "enter")
    line = pftc.wait_log(r"PFTC SET_NETIF")
    assert "ssid='PastaLove'" in line and "psk=*********" in line
    assert "ip_mode=0" in line and "ip=(0, 0, 0, 0)" in line


def test_long_ssid_fits_screen(pftc, artifacts):
    """A 32-char SSID does not fit the 40x8 menu box: the shown value is
    cut with '~' (the ROM does not clip; an over-wide box would wrap and
    garble the screen), while SET_NETIF still gets the full SSID."""
    ssid = "abcdefghijklmnopqrstuvwxyz012345"
    pftc.open_interface_menu()
    pftc.keys.press("down", "enter")           # Network settings
    pftc.wait(item("Enabled", "Yes"))
    pftc.keys.press("down", "down", "enter")   # SSID editor
    pftc.wait("SSID", 10)
    pftc.keys.type_text(ssid)
    pftc.keys.press("enter")
    rows = pftc.wait("~")
    artifacts.screenshot()
    m = re.search(r"SSID\s+([a-z0-9]+)~", "\n".join(rows))
    assert m and ssid.startswith(m.group(1)), rows
    assert rows[0].strip() == expected_title()   # nothing wrapped onto row 0
    assert rows.has("Done")
    pftc.keys.press("down", "down", "enter")   # Done
    pftc.wait("Apply")
    with pftc.screen.expect("Applied.", timeout=5.0):
        pftc.keys.press("down", "down", "down", "enter")
    assert f"ssid='{ssid}'" in pftc.wait_log(r"PFTC SET_NETIF")


# -- SET_NETIF --------------------------------------------------------------

def open_ip_settings(pftc):
    pftc.open_interface_menu()
    pftc.keys.press("down", "down", "enter")
    return pftc.wait(item("Mode", "DHCP"))


def test_set_netif_static_ip(pftc, artifacts):
    open_ip_settings(pftc)
    pftc.keys.press("enter")                   # Mode -> Static
    rows = pftc.wait(item("Mode", "Static"))
    artifacts.screenshot()
    assert item("IP", "192.168.1.42")(rows) and item("Prefix", "24")(rows)
    pftc.keys.press("down", "enter")           # edit IP
    pftc.wait("IP", 10)
    pftc.keys.type_text("10.0.0.5")
    pftc.keys.press("enter")
    pftc.wait(item("IP", "10.0.0.5"))
    pftc.keys.press("down", "enter")           # edit Prefix
    pftc.wait("Prefix")
    pftc.keys.type_text("16")
    pftc.keys.press("enter")
    pftc.wait(item("Prefix", "16"))
    artifacts.screenshot()
    pftc.keys.press("down", "down", "down", "enter")   # Done
    pftc.wait("Apply")
    with pftc.screen.expect("Applied.", timeout=5.0):
        pftc.keys.press("down", "down", "down", "enter")   # Apply
    line = pftc.wait_log(r"PFTC SET_NETIF")
    assert line == ("PFTC SET_NETIF interface=0 type=1 enabled=1 ip_mode=1 "
                    "ip=(10, 0, 0, 5) netmask_prefix=16 gateway=(192, 168, 1, 1) "
                    "ipv6=0 ssid='MockSSID' psk=")


def test_set_netif_dhcp_defaults(pftc, artifacts):
    pftc.open_interface_menu()
    with pftc.screen.expect("Applied.", timeout=5.0):
        pftc.keys.press("down", "down", "down", "enter")   # Apply, nothing edited
    artifacts.screenshot()
    line = pftc.wait_log(r"PFTC SET_NETIF")
    assert ("ip_mode=0 ip=(0, 0, 0, 0) netmask_prefix=0 gateway=(0, 0, 0, 0) "
            "ipv6=0 ssid='MockSSID'") in line


def test_invalid_ip_rejected(pftc, artifacts):
    open_ip_settings(pftc)
    pftc.keys.press("enter")
    pftc.wait(item("Mode", "Static"))
    pftc.keys.press("down", "enter")
    pftc.wait("IP", 10)
    pftc.keys.type_text("999.1.1.1")
    pftc.keys.press("enter")
    pftc.wait("Invalid IPv4 address.")
    artifacts.screenshot()
    pftc.keys.press("enter")                   # dismiss, editor reopens
    pftc.wait("IP")
    pftc.keys.press("esc")                     # keeps the old value
    rows = pftc.wait(item("IP", "192.168.1.42"))
    artifacts.screenshot()
    assert not rows.has("999")


# -- offline / reconnect ------------------------------------------------------

def test_offline_and_reconnect(pftc_app, pftc_mock, artifacts):
    p = pftc_app
    pftc_mock.stop()
    p.start()
    p.wait("SmartCable error", timeout=60)
    artifacts.screenshot()
    assert p.screen.read().has("Transport failed.")
    p.keys.press("enter")
    rows = p.wait("Offline")
    artifacts.screenshot()
    assert rows[7].strip() == "Offline"
    assert not rows.has("SSID:")

    p.open_root_menu()
    p.keys.press("enter")                      # Interfaces
    p.wait("Offline - try Reconnect.")
    artifacts.screenshot()
    p.keys.press("enter")
    p.wait("Interfaces")

    pftc_mock.start()
    p.keys.press("down", "enter")              # Reconnect
    p.wait("Connected v0.0.0 (FFFF0000)", timeout=60)
    rows = p.wait("CH6")
    artifacts.screenshot()
    assert rows.has("SSID: MockSSID")
    assert pftc_mock.count(r"PFTC HELLO", p.mark) == 1   # only the new mock session


def test_reconnect_online(pftc, artifacts):
    pftc.open_root_menu()
    pftc.keys.press("down", "enter")
    pftc.wait_log_count(r"PFTC HELLO", 2)
    pftc.wait_log_count(r"PFTC GET_DASHBOARD mode=0", 2)
    rows = pftc.wait("Connected v0.0.0 (FFFF0000)")
    artifacts.screenshot()
    assert rows.has("SSID: MockSSID")


# -- exit -------------------------------------------------------------------

def test_exit(pftc, artifacts):
    pftc.open_root_menu()
    pftc.keys.press("down", "down", "down", "enter")
    drive = pftc.screen.wait_prompt()
    assert drive == "A"
    rows = pftc.screen.read()
    artifacts.screenshot()
    text = "\n".join(rows)
    assert "PFTC" not in text and "SSID" not in text and "Connected" not in text
    assert sum(1 for r in rows if r.strip()) == 1
