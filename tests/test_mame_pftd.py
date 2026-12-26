"""PFTD tests that look at the emulated LCD (MAME only)."""

import pytest

from pftdclient import (
    draw_ascii, expected_build_id, get_status, wait_for_status,
)

pytestmark = pytest.mark.pofo_exp("smartcable")


def test_upload_pftd(pftd, pftd_state):
    """PFTD.COM went through the bridge into the ROM server (``pftd``
    asserts the upload) and the resident copy answers HELLO."""
    assert pftd_state["uploaded"] and pftd_state["running"]


def test_hello_matches_vram_and_source(pftd, base_url, mame, artifacts):
    """HELLO's buildId must match both the banner PFTD printed to the LCD
    and src/pftd/build_id.inc (catches a stale resident build)."""
    wait_for_status(base_url, connected=True, pftd=True)
    artifacts.screenshot()
    vram = mame.memory.vram()
    artifacts.save_vram(vram)
    text = vram.decode("ascii", errors="replace")

    pftd_info = get_status(base_url).get("pftd")
    assert pftd_info, "PFTD not detected by /status"
    build_id, version = pftd_info["buildId"], pftd_info["version"]

    expected = expected_build_id()
    assert build_id == expected, (
        f"HELLO reports buildId {build_id:08x}, build_id.inc says {expected:08x} "
        f"- resident PFTD is not this checkout's build")

    banner = f"PFTD v{version} ({build_id:08x}"
    assert banner in text, f"Expected {banner!r} in VRAM, got: {text!r}"


def test_draw_ascii_renders_to_vram(pftd, base_url, mame, artifacts):
    """DRAW_ASCII (0x8F) lands at the requested row/col (rows 0,1,5,6,7,
    cols 1-38 are safe; col + len(text) <= 38)."""
    markers = {
        (0, 1): "R0C1",
        (1, 1): "R1C1",
        (5, 20): "R5C20",
        (6, 20): "R6C20",
        (7, 34): "R7C34",
    }
    screen = ""
    for (row, col), text in markers.items():
        r = draw_ascii(base_url, row, col, text)
        assert r[:2].lower() == "20", f"DRAW_ASCII({row},{col}) failed: {r}"
        mame.settle(0.05)           # LCD rendering can lag the VRAM write
        artifacts.screenshot()
        vram = mame.memory.vram()
        artifacts.save_vram(vram)
        screen = vram.decode("ascii", errors="replace")

    for (row, col), text in markers.items():
        assert text in screen, (
            f"Expected {text!r} (row={row}, col={col}) in VRAM, got: {screen!r}")
