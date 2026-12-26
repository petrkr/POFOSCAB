"""HTTP client helpers for tools/mame_bridge.py (the bridge in front of the
smart cable) and PFTD wire-protocol request builders."""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_status(base_url: str, timeout=10) -> dict | None:
    """``/status`` as a dict, None if the bridge does not answer."""
    try:
        with urllib.request.urlopen(f"{base_url}/status", timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except (OSError, ValueError):
        return None


def wait_for_status(base_url: str, *, connected=None, pftd=None, timeout=30.0) -> dict:
    """Poll ``/status`` until it reports the given ``connected`` / ``pftd``
    truthiness; AssertionError on timeout."""
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = get_status(base_url, timeout=2)
        if last is not None \
                and (connected is None or bool(last.get("connected")) == connected) \
                and (pftd is None or bool(last.get("pftd")) == pftd):
            return last
        time.sleep(0.2)
    raise AssertionError(f"/status did not reach connected={connected} pftd={pftd} "
                         f"within {timeout}s (last: {last})")


def send_raw(base_url: str, hexdata: str) -> str:
    """POST ``/sendRaw``; returns the response as hex."""
    data = urllib.parse.urlencode({"data": hexdata}).encode()
    req = urllib.request.Request(f"{base_url}/sendRaw", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read().decode().strip()
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return body
    if isinstance(parsed, dict) and "response" in parsed:
        return parsed["response"]
    return body


def draw_ascii(base_url: str, row: int, col: int, text: str) -> str:
    """DRAW_ASCII (0x8F): ``text`` at (row, col) on the LCD."""
    payload = bytes([row, col]) + text.encode("ascii") + b"\x00"
    return send_raw(base_url, (bytes([0x8F, 0x00, 0x70]) + payload).hex())


def upload_file(base_url: str, path: str, data: bytes, timeout=120) -> bool:
    """POST ``/uploadFile``; ``path`` is the full target (``C:\\T1.TXT``)."""
    dest_dir, _, filename = path.rpartition("\\")
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n").encode() \
        + data + f"\r\n--{boundary}--\r\n".encode()
    url = f"{base_url}/uploadFile?{urllib.parse.urlencode({'destDir': dest_dir + chr(92)})}"
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return bool(json.loads(resp.read().decode()).get("ok"))
    except urllib.error.HTTPError:
        return False


def _download(base_url: str, path: str):
    body = urllib.parse.urlencode({"path": path}).encode()
    req = urllib.request.Request(f"{base_url}/downloadFile", data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, None


def download_file(base_url: str, path: str) -> bytes | None:
    """File content, None on any error status."""
    return _download(base_url, path)[1]


def download_file_status(base_url: str, path: str) -> int:
    """HTTP status of ``/downloadFile`` (200 ok, 404 path not found)."""
    return _download(base_url, path)[0]


# -- wire protocol -----------------------------------------------------------

def req(cmd: int, *paths: str) -> str:
    """Request hex: cmd, 00, 70, ASCIIZ paths."""
    payload = bytes([cmd, 0x00, 0x70])
    for p in paths:
        payload += p.encode("ascii") + b"\x00"
    return payload.hex()


def req_bin(cmd: int, payload: bytes) -> str:
    return (bytes([cmd, 0x00, 0x70]) + payload).hex()


def unique_path(drive: str, suffix: str = "") -> str:
    """Unique FAT 8.3 test path."""
    return f"{drive}:\\T{uuid.uuid4().hex[:7]}{suffix}"


def pack_date(year: int, month: int, day: int) -> int:
    return ((year - 1980) << 9) | (month << 5) | day


def pack_time(hour: int, minute: int, second: int) -> int:
    return (hour << 11) | (minute << 5) | (second // 2)


# -- expected values from the checkout's PFTD source --------------------------

def _inc(name: str, pattern: str, base=10) -> int:
    path = f"{ROOT}/src/pftd/{name}"
    with open(path) as f:
        m = re.search(pattern, f.read(), re.MULTILINE)
    assert m, f"{pattern} not found in {path}"
    return int(m.group(1), base)


def expected_build_id() -> int:
    return _inc("build_id.inc", r"^BUILD_ID\s+equ\s+0x([0-9A-Fa-f]+)\s*$", 16)


def expected_version() -> tuple[int, int, int]:
    return tuple(_inc("version.inc", rf"^{n}\s+equ\s+(\d+)\s*$")
                 for n in ("VERSION_MAJOR", "VERSION_MINOR", "VERSION_PATCH"))
