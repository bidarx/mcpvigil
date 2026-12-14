"""Auto-discovery of common local MCP configuration files across OSes and clients."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DiscoveredConfig:
    client: str
    path: Path
    exists: bool


def candidate_config_paths(cwd: Path | None = None) -> list[tuple[str, Path]]:
    """Return known MCP config paths for popular AI clients."""
    home = Path.home()
    workdir = cwd or Path.cwd()
    candidates: list[tuple[str, Path]] = []

    if sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
        candidates.extend(
            [
                ("Claude Desktop", appdata / "Claude" / "claude_desktop_config.json"),
                ("Cursor (Global)", home / ".cursor" / "mcp.json"),
                ("Windsurf", home / ".codeium" / "windsurf" / "mcp_config.json"),
                ("VS Code (User)", appdata / "Code" / "User" / "mcp.json"),
                ("Claude Code", home / ".claude.json"),
                ("Zed", appdata / "Zed" / "settings.json"),
            ]
        )
    elif sys.platform == "darwin":
        app_support = home / "Library" / "Application Support"
        candidates.extend(
            [
                ("Claude Desktop", app_support / "Claude" / "claude_desktop_config.json"),
                ("Cursor (Global)", home / ".cursor" / "mcp.json"),
                ("Windsurf", home / ".codeium" / "windsurf" / "mcp_config.json"),
                ("VS Code (User)", app_support / "Code" / "User" / "mcp.json"),
                ("Claude Code", home / ".claude.json"),
                ("Zed", home / ".config" / "zed" / "settings.json"),
            ]
        )
    else:
        xdg_config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
        candidates.extend(
            [
                ("Claude Desktop", xdg_config / "Claude" / "claude_desktop_config.json"),
                ("Cursor (Global)", home / ".cursor" / "mcp.json"),
                ("Windsurf", home / ".codeium" / "windsurf" / "mcp_config.json"),
                ("VS Code (User)", xdg_config / "Code" / "User" / "mcp.json"),
                ("Claude Code", home / ".claude.json"),
                ("Zed", xdg_config / "zed" / "settings.json"),
            ]
        )

    # Workspace-local configs
    candidates.extend(
        [
            ("Project .mcp.json", workdir / ".mcp.json"),
            ("Project Cursor", workdir / ".cursor" / "mcp.json"),
            ("Project VS Code", workdir / ".vscode" / "mcp.json"),
        ]
    )
    return candidates


def discover_configs(cwd: Path | None = None, only_existing: bool = True) -> list[DiscoveredConfig]:
    """Discover MCP configuration files on the local machine."""
    results: list[DiscoveredConfig] = []
    seen: set[Path] = set()
    for client, path in candidate_config_paths(cwd=cwd):
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        exists = path.is_file()
        if only_existing and not exists:
            continue
        results.append(DiscoveredConfig(client=client, path=path, exists=exists))
    return results
