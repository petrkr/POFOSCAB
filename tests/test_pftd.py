"""PFTD protocol tests through the bridge's /sendRaw, /uploadFile and
/downloadFile (the ``pftd`` fixture uploads and starts PFTD first)."""

import os
import warnings

import pytest

from pftdclient import (
    download_file, download_file_status, expected_build_id, expected_version,
    get_status, pack_date, pack_time, req, req_bin, send_raw, unique_path,
    upload_file,
)

pytestmark = [pytest.mark.pofo_exp("smartcable"), pytest.mark.usefixtures("pftd")]


def remove_path(base_url: str, path: str, command: int) -> None:
    """Best-effort cleanup of an artifact created by the current test."""
    if os.getenv("SKIP_CLEANUP") == "1":
        return
    try:
        send_raw(base_url, req(command, path))
    except Exception:
        pass


class TestBasic:
    """Basic command tests."""

    def test_status(self, base_url):
        """Check /status endpoint."""
        st = get_status(base_url)
        assert st.get("connected"), "Portfolio not connected"

    def test_hello(self, base_url):
        """HELLO (0x80) - response framing and deployed version check."""
        r = send_raw(base_url, "80")
        assert r[:8].lower() == "50464431", f"Expected 'PFD1', got {r}"
        response = bytes.fromhex(r)
        assert len(response) == 12, f"Expected 12-byte HELLO response, got {len(response)}"
        deployed_build_id = int.from_bytes(response[4:8], "little")
        expected_id = expected_build_id()
        if deployed_build_id != expected_id:
            warnings.warn(
                f"PFTD HELLO reports buildId {deployed_build_id:08x}, "
                f"but this checkout expects {expected_id:08x}; "
                f"the resident PFTD may be stale",
                pytest.PytestWarning,
                stacklevel=2,
            )
        deployed = tuple(response[8:11])
        expected = expected_version()
        if deployed != expected:
            warnings.warn(
                f"PFTD HELLO reports v{deployed[0]}.{deployed[1]}.{deployed[2]}, "
                f"but this checkout expects v{expected[0]}.{expected[1]}.{expected[2]}; "
                f"the resident PFTD may be stale",
                pytest.PytestWarning,
                stacklevel=2,
            )

    def test_drives(self, base_url):
        """DRIVES (0x87) - single byte response."""
        r = send_raw(base_url, "87")
        assert len(r) == 2, f"Expected 2 hex chars (1 byte), got {len(r)}"


class TestFileOperations:
    """File system operations."""

    def test_mkdir_new(self, base_url):
        """MKDIR (0x88) - create new directory."""
        path = unique_path("C")
        try:
            r = send_raw(base_url, req(0x88, path))
            assert r[:2].lower() == "20", f"MKDIR failed: {r}"
        finally:
            remove_path(base_url, path, 0x8A)

    def test_mkdir_existing(self, base_url):
        """MKDIR (0x88) - existing directory returns access denied."""
        path = unique_path("C")
        try:
            send_raw(base_url, req(0x88, path))
            r = send_raw(base_url, req(0x88, path))
            assert r[:2].lower() == "10", f"Expected error status, got {r}"
            assert r[2:4].lower() == "04", f"Expected errcode 4, got {r[2:4]}"
        finally:
            remove_path(base_url, path, 0x8A)

    def test_rmdir(self, base_url):
        """RMDIR (0x8A) - remove directory."""
        path = unique_path("C")
        try:
            send_raw(base_url, req(0x88, path))
            r = send_raw(base_url, req(0x8A, path))
            assert r[:2].lower() == "20", f"RMDIR failed: {r}"
        finally:
            remove_path(base_url, path, 0x8A)

    def test_list(self, base_url):
        """LIST extended (0x86) - directory listing."""
        r = send_raw(base_url, req(0x86, "C:\\*.*"))
        assert len(r) >= 4, f"LIST response too short: {r}"

    def test_rename(self, base_url):
        """RENAME (0x8B) - rename file/dir."""
        source = unique_path("C")
        destination = unique_path("C")
        try:
            send_raw(base_url, req(0x88, source))
            r = send_raw(base_url, req(0x8B, source, destination))
            assert r[:2].lower() == "20", f"RENAME failed: {r}"
        finally:
            remove_path(base_url, source, 0x8A)
            remove_path(base_url, destination, 0x8A)

    def test_delete_nonexistent(self, base_url):
        """DELETE (0x89) - nonexistent file returns not found."""
        r = send_raw(base_url, req(0x89, "C:\\NOFILE.TXT"))
        assert r[:2].lower() == "10", f"Expected error status, got {r}"
        assert r[2:4].lower() == "01", f"Expected errcode 1, got {r[2:4]}"


