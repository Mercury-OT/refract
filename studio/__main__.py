"""Launch from a trusted checkout with python -m studio."""
import argparse
import keyword
from pathlib import Path

from studio.server import CHECKOUT, create_server


def _adapter(value):
    module, _, factory = value.partition(":")
    if any(not name.isidentifier() or keyword.iskeyword(name)
           for name in (*module.split("."), factory)):
        raise argparse.ArgumentTypeError("expected module:factory")
    return value


def main():
    parser = argparse.ArgumentParser(prog="python -m studio", description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--examples", action="store_true", help="enable bundled example targets")
    mode.add_argument("--project", type=Path, help="directory of trusted declarations")
    parser.add_argument("--adapter", type=_adapter, help="trusted module:factory for this project")
    parser.add_argument("--projection", action="append", default=[],
                        choices=("e2e", "frontend", "backend", "contract"))
    parser.add_argument("--store", type=Path, help="private run directory, mode 0700")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--timeout", type=int, default=120, help="maximum seconds per run")
    args = parser.parse_args()
    if args.examples and (args.projection or args.adapter):
        parser.error("examples use only the registered sample adapters")
    if bool(args.projection) != bool(args.adapter):
        parser.error("select a trusted adapter and explicit projections together")
    if "contract" in args.projection and "backend" not in args.projection:
        parser.error("contract also requires --projection backend")
    if len(args.projection) != len(set(args.projection)):
        parser.error("duplicate projection")
    if not 0 <= args.port <= 65535 or args.timeout <= 0:
        parser.error("invalid port or timeout")
    try:
        app = create_server(args.project or CHECKOUT, examples=args.examples, adapter=args.adapter,
                            projections=tuple(args.projection), store=args.store,
                            port=args.port, timeout=args.timeout)
    except (OSError, ValueError):
        parser.error("check the project, private store and loopback port")
    with app:
        print(app.origin + "/", flush=True)
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
