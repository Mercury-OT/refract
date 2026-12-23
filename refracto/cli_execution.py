"""Explicit host dispatch and exclusive publication of one execution or declaration."""
from contextlib import contextmanager
from importlib import import_module
import json
import keyword
import os
from pathlib import Path
import secrets
import stat
import sys

from refracto.declaration.loader import load_flow, load_scenario
from refracto.declaration.run_values import _parse_run_time


def _selection(args):
    projections = tuple(args.projection)
    if (len(set(projections)) != len(projections)
            or ("contract" in projections and "backend" not in projections)):
        raise ValueError("invalid projection selection")
    _parse_run_time(args.run_time)
    module, _, factory = args.adapter.partition(":")
    if any(not item.isidentifier() or keyword.iskeyword(item) for item in (*module.split("."), factory)):
        raise ValueError("expected an importable module and factory")
    return module, factory, projections


def _directory(path):
    """Pin each directory before descending, rejecting symlinks at every level."""
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    current = os.open(path.anchor or ".", flags)
    try:
        for part in path.parts[int(bool(path.anchor)):]:
            child = os.open(part, flags, dir_fd=current)
            os.close(current)
            current = child
        return current
    except BaseException:
        os.close(current)
        raise


def _owned_entry(directory, name, fd):
    """Check an entry without following it, while the original inode is pinned."""
    try:
        entry = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return stat.S_ISREG(entry.st_mode) and os.path.samestat(entry, os.fstat(fd))


@contextmanager
def _new_output(destination):
    """Publish once in a trusted directory without replacing a raced path.

    Detect displaced entries before and after linking. POSIX has no atomic
    compare-and-unlink here, so the directory must exclude hostile writers.
    """
    if destination is None:
        folder = Path(".refracto-reports")
        folder.mkdir(mode=0o700, exist_ok=True)
        path = folder / (secrets.token_hex(16) + ".json")
    else:
        path = Path(destination)
        if os.path.basename(destination) in ("", ".", ".."):
            raise ValueError("expected a file path")

    directory = _directory(path.parent)
    try:
        try:
            os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError()
        temporary = "." + secrets.token_hex(16) + ".tmp"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", closefd=False) as output:
                yield path, output
                output.flush()
                os.fsync(fd)
            if not _owned_entry(directory, temporary, fd):
                raise OSError("temporary file changed before publication")
            os.link(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory,
                    follow_symlinks=False)
            if not _owned_entry(directory, path.name, fd) or not _owned_entry(directory, temporary, fd):
                raise OSError("output changed during publication")
        finally:
            try:
                if _owned_entry(directory, temporary, fd):
                    os.unlink(temporary, dir_fd=directory)
            finally:
                os.close(fd)
    finally:
        os.close(directory)


def publish(args):
    """Preflight selection and destination before a trusted factory can run."""
    execute = args.cmd in ("run", "run-flow")
    failure = "invalid execution options"
    try:
        if execute:
            module, factory, projections = _selection(args)
        failure = "invalid or inaccessible declaration"
        load = load_flow if args.cmd in ("run-flow", "validate-flow") else load_scenario
        plan = load(args.path)
        failure = "export destination unavailable"
        with _new_output(args.output if execute else args.export) as (path, output):
            from refracto.exporting import (_declaration_document as declaration_document,
                                           _run_document as run_document)
            if execute:
                failure = "host invocation failed"
                host = getattr(import_module(module), factory)()
                failure = "execution failed"
                document = run_document(plan, host, projections=projections,
                                        run_time=args.run_time, full_local=args.full_local)
                status = document["report"]["status"]
                code = 0 if status == "PASSED" else 1
            else:
                failure = "declaration export failed"
                document = declaration_document(plan)
                status, code = "VALID", 0
            failure = "report publication failed"
            json.dump(document, output, ensure_ascii=True, allow_nan=False, indent=2)
            output.write("\n")
    except (Exception, SystemExit):
        # Host messages and exception names are not trusted diagnostics. An
        # early host exit, including SystemExit(0), cannot signal success.
        print(f"ERROR {failure}", file=sys.stderr)
        return 2
    print(status, json.dumps(str(path)))
    return code
