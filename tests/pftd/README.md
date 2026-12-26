# tests

pytest + POFOTEST. Scope: ROM File Transfer Server and PFTD, both through `tools/mame_bridge.py` only (pytest never opens the cable).

- `MAME=/home/petrkr/git/mame/pofo` (patched, has `-exp smartcable`), ROMs in `~/.mame/roms`
- venv: `make -f ../POFOTEST/pofotest.mk pofotest-venv` (in the repo root)
- headless: `cd tests/pftd && ../../.venv/bin/python -m pytest`
- window: `POFOTEST_MODE=window ../../.venv/bin/python -m pytest` (`POFOTEST_HOLD=1` keeps MAME open)
- A: card: clean FAT12 without files (`pofotest_card = empty`)
- `build/PFTD.COM` must exist (`make pftd`); pytest never builds
- files: `pftdclient.py` bridge HTTP client + PFTD request builders, `conftest.py` fixtures
- tests: `test_romfts.py` (HTTP-visible ok/fail only; no ROM status codes), `test_mame_pftd.py` (LCD/VRAM), `test_pftd.py` (protocol), `test_bridge_link.py` (no MAME)
- `bridge`: one session-wide subprocess (single cable client); the `smartcable` fixture is never used
- order (forced in `conftest.py`): bridge_link, romfts, mame_pftd, pftd; ROM tests need no resident PFTD
- `pftd` fixture: upload `PFTD.COM` to `C:\` via bridge `/uploadFile` (ROM server), exit server, run `c:\pftd`, re-enter server; done once per session
- bridge log: `<run_dir>/bridge.log`; `SKIP_CLEANUP=1` keeps test files on the target
- `pofotest_timeout = 900` (PFTD.COM upload over the emulated cable is slow)
