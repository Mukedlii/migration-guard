"""CLI: migration-guard check <migration.py> [...] [--rows N] [--format text|markdown|json]

Exit code 1 when any danger finding exists (usable as a PR check), else 0.
"""
import argparse
import sys

from .executor import run_timings
from .parser import parse_migration
from .report import render_json, render_markdown, render_text, verdict
from .rules import check

RENDERERS = {"text": render_text, "markdown": render_markdown, "json": render_json}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="migration-guard")
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="Check Django migration files")
    chk.add_argument("paths", nargs="+")
    chk.add_argument("--rows", type=int, default=50000, help="Synthetic table size for DDL timing")
    chk.add_argument("--format", choices=sorted(RENDERERS), default="text")
    chk.add_argument("--no-exec", action="store_true", help="Static rules only, skip DDL execution timing")
    args = parser.parse_args(argv)

    exit_code = 0
    for path in args.paths:
        mig = parse_migration(path)
        findings = check(mig)
        timings = [] if args.no_exec else run_timings(mig, rows=args.rows)
        sys.stdout.write(RENDERERS[args.format](path, findings, timings))
        if verdict(findings) == "BLOCK":
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