class TestFileTransfer:
    """Upload/download (ROM-native 0x03/0x02)."""

    def test_upload_download_roundtrip(self, base_url):
        """Upload file and download to verify round-trip."""
        test_content = b"PYTEST ROUNDTRIP TEST\r\n"
        path = unique_path("C", ".TXT")

        try:
            ok = upload_file(base_url, path, test_content)
            assert ok, "Upload failed"

            downloaded = download_file(base_url, path)
            assert downloaded == test_content, f"Download mismatch: {downloaded!r}"

            missing = unique_path("C", ".TXT")
            assert download_file(base_url, missing) is None, "Expected error downloading nonexistent file"
            status = download_file_status(base_url, missing)
            assert status == 404, f"Expected 404 for nonexistent file, got {status}"
        finally:
            remove_path(base_url, path, 0x89)

    def test_copy_same_drive(self, base_url):
        """COPY (0x8C) - same-drive copy."""
        # Upload source
        test_content = b"PYTEST COPY SOURCE\r\n"
        src = unique_path("C", ".TXT")
        dst = unique_path("C", ".TXT")
        try:
            ok = upload_file(base_url, src, test_content)
            assert ok, "Upload source failed"

            r = send_raw(base_url, req(0x8C, src, dst))
            assert r[:2].lower() == "20", f"COPY failed: {r}"

            downloaded = download_file(base_url, dst)
            assert downloaded == test_content, "Copy destination mismatch"
        finally:
            remove_path(base_url, src, 0x89)
            remove_path(base_url, dst, 0x89)

    def test_copy_cross_drive(self, base_url):
        """COPY (0x8C) - C: to the (formatted) A: card."""
        test_content = b"PYTEST CROSS-DRIVE\r\n"
        src = unique_path("C", ".TXT")
        dst = unique_path("A", ".TXT")
        try:
            assert upload_file(base_url, src, test_content), "Upload source failed"
            r = send_raw(base_url, req(0x8C, src, dst))
            assert r[:2].lower() == "20", f"COPY cross-drive failed: {r}"
            assert download_file(base_url, dst) == test_content
        finally:
            remove_path(base_url, src, 0x89)
            remove_path(base_url, dst, 0x89)

    def test_copy_nonexistent_source(self, base_url):
        """COPY (0x8C) - nonexistent source returns not found."""
        r = send_raw(base_url, req(0x8C, "C:\\NOFILE.TXT", "C:\\DSTFILE.TXT"))
        assert r[:2].lower() == "10", f"Expected error status, got {r}"
        assert r[2:4].lower() == "01", f"Expected errcode 1, got {r[2:4]}"


class TestDateTime:
    """Date/time operations."""

    def test_getdatetime(self, base_url):
        """GETDATETIME (0x8D) - read current date/time."""
        r = send_raw(base_url, "8d")
        assert len(r) == 8, f"Expected 4 bytes (8 hex chars), got {len(r)}"

        # Parse and validate
        raw = bytes.fromhex(r)
        packed_date = raw[0] | (raw[1] << 8)
        packed_time = raw[2] | (raw[3] << 8)

        year = 1980 + (packed_date >> 9)
        month = (packed_date >> 5) & 0x0F
        day = packed_date & 0x1F
        hour = packed_time >> 11
        minute = (packed_time >> 5) & 0x3F
        second = (packed_time & 0x1F) * 2

        assert 1980 <= year <= 2107, f"Invalid year: {year}"
        assert 1 <= month <= 12, f"Invalid month: {month}"
        assert 1 <= day <= 31, f"Invalid day: {day}"
        assert hour <= 23, f"Invalid hour: {hour}"
        assert minute <= 59, f"Invalid minute: {minute}"

    def test_setdatetime_valid(self, base_url):
        """SETDATETIME (0x8E) - set valid date/time."""
        set_date = pack_date(2026, 9, 21)
        set_time = pack_time(14, 30, 0)
        payload = bytes([set_date & 0xFF, set_date >> 8, set_time & 0xFF, set_time >> 8])

        r = send_raw(base_url, req_bin(0x8E, payload))
        assert r[:2].lower() == "20", f"SETDATETIME failed: {r}"

        r = send_raw(base_url, "8d")
        assert len(r) == 8, f"Expected 4 bytes (8 hex chars), got {len(r)}"
        raw = bytes.fromhex(r)
        assert raw[:2] == payload[:2], f"Date did not persist: {r}"
        assert raw[2:] == payload[2:], f"Time did not persist: {r}"

    def test_setdatetime_invalid_month(self, base_url):
        """SETDATETIME (0x8E) - invalid month returns error."""
        bad_date = pack_date(2026, 13, 1)
        payload = bytes([bad_date & 0xFF, bad_date >> 8, 0x00, 0x00])

        r = send_raw(base_url, req_bin(0x8E, payload))
        assert r[:2].lower() == "10", f"Expected error status, got {r}"
        assert r[2:4].lower() == "04", f"Expected errcode 4, got {r[2:4]}"
