"""Output formatters (text, JSON, Markdown, SARIF 2.1.0) for mcpvigil."""

from __future__ import annotations

import json
from typing import Any

from mcpvigil import __version__
from mcpvigil.diff import DiffReport
from mcpvigil.models import AuditReport, Severity


def format_report_text(report: AuditReport) -> str:
    lines: list[str] = []
    lines.append(
        f"mcpvigil v{__version__} — scanned {len(report.files_scanned)} file(s), "
        f"{report.servers_checked} server(s)"
    )
    lines.append("-" * 68)
    if not report.findings:
        lines.append("PASS: No issues found.")
        return "\n".join(lines)

    for f in report.findings:
        sev = f.severity.value.upper().ljust(7)
        loc = f" [{f.location}]" if f.location else ""
        lines.append(f"{sev} {f.rule_id}  {f.file_path}{loc}")
        lines.append(f"        {f.message}")
        if f.hint:
            lines.append(f"        Hint: {f.hint}")

    lines.append("-" * 68)
    lines.append(
        f"Summary: {report.error_count} error(s), "
        f"{report.warning_count} warning(s), "
        f"{report.info_count} info"
    )
    return "\n".join(lines)


def format_report_json(report: AuditReport) -> str:
    return json.dumps(report.to_dict(), indent=2)


def format_report_markdown(report: AuditReport) -> str:
    lines = [
        f"## mcpvigil Audit Report (v{__version__})",
        "",
        f"- **Files scanned:** {len(report.files_scanned)}",
        f"- **Servers checked:** {report.servers_checked}",
        f"- **Errors:** {report.error_count} | **Warnings:** {report.warning_count} | **Info:** {report.info_count}",
        "",
    ]
    if not report.findings:
        lines.append("All MCP configurations passed without findings.")
        return "\n".join(lines)

    lines.append("| Severity | Rule | File | Location | Message |")
    lines.append("|---|---|---|---|---|")
    for f in report.findings:
        loc = f.location or "-"
        msg = f.message.replace("|", "\\|")
        lines.append(f"| `{f.severity.value.upper()}` | `{f.rule_id}` | `{f.file_path}` | `{loc}` | {msg} |")
    return "\n".join(lines)


def format_report_sarif(report: AuditReport) -> str:
    level_map = {
        Severity.ERROR: "error",
        Severity.WARNING: "warning",
        Severity.INFO: "note",
    }
    results: list[dict[str, Any]] = []
    for f in report.findings:
        results.append(
            {
                "ruleId": f.rule_id,
                "level": level_map[f.severity],
                "message": {"text": f.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f.file_path.replace("\\", "/")},
                        }
                    }
                ],
            }
        )

    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "mcpvigil",
                        "version": __version__,
                        "informationUri": "https://github.com/bidarx/mcpvigil",
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2)


def format_diff_text(report: DiffReport) -> str:
    lines = [
        f"mcpvigil diff: {report.file_a}  <->  {report.file_b}",
        "-" * 68,
    ]
    if not report.has_drift:
        lines.append(f"IDENTICAL: {len(report.identical)} server(s) match structurally.")
        return "\n".join(lines)

    if report.only_in_a:
        lines.append(f"Only in A ({len(report.only_in_a)}): {', '.join(report.only_in_a)}")
    if report.only_in_b:
        lines.append(f"Only in B ({len(report.only_in_b)}): {', '.join(report.only_in_b)}")
    if report.modified:
        lines.append(f"Modified ({len(report.modified)}):")
        for mod in report.modified:
            lines.append(f"  - {mod.server}")
            for ch in mod.changes:
                lines.append(f"      {ch}")
    if report.identical:
        lines.append(f"Identical ({len(report.identical)}): {', '.join(report.identical)}")
    return "\n".join(lines)
