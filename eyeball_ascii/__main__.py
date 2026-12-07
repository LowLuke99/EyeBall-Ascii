"""Command-line entry point: python3 -m eyeball_ascii [options]."""
from __future__ import annotations

import argparse
import sys

from . import __version__
from . import settings as settings_mod
from .scenes import SCENES
from .settings import OPTIONS


def parse_args(argv):
    p = argparse.ArgumentParser(prog="eyeball", description="An ASCII eyeball that follows your cursor.")
    p.add_argument("--scene", choices=sorted(SCENES), help="skip the menu and open a scene")
    p.add_argument("--style", choices=OPTIONS["style"], help="render style")
    p.add_argument("--iris", choices=OPTIONS["iris"], help="iris colour")
    p.add_argument("--pupil", choices=OPTIONS["pupil"], help="pupil shape")
    p.add_argument("--no-save", action="store_true", help="do not read or write the settings file")
    p.add_argument("--snapshot", metavar="FILE", help="render one frame to FILE (.svg or ANSI text) and exit")
    p.add_argument("--size", default="120x40", help="snapshot size COLSxROWS (default 120x40)")
    p.add_argument("--version", action="version", version="%(prog)s " + __version__)
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    s = settings_mod.Settings() if args.no_save else settings_mod.load()
    for key in ("style", "iris", "pupil"):
        if getattr(args, key):
            s = s.with_value(key, getattr(args, key))

    if args.snapshot:
        from .snapshot import write_snapshot
        try:
            cols, rows = (int(v) for v in args.size.lower().split("x"))
        except ValueError:
            print("--size must look like 120x40", file=sys.stderr)
            return 2
        write_snapshot(args.snapshot, s, args.scene or "eye", cols, rows)
        return 0

    from .app import App
    try:
        App(s, start=args.scene, persist=not args.no_save).run()
    except RuntimeError as exc:
        print("eyeball: %s" % exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    print("The eye closes. Goodbye! 👁")
    return 0


if __name__ == "__main__":
    sys.exit(main())
