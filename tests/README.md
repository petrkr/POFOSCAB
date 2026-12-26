# tests

Two independent pytest runs (own `pytest.ini`, MAME session, A: card); `common/` holds shared helpers.

| Dir | Scope | Prerequisite |
|---|---|---|
| `pftd/` | ROM File Transfer Server + PFTD | `make pftd` |
| `pftc/` | PFTC | `make pftc pftc-card` |
| `common/` | `daemon.py`: run a script as a subprocess | - |

- `MAME=/home/petrkr/git/mame/pofo`
- run (repo root venv): `cd tests/pftd && ../../.venv/bin/python -m pytest`; same in `tests/pftc`
- window: `POFOTEST_MODE=window ../../.venv/bin/python -m pytest`
- pytest never builds
- details: `pftd/README.md`

## pftc

- black box: LCD text/VRAM glyphs via `m.screen`, requests via the mock log
- `mock_pftc.py`: mock PFTC server on the smart cable (TCP 9997); started by the `pftc_mock` fixture after MAME boots, log `<run_dir>/pftc_mock.log`
- manual run (MAME with `-exp smartcable` running): `.venv/bin/python tests/pftc/mock_pftc.py [--trace]`
- fixtures: `pftc` (`a:pftc` started, connected, dashboard drawn; Ctrl+Q to the prompt afterwards), `pftc_app` (not started, for the offline test), `pftc_mock` (`start()`/`stop()`, `mark()`, `since()`, `wait_line()`)
- MAME smart cable takes one client: only the mock connects
- tests: `test_pftc.py`; title/version expected from `src/pftc/version.h`, `build_id.h`
