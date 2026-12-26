"""Run a tools/*.py script as a subprocess."""

import socket
import subprocess
import sys


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Daemon:
    """Subprocess with its log file; context manager (terminate, wait 5 s, kill)."""

    def __init__(self, proc, log):
        self.proc = proc
        self.log = log

    def terminate(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.log.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.terminate()


def start(script, args, log_path, append=False) -> Daemon:
    """Start ``python script *args``; stdout/stderr go to ``log_path``."""
    log = open(log_path, "a" if append else "w")
    proc = subprocess.Popen([sys.executable, script, *map(str, args)],
                            stdout=log, stderr=subprocess.STDOUT)
    return Daemon(proc, log)
