"""Fixtures: all Portfolio access goes through tools/mame_bridge.py (one
session-wide subprocess; pytest never opens the smart cable itself).
``pytest_collection_modifyitems`` runs the ROM server tests before PFTD is
started."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import daemon  # noqa: E402

import pftdclient as pc

pytest_plugins = ["pofotest.pytest_plugin"]

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRIDGE = os.path.join(ROOT, "tools", "mame_bridge.py")
PFTD_COM = os.path.join(ROOT, "build", "PFTD.COM")

#: module run order (unlisted modules keep their place after these)
ORDER = ["test_bridge_link", "test_romfts", "test_mame_pftd", "test_pftd"]


def pytest_collection_modifyitems(items):
    def key(item):
        mod = item.module.__name__
        return ORDER.index(mod) if mod in ORDER else len(ORDER)
    items.sort(key=key)      # stable


# -- ROM File Transfer Server ------------------------------------------------

@pytest.fixture(scope="session")
def fileserver(mame):
    """ROM file server running (Setup -> File transfer -> Server)."""
    mame.rom.fileserver_start()
    yield mame
    mame.rom.fileserver_exit()


@pytest.fixture
def fts(bridge):
    """Bridge URL with the ROM server linked (no PFTD resident)."""
    pc.wait_for_status(bridge.url, connected=True, timeout=30)
    return bridge.url


# -- bridge and PFTD -------------------------------------------------

class Bridge:
    def __init__(self, port, daemon):
        self.port = port
        self.daemon = daemon
        self.url = f"http://127.0.0.1:{port}"


@pytest.fixture(scope="session")
def bridge(fileserver, run_dir, pofo_cfg):
    """tools/mame_bridge.py as a subprocess, connected to MAME's smart cable
    (session scope; it holds the cable's only client slot). Log:
    ``<run_dir>/bridge.log``."""
    if pofo_cfg.exp != "smartcable":
        pytest.skip(pofo_cfg.exp_skip or "session runs without -exp smartcable")
    port = daemon.free_port()
    d = daemon.start(BRIDGE, ["--http-port", port, "-v"],
                     os.path.join(run_dir, "bridge.log"))
    b = Bridge(port, d)
    try:
        pc.wait_for_status(b.url, timeout=30)   # raises if it never answers
        yield b
    finally:
        d.terminate()


@pytest.fixture(scope="session")
def base_url(bridge):
    return bridge.url


@pytest.fixture(scope="session")
def pftd_state():
    """What was done to the machine so far: ``uploaded``, ``running``."""
    return {"uploaded": False, "running": False}


@pytest.fixture(scope="module")
def pftd(mame, bridge, pftd_state):
    """PFTD.COM uploaded to C:\\ through the bridge (ROM server), started as
    a TSR from the DOS prompt, ROM server re-entered with PFTD answering.
    Idempotent across modules (``pftd_state``)."""
    url = bridge.url
    if not os.path.isfile(PFTD_COM):
        pytest.exit(f"{PFTD_COM} missing - build it first (pytest never builds)", returncode=4)
    if not pftd_state["uploaded"]:
        pc.wait_for_status(url, connected=True, timeout=30)
        with open(PFTD_COM, "rb") as f:
            ok = pc.upload_file(url, "C:\\PFTD.COM", f.read(), timeout=300)
        assert ok, "PFTD.COM upload through the bridge failed"
        pftd_state["uploaded"] = True
    if not pftd_state["running"]:
        mame.rom.fileserver_exit()
        mame.keys.type_line("c:\\pftd")
        mame.screen.wait("PFTD v")
        mame.screen.wait_prompt()
        mame.rom.fileserver_start()
        pftd_state["running"] = True
    pc.wait_for_status(url, connected=True, pftd=True, timeout=30)
    return pftd_state
