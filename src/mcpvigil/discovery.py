"""Auto-discovery of official MCP configuration files across AI clients and OSes."""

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
    fmt: str = "json"


def candidate_config_paths(cwd: Path | None = None) -> list[tuple[str, Path, str]]:
    """Return known official MCP config paths for Codex, Antigravity, Claude, Cursor, VS Code, Windsurf, Zed."""
    home = Path.home()
    workdir = cwd or Path.cwd()
    candidates: list[tuple[str, Path, str]] = []

    # Cross-platform home-level configs
    candidates.extend(
        [
            ("OpenAI Codex (Global)", home / ".codex" / "config.toml", "toml"),
            ("Antigravity (Global)", home / ".gemini" / "config" / "mcp_config.json", "json"),
            ("Antigravity (Legacy)", home / ".gemini" / "antigravity" / "mcp_config.json", "json"),
            ("Cursor (Global)", home / ".cursor" / "mcp.json", "json"),
            ("Windsurf", home / ".codeium" / "windsurf" / "mcp_config.json", "json"),
            ("Claude Code", home / ".claude.json", "json"),
        ]
    )

    if sys.platform == "win32":
        appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
        candidates.extend(
            [
                ("Claude Desktop", appdata / "Claude" / "claude_desktop_config.json", "json"),
                ("VS Code (User)", appdata / "Code" / "User" / "mcp.json", "json"),
                ("Zed", appdata / "Zed" / "settings.json", "json"),
            ]
        )
    elif sys.platform == "darwin":
        app_support = home / "Library" / "Application Support"
        candidates.extend(
            [
                ("Claude Desktop", app_support / "Claude" / "claude_desktop_config.json", "json"),
                ("VS Code (User)", app_support / "Code" / "User" / "mcp.json", "json"),
                ("Zed", home / ".config" / "zed" / "settings.json", "json"),
            ]
        )
    else:
        xdg_config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config"))
        candidates.extend(
            [
                ("Claude Desktop", xdg_config / "claude" / "claude_desktop_config.json", "json"),
                ("Claude Desktop (Alt)", xdg_config / "Claude" / "claude_desktop_config.json", "json"),
                ("VS Code (User)", xdg_config / "Code" / "User" / "mcp.json", "json"),
                ("Zed", xdg_config / "zed" / "settings.json", "json"),
            ]
        )

    # Workspace-local configs
    candidates.extend(
        [
            ("Project Codex", workdir / ".codex" / "config.toml", "toml"),
            ("Project Antigravity", workdir / ".agents" / "mcp_config.json", "json"),
            ("Project .mcp.json", workdir / ".mcp.json", "json"),
            ("Project Cursor", workdir / ".cursor" / "mcp.json", "json"),
            ("Project VS Code", workdir / ".vscode" / "mcp.json", "json"),
        ]
    )
    return candidates


def discover_configs(cwd: Path | None = None, only_existing: bool = True) -> list[DiscoveredConfig]:
    """Discover MCP configuration files on the local machine."""
    results: list[DiscoveredConfig] = []
    seen: set[Path] = set()
    for client, path, fmt in candidate_config_paths(cwd=cwd):
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        exists = path.is_file()
        if only_existing and not exists:
            continue
        results.append(DiscoveredConfig(client=client, path=path, exists=exists, fmt=fmt))
    return results
