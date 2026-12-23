"""Public CLI for validation, review and opt-in execution.

`refracto validate <scenario.yaml>` loads a declaration through the same loader
used by the runtime so contract validation has one executable answer.

Only run and run-flow dispatch to a runner-selected integration. Validation
and review never load a host or select a projection.
"""
import argparse
import json
import sys

from refracto.declaration.loader import DeclarationError, load_flow, load_scenario


def _validate_flow(path: str, *, expand=False) -> int:
    try:
        flow = load_flow(path)
        if expand:
            from refracto.declaration.expansion import flow_expansion_view
            rendered = json.dumps(flow_expansion_view(flow), ensure_ascii=False, indent=2, allow_nan=False)
        else:
            rendered = (f"OK Flow {flow.id}  scenarios={len(flow.nodes)} "
                        f"steps={len(flow.scenario.steps)} on_failure={flow.on_failure}")
    except FileNotFoundError:
        print(f"INVALID {path}: file not found", file=sys.stderr)
        return 2
    except DeclarationError as error:
        print(f"INVALID {path}: {error}", file=sys.stderr)
        return 2
    except Exception:
        # Parsing errors must not expose source excerpts or initial data.
        print(f"INVALID {path}: invalid or inaccessible Flow declaration", file=sys.stderr)
        return 2
    print(rendered)
    return 0


def _validate(path: str, *, expand=False) -> int:
    try:
        s = load_scenario(path)
    except FileNotFoundError:
        print(f"INVALID {path}: file not found", file=sys.stderr)
        return 2
    except DeclarationError as e:
        print(f"INVALID {path}: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"INVALID {path}: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if expand:
        from refracto.declaration.expansion import expansion_view
        print(json.dumps(expansion_view(s), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    steps = s.steps
    fe = sum(len(st.expect.frontend) for st in steps)
    resp = sum(len(st.expect.response) for st in steps)
    bs = sum(len(st.expect.backend_state) for st in steps)
    reqs = sum(1 for st in steps if st.request is not None)
    label = f"{s.grid.level}/{s.grid.module}" if s.grid is not None else "<none>"
    print(f"OK {s.id}  grid={label}  steps={len(steps)} requests={reqs}  "
          f"asserts: frontend={fe} response={resp} backend_state={bs}")
    return 0


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        # argparse normally echoes rejected values, which may contain secrets.
        super().error("invalid command or arguments, see --help")


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error("duplicate option")
        setattr(namespace, self.dest, values)


def main(argv=None) -> int:
    parser = _Parser(prog="refracto")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="validate a scenario YAML against the contract")
    v.add_argument("path", help="path to a scenario YAML file")
    options = v.add_mutually_exclusive_group()
    options.add_argument("--export", metavar="FILE", action=_Once, help="write a declaration-only JSON file")
    options.add_argument("--expand", action="store_true", help=(
        "print the complete symbolic review plan; reveals declaration literals/defaults "
        "at source confidentiality level, never actual runtime bindings; do not publish by default"))
    flow = sub.add_parser("validate-flow", help="validate a pinned Flow YAML and its complete Scenario plan")
    flow.add_argument("path", help="path to a Flow YAML file")
    options = flow.add_mutually_exclusive_group()
    options.add_argument("--export", metavar="FILE", action=_Once, help="write a declaration-only JSON file")
    options.add_argument("--expand", action="store_true", help=(
        "print symbolic Flow boundaries and values at source confidentiality level, "
        "never actual runtime bindings; do not publish by default"))
    impact = sub.add_parser("impact", help="inspect shared Scenario changes and current callers, without execution or approval")
    impact.add_argument("--before", required=True, help="explicit old leaf Scenario snapshot")
    impact.add_argument("--after", required=True, help="current child file within --parents")
    impact.add_argument("--parents", required=True, help="bounded Scenario directory to inspect recursively")
    impact.add_argument("--json", action="store_true", help="emit the deterministic versioned review report")
    impact.add_argument("--show-values", action="store_true", help=(
        "reveal authored literals/defaults at source confidentiality level, never runtime bindings; "
        "identifiers and paths remain visible without this option; do not publish by default"))
    for command, kind in (("run", "Scenario"), ("run-flow", "Flow")):
        run = sub.add_parser(command, help=f"execute a {kind} with an explicit trusted local host")
        run.add_argument("path")
        run.add_argument("--adapter", metavar="MODULE:FACTORY", required=True, action=_Once,
                         help="import and call a trusted zero-argument factory")
        run.add_argument("--projection", choices=("backend", "frontend", "e2e", "contract"),
                         required=True, action="append", help="repeat for each intended projection")
        run.add_argument("--run-time", action=_Once, help="fixed UTC timestamp with milliseconds")
        run.add_argument("--output", metavar="FILE", action=_Once, help="new JSON file in an existing directory")
        run.add_argument("--full-local", action="store_true", help="include approved real data, do not share")
    args = parser.parse_args(argv)
    if args.cmd in ("run", "run-flow") or getattr(args, "export", None) is not None:
        from refracto.cli_execution import publish
        return publish(args)
    if args.cmd == "validate":
        return _validate(args.path, expand=args.expand)
    if args.cmd == "validate-flow":
        return _validate_flow(args.path, expand=args.expand)
    if args.cmd == "impact":
        from refracto.declaration.impact import exit_code, inspect_impact, render_text
        report = inspect_impact(args.before, args.after, args.parents, show_values=args.show_values)
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
              if args.json else render_text(report, show_values=args.show_values))
        return exit_code(report)
    return 1
