"""Core auditing logic for JSON and TOML MCP configuration files."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mcpvigil.models import AuditReport, Finding, Severity
from mcpvigil.secrets import detect_secret, is_placeholder
from mcpvigil.toml_compat import TomlParseError, loads_toml

CONTAINER_KEYS = ("mcpServers", "mcp_servers", "servers", "context_servers")

SCRIPT_EXTENSIONS = (
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".sh",
    ".bat",
    ".cmd",
    ".ps1",
    ".exe",
)

LOCALHOST_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def _parse_json_with_duplicates(raw: str) -> tuple[Any, list[tuple[str, str]]]:
    """Parse JSON while detecting duplicate or case-colliding keys at any object level."""
    duplicates: list[tuple[str, str]] = []

    def hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        seen_lower: dict[str, str] = {}
        for key, value in pairs:
            lower = key.lower()
            if key in result:
                duplicates.append((key, key))
            elif lower in seen_lower:
                duplicates.append((seen_lower[lower], key))
            seen_lower[lower] = key
            result[key] = value
        return result

    parsed = json.loads(raw, object_pairs_hook=hook)
    return parsed, duplicates


def _looks_like_local_path(arg: str) -> bool:
    if not arg or arg.startswith("-") or "://" in arg or arg.startswith("@"):
        return False
    if any(arg.lower().endswith(ext) for ext in SCRIPT_EXTENSIONS):
        return True
    if arg.startswith(("./", "../", ".\\", "..\\", "~/", "/", "\\")):
        return True
    if len(arg) >= 3 and arg[1] == ":" and arg[2] in ("\\", "/"):
        return True
    return False


def _resolve_arg_path(arg: str, base_dir: Path) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(arg))
    path = Path(expanded)
    if not path.is_absolute():
        path = base_dir / path
    return path


def _command_exists(command: str, base_dir: Path) -> bool:
    expanded = os.path.expandvars(os.path.expanduser(command))
    if os.path.sep in expanded or (os.path.altsep and os.path.altsep in expanded):
        candidate = Path(expanded)
        if not candidate.is_absolute():
            candidate = base_dir / candidate
        return candidate.is_file()
    return shutil.which(expanded) is not None


def extract_servers(data: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    """Extract the MCP server mapping and its container key name."""
    for key in CONTAINER_KEYS:
        if key in data:
            val = data[key]
            if isinstance(val, dict):
                return key, val
            return key, None
    return None, None


def load_config_document(path: Path) -> tuple[Any, list[tuple[str, str]]]:
    """Load a JSON or TOML MCP configuration file."""
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".toml":
        data = loads_toml(raw)
        return data, []
    return _parse_json_with_duplicates(raw)


def audit_file(
    file_path: str | Path,
    *,
    check_bins: bool = True,
    check_paths: bool = True,
) -> tuple[int, list[Finding]]:
    """Audit a single JSON or TOML MCP configuration file (read-only; never executes servers)."""
    path = Path(file_path)
    path_str = str(path)
    findings: list[Finding] = []

    if not path.is_file():
        findings.append(
            Finding(
                rule_id="MCP001",
                severity=Severity.ERROR,
                message=f"Configuration file not found: {path_str}",
                file_path=path_str,
            )
        )
        return 0, findings

    try:
        data, duplicates = load_config_document(path)
    except (OSError, UnicodeDecodeError) as exc:
        findings.append(
            Finding(
                rule_id="MCP001",
                severity=Severity.ERROR,
                message=f"Could not read or decode file as UTF-8: {exc}",
                file_path=path_str,
            )
        )
        return 0, findings
    except json.JSONDecodeError as exc:
        findings.append(
            Finding(
                rule_id="MCP001",
                severity=Severity.ERROR,
                message=f"Invalid JSON syntax at line {exc.lineno}, column {exc.colno}: {exc.msg}",
                file_path=path_str,
                location=f"line {exc.lineno}:{exc.colno}",
                hint="Fix trailing commas, missing quotes, or invalid JSON escapes.",
            )
        )
        return 0, findings
    except TomlParseError as exc:
        findings.append(
            Finding(
                rule_id="MCP001",
                severity=Severity.ERROR,
                message=f"Invalid TOML syntax: {exc}",
                file_path=path_str,
                hint="Verify table headers [mcp_servers.<name>] and key = value syntax.",
            )
        )
        return 0, findings

    if not isinstance(data, dict):
        findings.append(
            Finding(
                rule_id="MCP001",
                severity=Severity.ERROR,
                message="Root configuration value must be an object/table.",
                file_path=path_str,
            )
        )
        return 0, findings

    for first, second in duplicates:
        findings.append(
            Finding(
                rule_id="MCP003",
                severity=Severity.ERROR,
                message=f"Duplicate or case-colliding key detected: '{first}' vs '{second}'.",
                file_path=path_str,
                server=second,
                hint="Remove or rename duplicate keys so MCP clients do not silently overwrite entries.",
            )
        )

    container_key, servers = extract_servers(data)
    if container_key is None:
        findings.append(
            Finding(
                rule_id="MCP002",
                severity=Severity.ERROR,
                message=(
                    "No recognized MCP server container key found "
                    f"(expected one of: {', '.join(CONTAINER_KEYS)})."
                ),
                file_path=path_str,
            )
        )
        return 0, findings

    if servers is None:
        findings.append(
            Finding(
                rule_id="MCP002",
                severity=Severity.ERROR,
                message=f"'{container_key}' must be an object/table mapping server names to configs.",
                file_path=path_str,
                location=container_key,
            )
        )
        return 0, findings

    base_dir = path.resolve().parent
    servers_checked = 0

    for server_name, config in servers.items():
        servers_checked += 1
        loc_prefix = f"{container_key}.{server_name}"

        if not isinstance(config, dict):
            findings.append(
                Finding(
                    rule_id="MCP004",
                    severity=Severity.ERROR,
                    message=f"Server '{server_name}' configuration must be an object/table.",
                    file_path=path_str,
                    server=server_name,
                    location=loc_prefix,
                )
            )
            continue

        is_disabled = config.get("enabled") is False or config.get("disabled") is True
        if is_disabled:
            findings.append(
                Finding(
                    rule_id="MCP012",
                    severity=Severity.INFO,
                    message=f"Server '{server_name}' is explicitly disabled.",
                    file_path=path_str,
                    server=server_name,
                    location=loc_prefix,
                )
            )

        # Zed wraps command in {"command": {"path": "...", "args": [...], "env": {...}}}
        raw_command = config.get("command")
        if isinstance(raw_command, dict):
            command = raw_command.get("path")
            args = raw_command.get("args", config.get("args"))
            env = raw_command.get("env", config.get("env"))
        else:
            command = raw_command
            args = config.get("args")
            env = config.get("env")

        if "url" in config:
            url = config["url"]
            has_http = url is not None
        elif "serverUrl" in config:
            url = config["serverUrl"]
            has_http = url is not None
        else:
            url = None
            has_http = False
        headers = config.get("headers") if "headers" in config else config.get("http_headers")
        headers_key = "http_headers" if ("http_headers" in config and "headers" not in config) else "headers"

        has_stdio = command is not None

        if not has_stdio and not has_http:
            findings.append(
                Finding(
                    rule_id="MCP004",
                    severity=Severity.ERROR,
                    message=f"Server '{server_name}' defines neither 'command' (stdio) nor 'url'/'serverUrl' (HTTP/SSE).",
                    file_path=path_str,
                    server=server_name,
                    location=loc_prefix,
                )
            )
        elif has_stdio and has_http:
            findings.append(
                Finding(
                    rule_id="MCP004",
                    severity=Severity.WARNING,
                    message=f"Server '{server_name}' defines both 'command' and 'url'; clients may pick an unexpected transport.",
                    file_path=path_str,
                    server=server_name,
                    location=loc_prefix,
                )
            )

        if has_stdio:
            if not isinstance(command, str) or not command.strip():
                findings.append(
                    Finding(
                        rule_id="MCP004",
                        severity=Severity.ERROR,
                        message=f"Server '{server_name}' has an invalid or empty 'command'.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.command",
                    )
                )
            elif check_bins and not is_disabled and not _command_exists(command, base_dir):
                findings.append(
                    Finding(
                        rule_id="MCP006",
                        severity=Severity.WARNING,
                        message=f"Executable '{command}' for server '{server_name}' was not found on PATH or disk.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.command",
                        hint="Verify the executable is installed or provide an absolute path.",
                    )
                )

        if args is not None:
            if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
                findings.append(
                    Finding(
                        rule_id="MCP005",
                        severity=Severity.ERROR,
                        message=f"Server '{server_name}' field 'args' must be a list of strings.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.args",
                    )
                )
            else:
                for idx, arg in enumerate(args):
                    secret = detect_secret(arg)
                    if secret:
                        findings.append(
                            Finding(
                                rule_id="MCP008",
                                severity=Severity.ERROR,
                                message=(
                                    f"Hardcoded {secret.kind} ({secret.masked_value}) "
                                    f"found in args[{idx}] of server '{server_name}'."
                                ),
                                file_path=path_str,
                                server=server_name,
                                location=f"{loc_prefix}.args[{idx}]",
                                hint="Move credentials into environment variables instead of CLI arguments.",
                            )
                        )
                    elif check_paths and not is_disabled and _looks_like_local_path(arg):
                        resolved = _resolve_arg_path(arg, base_dir)
                        if not resolved.exists():
                            findings.append(
                                Finding(
                                    rule_id="MCP007",
                                    severity=Severity.WARNING,
                                    message=(
                                        f"Referenced local path '{arg}' in server '{server_name}' "
                                        f"does not exist (resolved: {resolved})."
                                    ),
                                    file_path=path_str,
                                    server=server_name,
                                    location=f"{loc_prefix}.args[{idx}]",
                                )
                            )

        if env is not None:
            if not isinstance(env, dict):
                findings.append(
                    Finding(
                        rule_id="MCP005",
                        severity=Severity.ERROR,
                        message=f"Server '{server_name}' field 'env' must be a table/object.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.env",
                    )
                )
            else:
                for env_key, env_val in env.items():
                    if not isinstance(env_val, str):
                        findings.append(
                            Finding(
                                rule_id="MCP005",
                                severity=Severity.ERROR,
                                message=f"Environment value '{env_key}' in server '{server_name}' must be a string.",
                                file_path=path_str,
                                server=server_name,
                                location=f"{loc_prefix}.env.{env_key}",
                            )
                        )
                        continue
                    secret = detect_secret(env_val, key_name=env_key)
                    if secret:
                        findings.append(
                            Finding(
                                rule_id="MCP008",
                                severity=Severity.ERROR,
                                message=(
                                    f"Hardcoded {secret.kind} ({secret.masked_value}) "
                                    f"in env '{env_key}' of server '{server_name}'."
                                ),
                                file_path=path_str,
                                server=server_name,
                                location=f"{loc_prefix}.env.{env_key}",
                                hint="Use an environment variable reference like ${" + env_key + "} instead of a literal secret.",
                            )
                        )
                    elif is_placeholder(env_val):
                        findings.append(
                            Finding(
                                rule_id="MCP011",
                                severity=Severity.INFO,
                                message=f"Environment variable '{env_key}' in server '{server_name}' is empty or uses a placeholder.",
                                file_path=path_str,
                                server=server_name,
                                location=f"{loc_prefix}.env.{env_key}",
                            )
                        )

        if headers is not None:
            if not isinstance(headers, dict):
                findings.append(
                    Finding(
                        rule_id="MCP005",
                        severity=Severity.ERROR,
                        message=f"Server '{server_name}' field '{headers_key}' must be a table/object.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.{headers_key}",
                    )
                )
            else:
                for h_key, h_val in headers.items():
                    if isinstance(h_val, str):
                        secret = detect_secret(h_val, key_name=h_key)
                        if secret:
                            findings.append(
                                Finding(
                                    rule_id="MCP008",
                                    severity=Severity.ERROR,
                                    message=(
                                        f"Hardcoded {secret.kind} ({secret.masked_value}) "
                                        f"in header '{h_key}' of server '{server_name}'."
                                    ),
                                    file_path=path_str,
                                    server=server_name,
                                    location=f"{loc_prefix}.{headers_key}.{h_key}",
                                    hint="Avoid committing raw authorization tokens in shared MCP configs.",
                                )
                            )

        if has_http:
            if not isinstance(url, str) or not url.strip():
                findings.append(
                    Finding(
                        rule_id="MCP004",
                        severity=Severity.ERROR,
                        message=f"Server '{server_name}' has an invalid or empty 'url'.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.url",
                    )
                )
            else:
                parsed = urlparse(url)
                if parsed.scheme not in ("http", "https", "ws", "wss") or not parsed.netloc:
                    findings.append(
                        Finding(
                            rule_id="MCP004",
                            severity=Severity.ERROR,
                            message=f"Server '{server_name}' URL '{url}' is not a valid HTTP(S)/WS(S) URL.",
                            file_path=path_str,
                            server=server_name,
                            location=f"{loc_prefix}.url",
                        )
                    )
                elif parsed.scheme in ("http", "ws") and (parsed.hostname or "").lower() not in LOCALHOST_HOSTS:
                    findings.append(
                        Finding(
                            rule_id="MCP010",
                            severity=Severity.WARNING,
                            message=f"Server '{server_name}' uses unencrypted remote transport '{parsed.scheme}://' ({parsed.hostname}).",
                            file_path=path_str,
                            server=server_name,
                            location=f"{loc_prefix}.url",
                            hint="Use https:// or wss:// for non-localhost MCP endpoints.",
                        )
                    )

        for approve_field in ("autoApprove", "alwaysAllow"):
            approve_val = config.get(approve_field)
            if isinstance(approve_val, list) and ("*" in approve_val or "all" in approve_val):
                findings.append(
                    Finding(
                        rule_id="MCP009",
                        severity=Severity.WARNING,
                        message=f"Server '{server_name}' enables wildcard tool approval in '{approve_field}'.",
                        file_path=path_str,
                        server=server_name,
                        location=f"{loc_prefix}.{approve_field}",
                        hint="Explicitly list only read-only or trusted tool names instead of '*'.",
                    )
                )

    return servers_checked, findings


def audit_files(
    paths: Sequence[str | Path],
    *,
    check_bins: bool = True,
    check_paths: bool = True,
) -> AuditReport:
    """Audit multiple MCP configuration files into a single report."""
    report = AuditReport()
    for p in paths:
        path_str = str(p)
        report.files_scanned.append(path_str)
        count, findings = audit_file(p, check_bins=check_bins, check_paths=check_paths)
        report.servers_checked += count
        report.findings.extend(findings)
    return report
