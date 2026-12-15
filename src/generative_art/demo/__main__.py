"""Command line: build the demo page from a configuration; capture screenshots of a built page."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from generative_art.demo.config import ConfigError


def _default_root() -> Path:
    env = os.environ.get("GENART_ROOT")
    return Path(env) if env else Path.cwd()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m generative_art.demo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="validate the configuration, copy the pieces, write index.html and README.txt")
    b.add_argument("--config", required=True, type=Path)
    b.add_argument("--out", required=True, type=Path, help="relative paths are taken under --root")
    b.add_argument("--root", type=Path, default=None,
                   help="the checkout whose outputs/ and cache/ hold the pieces (default: GENART_ROOT, else cwd)")
    study = sub.add_parser("copies", help="build What the Model Forgets from the three recorded 30-pass runs")
    study.add_argument("--runs", required=True, type=Path, help="directory of VAE run folders")
    study.add_argument("--out", required=True, type=Path, help="new site directory")
    study.add_argument("--root", type=Path, default=None, help="checkout with the manifest and source images")
    c = sub.add_parser("capture", help="full-page and per-section screenshots of a built page")
    c.add_argument("--dir", type=Path, default=None, help="the built demo (default: ROOT/outputs/demo)")
    c.add_argument("--out", required=True, type=Path)
    c.add_argument("--width", type=int, default=1440)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        from generative_art.demo.build import build

        root = args.root or _default_root()
        out = args.out if args.out.is_absolute() else root / args.out
        try:
            info = build(args.config, out, root)
        except ConfigError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"built {info['out']}/index.html: {info['ideas']} ideas, {info['pieces']} pieces, commit {info['commit']}")
        for note in info["notes"]:
            print(f"note: {note}", file=sys.stderr)
    elif args.cmd == "copies":
        from generative_art.demo.copies import build_copies

        try:
            build_copies(args.root or _default_root(), args.runs, args.out)
        except (ValueError, OSError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"built {args.out}/index.html")
    elif args.cmd == "capture":
        from generative_art.demo.capture import capture

        demo = args.dir or (_default_root() / "outputs" / "demo")
        try:
            shots = capture(demo, args.out, args.width)
        except FileNotFoundError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        for p in shots:
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
