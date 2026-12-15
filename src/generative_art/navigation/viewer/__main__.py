"""Command line: build, serve, capture the static viewer; write the synthetic development fixture."""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
from pathlib import Path

from generative_art.navigation.viewer.build import GraphError, build_site


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m generative_art.navigation.viewer")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write a self-contained static site from a graph file")
    b.add_argument("--graph", required=True, type=Path)
    b.add_argument("--out", required=True, type=Path)
    b.add_argument("--outputs-root", type=Path, default=None, help="extra root for generated frames or clips")
    b.add_argument("--mode", choices=("study", "exhibition"), default="study",
                   help="the screen the site opens on; ?mode= in the URL overrides it")
    s = sub.add_parser("serve", help="serve a built site on 127.0.0.1")
    s.add_argument("--dir", required=True, type=Path)
    s.add_argument("--port", type=int, default=8765)
    c = sub.add_parser("capture", help="screenshots (map, selected, player at 0/0.5/1) and a scrub as numbered frames")
    c.add_argument("--dir", required=True, type=Path)
    c.add_argument("--out", required=True, type=Path)
    c.add_argument("--label", required=True, help="filename prefix, e.g. fixture or real")
    c.add_argument("--width", type=int, default=1440)
    c.add_argument("--height", type=int, default=900)
    c.add_argument("--mp4", action="store_true", help="also assemble the scrub frames into an MP4")
    f = sub.add_parser("fixture", help="write the SYNTHETIC development fixture (images and graph.json)")
    f.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        try:
            info = build_site(args.graph, args.out, args.outputs_root, mode=args.mode)
        except (GraphError, FileNotFoundError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"built {info['out']}: {info['nodes']} nodes, {info['edges']} edges, opens in {info['mode']} mode")
    elif args.cmd == "serve":
        if not (args.dir / "index.html").exists():
            print(f"refused: {args.dir}/index.html does not exist; run build first", file=sys.stderr)
            return 2
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(args.dir))
        with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as srv:
            print(f"serving {args.dir} at http://127.0.0.1:{args.port}/")
            srv.serve_forever()
    elif args.cmd == "capture":
        from generative_art.navigation.viewer.capture import assemble_mp4, capture

        shots = capture(args.dir, args.out, args.label, args.width, args.height)
        for p in shots:
            print(p)
        if args.mp4:
            print(assemble_mp4(args.out / f"{args.label}-scrub", args.out / f"{args.label}-scrub.mp4"))
    elif args.cmd == "fixture":
        from generative_art.navigation.viewer.fixture import make_fixture

        print(make_fixture(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
