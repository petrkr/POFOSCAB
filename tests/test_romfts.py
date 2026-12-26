"""ROM File Transfer Server through the bridge (small files only).

The bridge exposes ok/fail and HTTP status only, not ROM status codes."""

import pytest

import pftdclient as pc

pytestmark = pytest.mark.pofo_exp("smartcable")

DATA = b"POFOTEST ROM file transfer, 50 bytes of plain text.\r\n"


def test_upload_download(fts, artifacts):
    assert pc.upload_file(fts, "A:\\T.TXT", DATA)
    assert pc.download_file(fts, "A:\\T.TXT") == DATA
    artifacts.screenshot()


def test_overwrite(fts):
    assert pc.upload_file(fts, "A:\\OVR.TXT", b"first version\r\n")
    assert pc.upload_file(fts, "A:\\OVR.TXT", DATA)
    assert pc.download_file(fts, "A:\\OVR.TXT") == DATA


def test_larger_file(fts):
    data = (bytes(range(0x20, 0x7F)) * 11)[:1000]
    assert pc.upload_file(fts, "A:\\BIG.TXT", data)
    assert pc.download_file(fts, "A:\\BIG.TXT") == data


def test_download_missing(fts):
    assert pc.download_file_status(fts, "A:\\NOFILE.TXT") == 404


def test_upload_invalid_path(fts):
    assert not pc.upload_file(fts, "A:\\NODIR\\X.TXT", DATA)


def test_type_uploaded_file(fts, fileserver, artifacts):
    """The ROM's own TYPE shows the uploaded content on the LCD."""
    assert pc.upload_file(fts, "A:\\SHOW.TXT", b"HELLO FROM CABLE\r\n")
    m = fileserver
    m.rom.fileserver_exit()
    try:
        m.keys.type_line("type a:\\show.txt")
        rows = m.screen.wait("HELLO FROM CABLE")
        artifacts.save_text(rows)
    finally:
        m.screen.wait_prompt()
        m.rom.fileserver_start()
