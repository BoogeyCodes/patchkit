"""Command-line entry point: summarise a diff file."""

from __future__ import annotations

import argparse
import sys

from patchkit import __version__
from patchkit.parser import PatchError, parse_patch


def _serve(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="patchkit serve", description="Run the web patch review console.")
    parser.add_argument("--host", default="127.0.0.1", help="interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="port to listen on (default: 8000)")
    parser.add_argument("--db", default="patchkit.db", help="SQLite database file (default: patchkit.db)")
    parser.add_argument("--no-seed", action="store_true", help="do not add example patches to an empty library")
    args = parser.parse_args(argv)
    try:
        import uvicorn
    except ModuleNotFoundError:
        print("the web console needs the extra: pip install 'patchkit[web]'", file=sys.stderr)
        return 1
    from patchkit.web import create_app_from_path

    app = create_app_from_path(args.db, seed=not args.no_seed)
    print(f"patchkit console on http://{args.host}:{args.port} (db: {args.db})", file=sys.stderr)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "serve":
        return _serve(argv[1:])

    parser = argparse.ArgumentParser(prog="patchkit", description="Summarise a unified diff.")
    parser.add_argument("file", nargs="?", help="a diff file; reads stdin when omitted")
    parser.add_argument("--stat", action="store_true", help="show a per-file add/remove breakdown")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    text = sys.stdin.read() if args.file is None else _read(args.file)
    if text is None:
        return 2

    try:
        patch = parse_patch(text)
    except PatchError as exc:
        print(f"patchkit: {exc}", file=sys.stderr)
        return 2

    if args.stat:
        width = max((len(p) for p, _, _ in patch.stat()), default=0)
        for path, added, removed in patch.stat():
            print(f"  {path:<{width}}  +{added} -{removed}")
    print(patch.summary())
    return 0


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError as exc:
        print(f"patchkit: {exc}", file=sys.stderr)
        return None


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
