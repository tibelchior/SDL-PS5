# For AI agents porting SDL games to the PS5

Read [docs/pitfalls.md](docs/pitfalls.md) first. Everything there was paid for in console runs, each of which needs a
person to copy files over, play, and send back a log.

- `patches/sdl3.py`, `patches/sdl2.py` take `--prefix`; anchors are exact text of SDL's dummy drivers. If one is
  not found the script exits without writing: update the anchor, do not loosen the check.
- `test/run-host-tests.sh` proves the hooks are called on a desktop. Run it before every console run.
- The glue is not compiled by this repo. When it changes, build it into a title and say in the notes whether the
  console ran it.
- Do not claim a console result you have not seen. The README's status section says what was and was not run.
