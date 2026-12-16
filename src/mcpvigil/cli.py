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
from mcpvigil.fixer import create_backup, plan_and_apply_fixes
from mcpvigil.formatters import (
    format_diff_text,
    format_report_html,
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
        description="Zero-dependency MCP configuration auditor, secret scanner, safe fixer, and cross-client diff CLI.",
    )
    parser.add_argument("--version", action="version", version=f"mcpvigil {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # check
    p_check = sub.add_parser("check", help="Audit one or more JSON/TOML MCP configuration files (read-only).")
    p_check.add_argument("files", nargs="*", help="Paths to MCP config files (.json or .toml).")
    p_check.add_argument(
        "--discover",
        action="store_true",
        help="Auto-discover local MCP configs (Codex, Antigravity, Claude, Cursor, VS Code, Windsurf, Zed).",
    )
    p_check.add_argument(
        "--format",
        choices=("text", "json", "markdown", "html", "sarif"),
        default="text",
        help="Output format (default: text).",
    )
    p_check.add_argument("-o", "--output", help="Write report to a file instead of stdout.")
    p_check.add_argument(
        "--fail-on",
        choices=("error", "warning", "none"),
        default="error",
        help="Exit non-zero when findings at or above this severity exist (default: error).",
    )
    p_check.add_argument("--no-check-bins", action="store_true", help="Skip executable PATH checks.")
    p_check.add_argument("--no-check-paths", action="store_true", help="Skip local script path checks.")

    # fix
    p_fix = sub.add_parser(
        "fix",
        help="Preview (dry-run by default) or apply safe security fixes to a JSON MCP config with automatic backup.",
    )
    p_fix.add_argument("file", help="Path to JSON MCP configuration file.")
    p_fix.add_argument(
        "--apply",
        action="store_true",
        help="Actually write fixes after creating a timestamped backup. Without --apply, runs in dry-run mode.",
    )
    p_fix.add_argument("--backup-dir", help="Optional directory for backup file when --apply is used.")

    # backup
    p_bak = sub.add_parser("backup", help="Create a timestamped backup copy of an MCP config file.")
    p_bak.add_argument("file", help="Path to MCP config file.")
    p_bak.add_argument("--backup-dir", help="Optional destination directory for the backup.")

    # diff
    p_diff = sub.add_parser("diff", help="Compare two MCP config files (JSON or TOML) for structural drift.")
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
            rendered = format_report_json(report)
        elif args.format == "markdown":
            rendered = format_report_markdown(report)
        elif args.format == "html":
            rendered = format_report_html(report)
        elif args.format == "sarif":
            rendered = format_report_sarif(report)
        else:
            rendered = format_report_text(report)

        if args.output:
            try:
                Path(args.output).write_text(rendered, encoding="utf-8")
            except OSError as exc:
                print(f"Error writing report to {args.output}: {exc}", file=sys.stderr)
                return 2
            print(f"Wrote {args.format} report to {args.output}")
        else:
            print(rendered)

        if args.fail_on == "error" and report.error_count > 0:
            return 1
        if args.fail_on == "warning" and (report.error_count > 0 or report.warning_count > 0):
            return 1
        return 0

    if args.command == "fix":
        try:
            res = plan_and_apply_fixes(args.file, apply=args.apply, backup_dir=args.backup_dir)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        if not res.actions:
            print("No safe automated fixes needed.")
            return 0

        mode = "APPLIED" if res.applied else "DRY-RUN (no files modified; pass --apply to write)"
        print(f"mcpvigil fix [{mode}] — {len(res.actions)} change(s):")
        for act in res.actions:
            print(f"  - [{act.location}] {act.description}")
        if res.diff_preview:
            print("\nDiff Preview (secrets masked):")
            print(res.diff_preview)
        if res.backup_path:
            print(f"Backup saved to: {res.backup_path}")
        return 0

    if args.command == "backup":
        try:
            dest = create_backup(args.file, backup_dir=args.backup_dir)
        except OSError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        print(f"Backup created: {dest}")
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
                    [
                        {"client": d.client, "path": str(d.path), "exists": d.exists, "format": d.fmt}
                        for d in found
                    ],
                    indent=2,
                )
            )
        else:
            if not found:
                print("No local MCP configuration files found.")
            else:
                for d in found:
                    status = "FOUND  " if d.exists else "MISSING"
                    print(f"[{status}] {d.client:<24} ({d.fmt.upper():<4}) {d.path}")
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
