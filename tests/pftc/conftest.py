"""PFTC session: POFOTEST plugin (MAME + A: card built by ``make pftc-card``).

``pftc_mock`` runs ``mock_pftc.py`` against MAME's smart cable (log in
``<run_dir>/pftc_mock.log``), ``pftc`` starts PFTC.COM from the DOS prompt.
"""

import os
import re
import sys
import time

import pytest
from pofotest.mame.screen import prompt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
import daemon  # noqa: E402

pytest_plugins = ["pofotest.pytest_plugin"]

MOCK = os.path.join(HERE, "mock_pftc.py")
CABLE_PORT = 9997


class Mock:
    """The mock server subprocess and its log (one line per request)."""

    def __init__(self, log_path):
        self.log_path = log_path
        self.daemon = None
        self.starts = 0

    def start(self, timeout=15.0):
        """Start the mock and wait until it is connected to the cable."""
        assert self.daemon is None, "mock already running"
        self.starts += 1
        mark = self.mark()
        # append: restarts keep the earlier history
        self.daemon = daemon.start(MOCK, ["--port", CABLE_PORT], self.log_path,
                                   append=self.starts > 1)
        self.wait_line(r"waiting for PFTC packets", timeout=timeout,
                       since=mark)

    def stop(self):
        if self.daemon is not None:
            self.daemon.terminate()
            self.daemon = None

    # -- log -----------------------------------------------------------------

    def lines(self):
        try:
            with open(self.log_path) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def mark(self):
        """Position for ``since=``: only lines logged after it are seen."""
        return len(self.lines())

    def since(self, mark=0):
        return self.lines()[mark:]

    def wait_line(self, pattern, since=0, timeout=15.0):
        """First log line (after ``since``) matching regex ``pattern``."""
        rx = re.compile(pattern)
        end = time.monotonic() + timeout
        while True:
            for line in self.since(since):
                if rx.search(line):
                    return line
            if time.monotonic() >= end:
                raise TimeoutError(f"no mock log line {pattern!r}; log:\n"
                                   + "\n".join(self.since(since)))
            time.sleep(0.1)

    def wait_count(self, pattern, n, since=0, timeout=15.0):
        """Wait until at least ``n`` lines after ``since`` match ``pattern``."""
        end = time.monotonic() + timeout
        while self.count(pattern, since) < n:
            if time.monotonic() >= end:
                raise TimeoutError(f"fewer than {n} log lines {pattern!r}; log:\n"
                                   + "\n".join(self.since(since)))
            time.sleep(0.1)

    def count(self, pattern, since=0):
        rx = re.compile(pattern)
        return sum(1 for line in self.since(since) if rx.search(line))


@pytest.fixture(scope="session")
def pftc_mock(mame, run_dir, pofo_cfg):
    """Mock PFTC server connected to the smart cable (after ``mame`` booted)."""
    if pofo_cfg.exp != "smartcable":
        pytest.skip(pofo_cfg.exp_skip or "session runs without -exp smartcable")
    m = Mock(os.path.join(run_dir, "pftc_mock.log"))
    m.start()
    try:
        yield m
    finally:
        m.stop()


class Pftc:
    """A running PFTC.COM: ``mame``, ``mock`` and a log ``mark`` taken before start."""

    def __init__(self, mame, mock, mark):
        self.mame = mame
        self.mock = mock
        self.mark = mark

    @property
    def screen(self):
        return self.mame.screen

    @property
    def keys(self):
        return self.mame.keys

    def start(self):
        """Run PFTC from the DOS prompt (title drawn on return)."""
        self.mark = self.mock.mark()
        self.keys.type_line("a:pftc")
        self.screen.wait("PFTC v")

    def wait(self, needle, timeout=10.0):
        """Wait for ``needle``, then until the screen stopped changing
        (menus and dialogs are drawn progressively); returns the rows."""
        self.screen.wait(needle, timeout)
        return self.stable()

    def stable(self):
        """Rows once two reads 0.2 s apart are identical."""
        rows = self.screen.read()
        while True:
            self.mame.settle(0.2)
            now = self.screen.read()
            if now.raw == rows.raw:
                return now
            rows = now

    def log(self):
        """Mock log lines since this PFTC started."""
        return self.mock.since(self.mark)

    def wait_log(self, pattern, timeout=15.0):
        return self.mock.wait_line(pattern, self.mark, timeout)

    def wait_log_count(self, pattern, n, timeout=30.0):
        self.mock.wait_count(pattern, n, self.mark, timeout)

    def open_root_menu(self):
        self.keys.press("atari")
        return self.wait("Interfaces")

    def open_interface_menu(self):
        """Root menu -> Interfaces -> WiFi client (interface menu shown)."""
        self.open_root_menu()
        self.keys.press("enter")
        self.wait("WiFi client")
        self.keys.press("enter")
        return self.wait("Network settings")

    def exit_to_prompt(self):
        """Back to the DOS prompt: close menus/dialogs, then Ctrl+Q
        (nothing is sent if the prompt is already there)."""
        if prompt(self.screen.read()):
            return
        self.keys.press("esc", "esc", "esc")
        self.keys.combo("ctrl", "q")
        try:
            self.screen.wait_prompt(5.0)
        except TimeoutError:
            # something still open (nested edit/dialog): unwind harder
            self.keys.press("esc", "esc", "esc", "esc", "enter")
            self.keys.combo("ctrl", "q")
            self.screen.wait_prompt(5.0)


@pytest.fixture
def pftc_app(mame, pftc_mock, artifacts):
    """Not yet started :class:`Pftc`; DOS prompt is restored afterwards."""
    mame.screen.wait_prompt()
    p = Pftc(mame, pftc_mock, pftc_mock.mark())
    yield p
    artifacts.screenshot()
    p.exit_to_prompt()


@pytest.fixture
def pftc(pftc_app):
    """PFTC.COM started and connected, dashboard drawn."""
    pftc_app.start()
    pftc_app.screen.wait("CH6", timeout=30)
    return pftc_app
