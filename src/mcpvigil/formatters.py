"""Output formatters (text, JSON, Markdown, HTML, SARIF 2.1.0) for mcpvigil."""

from __future__ import annotations

import html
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


def format_report_html(report: AuditReport) -> str:
    """Render a self-contained dark-mode HTML audit report (all values safely escaped)."""
    rows: list[str] = []
    for f in report.findings:
        sev = f.severity.value
        hint_html = f'<div class="hint">{html.escape(f.hint)}</div>' if f.hint else ""
        rows.append(
            "<tr>"
            f'<td><span class="badge {sev}">{html.escape(sev.upper())}</span></td>'
            f"<td><code>{html.escape(f.rule_id)}</code></td>"
            f"<td><code>{html.escape(f.file_path)}</code></td>"
            f"<td><code>{html.escape(f.location or '-')}</code></td>"
            f"<td>{html.escape(f.message)}{hint_html}</td>"
            "</tr>"
        )

    table_body = (
        "\n".join(rows)
        if rows
        else '<tr><td colspan="5" class="pass">PASS: No issues found across scanned MCP configurations.</td></tr>'
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>mcpvigil Audit Report</title>
<style>
  :root {{ color-scheme: dark; }}
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0d1117; color: #e6edf3; margin: 0; padding: 24px; }}
  .wrap {{ max-width: 1120px; margin: 0 auto; }}
  h1 {{ font-size: 1.5rem; margin: 0 0 6px; }}
  .sub {{ color: #8b949e; margin: 0 0 20px; font-size: 0.9rem; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 20px; }}
  .card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 14px; }}
  .card .label {{ color: #8b949e; font-size: 0.8rem; text-transform: uppercase; }}
  .card .val {{ font-size: 1.6rem; font-weight: 700; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; background: #161b22; border: 1px solid #30363d; border-radius: 8px; overflow: hidden; }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #21262d; vertical-align: top; font-size: 0.9rem; }}
  th {{ background: #1c2128; color: #8b949e; font-weight: 600; }}
  code {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 0.85em; }}
  .badge {{ padding: 2px 8px; border-radius: 999px; font-size: 0.75rem; font-weight: 700; }}
  .badge.error {{ background: #490202; color: #ff7b72; border: 1px solid #f85149; }}
  .badge.warning {{ background: #3b2300; color: #d29922; border: 1px solid #bb8009; }}
  .badge.info {{ background: #0c2d6b; color: #58a6ff; border: 1px solid #1f6feb; }}
  .hint {{ color: #8b949e; font-size: 0.82rem; margin-top: 4px; }}
  .pass {{ color: #3fb950; font-weight: 600; text-align: center; padding: 20px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>mcpvigil Audit Report</h1>
  <p class="sub">Version {html.escape(__version__)} &middot; Zero-dependency local MCP security &amp; config audit</p>
  <div class="cards">
    <div class="card"><div class="label">Files</div><div class="val">{len(report.files_scanned)}</div></div>
    <div class="card"><div class="label">Servers</div><div class="val">{report.servers_checked}</div></div>
    <div class="card"><div class="label">Errors</div><div class="val" style="color:#ff7b72">{report.error_count}</div></div>
    <div class="card"><div class="label">Warnings</div><div class="val" style="color:#d29922">{report.warning_count}</div></div>
    <div class="card"><div class="label">Info</div><div class="val" style="color:#58a6ff">{report.info_count}</div></div>
  </div>
  <table>
    <thead><tr><th>Severity</th><th>Rule</th><th>File</th><th>Location</th><th>Message</th></tr></thead>
    <tbody>{table_body}</tbody>
  </table>
</div>
</body>
</html>
"""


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
