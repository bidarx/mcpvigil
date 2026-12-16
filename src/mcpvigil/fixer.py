"""Safe config backup, dry-run diff preview, and non-destructive fix engine for MCP JSON configs."""

from __future__ import annotations

import copy
import datetime
import difflib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mcpvigil.auditor import LOCALHOST_HOSTS, extract_servers
from mcpvigil.secrets import detect_secret, mask_secret


@dataclass
class FixAction:
    server: str
    location: str
    description: str


@dataclass
class FixResult:
    file_path: str
    dry_run: bool
    actions: list[FixAction] = field(default_factory=list)
    diff_preview: str = ""
    backup_path: str | None = None
    applied: bool = False


def create_backup(file_path: str | Path, backup_dir: str | Path | None = None) -> Path:
    """Create a timestamped backup copy of a configuration file without modifying the original."""
    src = Path(file_path)
    if not src.is_file():
        raise FileNotFoundError(f"Cannot back up missing file: {src}")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest_dir = Path(backup_dir) if backup_dir else src.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{src.name}.mcpvigil.{stamp}.bak"
    shutil.copy2(src, dest)
    return dest


def _redact_for_diff(obj: Any) -> Any:
    """Return a copy of obj with any detected secrets masked so diff previews never print raw keys."""
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if isinstance(v, str) and detect_secret(v, key_name=str(k)):
                out[k] = f"<REDACTED:{mask_secret(v)}>"
            else:
                out[k] = _redact_for_diff(v)
        return out
    if isinstance(obj, list):
        return [
            f"<REDACTED:{mask_secret(item)}>" if isinstance(item, str) and detect_secret(item) else _redact_for_diff(item)
            for item in obj
        ]
    return obj


def plan_and_apply_fixes(
    file_path: str | Path,
    *,
    apply: bool = False,
    backup_dir: str | Path | None = None,
) -> FixResult:
    """Plan safe fixes for a JSON MCP config file. Never modifies the file unless apply=True."""
    path = Path(file_path)
    result = FixResult(file_path=str(path), dry_run=not apply)

    if path.suffix.lower() == ".toml":
        raise ValueError("Automated fix currently supports JSON configs; TOML files are audited read-only.")

    raw = path.read_text(encoding="utf-8-sig")
    original_data = json.loads(raw)
    if not isinstance(original_data, dict):
        raise ValueError("Root JSON value must be an object.")

    container_key, servers = extract_servers(original_data)
    if container_key is None or servers is None:
        return result

    updated_data = copy.deepcopy(original_data)
    _, updated_servers = extract_servers(updated_data)
    assert updated_servers is not None

    for server_name, cfg in updated_servers.items():
        if not isinstance(cfg, dict):
            continue

        # 1. Replace hardcoded env secrets with ${ENV_KEY} reference
        env = cfg.get("env")
        if isinstance(env, dict):
            for env_key, env_val in list(env.items()):
                if isinstance(env_val, str):
                    sec = detect_secret(env_val, key_name=env_key)
                    if sec:
                        env[env_key] = "${" + env_key + "}"
                        result.actions.append(
                            FixAction(
                                server=server_name,
                                location=f"{container_key}.{server_name}.env.{env_key}",
                                description=f"Replace hardcoded {sec.kind} ({sec.masked_value}) with ${{{env_key}}}",
                            )
                        )

        # 2. Replace hardcoded header secrets with placeholder env reference
        headers = cfg.get("headers")
        if isinstance(headers, dict):
            for h_key, h_val in list(headers.items()):
                if isinstance(h_val, str):
                    sec = detect_secret(h_val, key_name=h_key)
                    if sec:
                        env_placeholder = f"{server_name.upper().replace('-', '_')}_{h_key.upper().replace('-', '_')}"
                        headers[h_key] = f"Bearer ${{{env_placeholder}}}" if h_val.lower().startswith("bearer ") else f"${{{env_placeholder}}}"
                        result.actions.append(
                            FixAction(
                                server=server_name,
                                location=f"{container_key}.{server_name}.headers.{h_key}",
                                description=f"Replace hardcoded {sec.kind} ({sec.masked_value}) with env placeholder",
                            )
                        )

        # 3. Remove wildcard '*' from autoApprove / alwaysAllow
        for field_name in ("autoApprove", "alwaysAllow"):
            val = cfg.get(field_name)
            if isinstance(val, list) and any(x in ("*", "all") for x in val):
                cfg[field_name] = [x for x in val if x not in ("*", "all")]
                result.actions.append(
                    FixAction(
                        server=server_name,
                        location=f"{container_key}.{server_name}.{field_name}",
                        description=f"Remove wildcard entry from '{field_name}'",
                    )
                )

        # 4. Upgrade non-localhost http:// to https://
        for url_key in ("url", "serverUrl"):
            url_val = cfg.get(url_key)
            if isinstance(url_val, str):
                parsed = urlparse(url_val)
                if parsed.scheme == "http" and (parsed.hostname or "").lower() not in LOCALHOST_HOSTS:
                    cfg[url_key] = "https://" + url_val[len("http://") :]
                    result.actions.append(
                        FixAction(
                            server=server_name,
                            location=f"{container_key}.{server_name}.{url_key}",
                            description=f"Upgrade unencrypted remote URL to HTTPS ({parsed.hostname})",
                        )
                    )

    if not result.actions:
        return result

    masked_before = json.dumps(_redact_for_diff(original_data), indent=2).splitlines(keepends=True)
    # The proposed configuration may still contain secrets unrelated to the
    # planned fixes. Redact both sides before generating a user-visible diff.
    after_lines = json.dumps(_redact_for_diff(updated_data), indent=2).splitlines(keepends=True)
    result.diff_preview = "".join(
        difflib.unified_diff(
            masked_before,
            after_lines,
            fromfile=f"{path.name} (current, masked)",
            tofile=f"{path.name} (proposed)",
        )
    )

    if apply:
        backup = create_backup(path, backup_dir=backup_dir)
        result.backup_path = str(backup)
        path.write_text(json.dumps(updated_data, indent=2) + "\n", encoding="utf-8")
        result.applied = True

    return result
