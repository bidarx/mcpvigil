"""Cross-client MCP configuration diffing without leaking secret values."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from mcpvigil.auditor import extract_servers


@dataclass
class ServerDiff:
    server: str
    changes: list[str] = field(default_factory=list)


@dataclass
class DiffReport:
    file_a: str
    file_b: str
    only_in_a: list[str] = field(default_factory=list)
    only_in_b: list[str] = field(default_factory=list)
    modified: list[ServerDiff] = field(default_factory=list)
    identical: list[str] = field(default_factory=list)

    @property
    def has_drift(self) -> bool:
        return bool(self.only_in_a or self.only_in_b or self.modified)

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_a": self.file_a,
            "file_b": self.file_b,
            "has_drift": self.has_drift,
            "only_in_a": self.only_in_a,
            "only_in_b": self.only_in_b,
            "modified": [asdict(m) for m in self.modified],
            "identical": self.identical,
        }


def _normalize_server(cfg: dict[str, Any]) -> dict[str, Any]:
    """Extract comparable non-secret structural fields of an MCP server entry."""
    raw_cmd = cfg.get("command")
    if isinstance(raw_cmd, dict):
        command = raw_cmd.get("path")
        args = raw_cmd.get("args", cfg.get("args", []))
        env = raw_cmd.get("env", cfg.get("env", {}))
    else:
        command = raw_cmd
        args = cfg.get("args", [])
        env = cfg.get("env", {})

    url = cfg.get("url") or cfg.get("serverUrl")
    env_keys = sorted(env.keys()) if isinstance(env, dict) else []
    header_keys = sorted(cfg["headers"].keys()) if isinstance(cfg.get("headers"), dict) else []

    return {
        "command": command,
        "args": args if isinstance(args, list) else [],
        "url": url,
        "env_keys": env_keys,
        "header_keys": header_keys,
    }


def _load_servers(path: Path) -> dict[str, dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Root JSON in {path} must be an object.")
    _, servers = extract_servers(data)
    if servers is None:
        raise ValueError(f"No recognized MCP server container found in {path}.")
    return {k: v for k, v in servers.items() if isinstance(v, dict)}


def diff_configs(file_a: str | Path, file_b: str | Path) -> DiffReport:
    """Compare two MCP configuration files and report structural drift."""
    path_a = Path(file_a)
    path_b = Path(file_b)
    servers_a = _load_servers(path_a)
    servers_b = _load_servers(path_b)

    keys_a = set(servers_a.keys())
    keys_b = set(servers_b.keys())

    report = DiffReport(
        file_a=str(path_a),
        file_b=str(path_b),
        only_in_a=sorted(keys_a - keys_b),
        only_in_b=sorted(keys_b - keys_a),
    )

    for name in sorted(keys_a & keys_b):
        norm_a = _normalize_server(servers_a[name])
        norm_b = _normalize_server(servers_b[name])
        changes: list[str] = []
        for field_name in ("command", "args", "url", "env_keys", "header_keys"):
            if norm_a[field_name] != norm_b[field_name]:
                changes.append(f"{field_name}: {norm_a[field_name]!r} -> {norm_b[field_name]!r}")
        if changes:
            report.modified.append(ServerDiff(server=name, changes=changes))
        else:
            report.identical.append(name)

    return report
