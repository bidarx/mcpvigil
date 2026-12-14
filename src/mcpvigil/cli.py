"""Command-line interface for mcpvigil."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from mcpvigil import __version__
from mcpvigil.auditor import audit_files
from mcpvigil.diff import diff_configs
from mcpvigil.discovery import discover_configs
from mcpvigil.formatters import (
    format_diff_text,
    format_report_json,
    format_report_markdown,
    format_report_sarif,
    format_report_text,
)

EXAMPLE_CONFIG = {
    "mcpServers": {
        "filesystem": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
        },
        "github": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-github"],
            "env": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_PERSONAL_ACCESS_TOKEN}"
            },
        },
    }
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcpvigil",
        description="Zero-dependency MCP configuration auditor, secret scanner, and cross-client diff CLI.",
    )
    parser.add_argument("--version", action="version", version=f"mcpvigil {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # check
    p_check = sub.add_parser("check", help="Audit one or more MCP JSON configuration files.")
    p_check.add_argument("files", nargs="*", help="Paths to MCP config files.")
    p_check.add_argument(
        "--discover",
        action="store_true",
        help="Auto-discover local MCP configs (Claude Desktop, Cursor, Windsurf, VS Code, Zed).",
    )
    p_check.add_argument(
        "--format",
        choices=("text", "json", "markdown", "sarif"),
        default="text",
        help="Output format (default: text).",
    )
    p_check.add_argument(
        "--fail-on",
        choices=("error", "warning", "none"),
        default="error",
        help="Exit non-zero when findings at or above this severity exist (default: error).",
    )
    p_check.add_argument(
        "--no-check-bins",
        action="store_true",
        help="Skip verifying whether command executables exist on PATH.",
    )
    p_check.add_argument(
        "--no-check-paths",
        action="store_true",
        help="Skip verifying whether local file paths in args exist on disk.",
    )

    # diff
    p_diff = sub.add_parser("diff", help="Compare two MCP config files for structural drift.")
    p_diff.add_argument("file_a", help="First MCP config file.")
    p_diff.add_argument("file_b", help="Second MCP config file.")
    p_diff.add_argument("--format", choices=("text", "json"), default="text")

    # discover
    p_disc = sub.add_parser("discover", help="List detected MCP config files on this machine.")
    p_disc.add_argument("--all", action="store_true", help="Show known paths even if missing.")
    p_disc.add_argument("--format", choices=("text", "json"), default="text")

    # init-example
    p_init = sub.add_parser("init-example", help="Write a clean, secret-safe example mcp.json.")
    p_init.add_argument("output", nargs="?", default="mcp.example.json", help="Output file path.")
    p_init.add_argument("--force", action="store_true", help="Overwrite if output already exists.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check":
        targets: list[str] = list(args.files)
        if args.discover or not targets:
            discovered = discover_configs(only_existing=True)
            targets.extend(str(d.path) for d in discovered if str(d.path) not in targets)

        if not targets:
            print("No MCP configuration files provided or discovered.", file=sys.stderr)
            return 2

        report = audit_files(
            targets,
            check_bins=not args.no_check_bins,
            check_paths=not args.no_check_paths,
        )

        if args.format == "json":
            print(format_report_json(report))
        elif args.format == "markdown":
            print(format_report_markdown(report))
        elif args.format == "sarif":
            print(format_report_sarif(report))
        else:
            print(format_report_text(report))

        if args.fail_on == "error" and report.error_count > 0:
            return 1
        if args.fail_on == "warning" and (report.error_count > 0 or report.warning_count > 0):
            return 1
        return 0

    if args.command == "diff":
        try:
            d_report = diff_configs(args.file_a, args.file_b)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        if args.format == "json":
            print(json.dumps(d_report.to_dict(), indent=2))
        else:
            print(format_diff_text(d_report))
        return 1 if d_report.has_drift else 0

    if args.command == "discover":
        found = discover_configs(only_existing=not args.all)
        if args.format == "json":
            print(
                json.dumps(
                    [{"client": d.client, "path": str(d.path), "exists": d.exists} for d in found],
                    indent=2,
                )
            )
        else:
            if not found:
                print("No local MCP configuration files found.")
            else:
                for d in found:
                    status = "FOUND  " if d.exists else "MISSING"
                    print(f"[{status}] {d.client:<20} {d.path}")
        return 0

    if args.command == "init-example":
        out = Path(args.output)
        if out.exists() and not args.force:
            print(f"Refusing to overwrite existing file: {out} (use --force)", file=sys.stderr)
            return 2
        out.write_text(json.dumps(EXAMPLE_CONFIG, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote example MCP config to {out}")
        return 0

    return 2
