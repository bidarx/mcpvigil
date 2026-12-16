"""Zero-dependency TOML loader: uses stdlib tomllib on Python 3.11+ with a Python 3.10 fallback."""

from __future__ import annotations

import json
import re
from typing import Any

try:
    import tomllib as _tomllib  # type: ignore[import-not-found]
except ImportError:  # Python 3.10
    _tomllib = None


class TomlParseError(ValueError):
    """Raised when a TOML document cannot be parsed."""


def _strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:idx]
    return line


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth_sq = 0
    depth_br = 0
    in_single = False
    in_double = False
    escaped = False
    for ch in text:
        if escaped:
            cur.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            cur.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            cur.append(ch)
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            cur.append(ch)
            continue
        if not in_single and not in_double:
            if ch == "[":
                depth_sq += 1
            elif ch == "]":
                depth_sq -= 1
            elif ch == "{":
                depth_br += 1
            elif ch == "}":
                depth_br -= 1
            elif ch == sep and depth_sq == 0 and depth_br == 0:
                parts.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_basic_string(val: str) -> str:
    """Parse a TOML basic string ("...") using JSON string unescaping."""
    try:
        decoded = json.loads(val)
    except json.JSONDecodeError as exc:
        raise TomlParseError(f"Invalid basic string literal: {val}") from exc
    if not isinstance(decoded, str):
        raise TomlParseError(f"Expected string literal: {val}")
    return decoded


def _parse_value(raw: str) -> Any:
    val = raw.strip()
    if not val:
        raise TomlParseError("Empty TOML value.")
    if val == "true":
        return True
    if val == "false":
        return False
    # TOML literal string ('...'): backslashes are literal characters (critical for Windows paths)
    if len(val) >= 2 and val.startswith("'") and val.endswith("'") and not val.startswith("'''"):
        return val[1:-1]
    # TOML basic string ("...")
    if len(val) >= 2 and val.startswith('"') and val.endswith('"') and not val.startswith('"""'):
        return _parse_basic_string(val)
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_value(item) for item in _split_top_level(inner) if item]
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        table: dict[str, Any] = {}
        for item in _split_top_level(inner):
            if not item:
                continue
            if "=" not in item:
                raise TomlParseError(f"Invalid inline table entry: {item}")
            k_raw, v_raw = item.split("=", 1)
            key = _unquote_key(k_raw.strip())
            table[key] = _parse_value(v_raw)
        return table
    num_clean = val.replace("_", "")
    if re.fullmatch(r"[+-]?\d+", num_clean):
        return int(num_clean)
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", num_clean):
        return float(num_clean)
    raise TomlParseError(f"Unsupported TOML value: {val}")


def _unquote_key(segment: str) -> str:
    s = segment.strip()
    if len(s) >= 2 and s.startswith("'") and s.endswith("'"):
        return s[1:-1]
    if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
        return _parse_basic_string(s)
    return s


def _split_dotted_key(header: str) -> list[str]:
    return [_unquote_key(p) for p in _split_top_level(header, sep=".")]


def _parse_toml_fallback(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    current: dict[str, Any] = root
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = _strip_comment(lines[idx]).strip()
        idx += 1
        if not line:
            continue
        # Array of tables: [[section]]
        if line.startswith("[[") and line.endswith("]]"):
            path = _split_dotted_key(line[2:-2].strip())
            if not path:
                raise TomlParseError(f"Empty array-of-tables header on line {idx}")
            node = root
            for seg in path[:-1]:
                existing = node.get(seg)
                if existing is None:
                    node[seg] = {}
                    existing = node[seg]
                elif isinstance(existing, list) and existing and isinstance(existing[-1], dict):
                    existing = existing[-1]
                elif not isinstance(existing, dict):
                    raise TomlParseError(f"Table conflict on '{seg}' at line {idx}")
                node = existing
            arr = node.setdefault(path[-1], [])
            if not isinstance(arr, list):
                raise TomlParseError(f"Array-of-tables conflict on '{path[-1]}' at line {idx}")
            new_tbl: dict[str, Any] = {}
            arr.append(new_tbl)
            current = new_tbl
            continue
        # Standard table: [section.sub]
        if line.startswith("[") and line.endswith("]"):
            path = _split_dotted_key(line[1:-1].strip())
            if not path:
                raise TomlParseError(f"Empty table header on line {idx}")
            node = root
            for seg in path:
                existing = node.get(seg)
                if existing is None:
                    node[seg] = {}
                    existing = node[seg]
                elif isinstance(existing, list) and existing and isinstance(existing[-1], dict):
                    existing = existing[-1]
                elif not isinstance(existing, dict):
                    raise TomlParseError(f"Table conflict on '{seg}' at line {idx}")
                node = existing
            current = node
            continue
        if "=" not in line:
            raise TomlParseError(f"Expected key = value on line {idx}: {line}")
        k_raw, v_raw = line.split("=", 1)
        val_buf = v_raw.strip()
        # Handle multi-line arrays or inline tables
        while (
            (val_buf.startswith("[") and not val_buf.endswith("]"))
            or (val_buf.startswith("{") and not val_buf.endswith("}"))
        ) and idx < len(lines):
            val_buf += " " + _strip_comment(lines[idx]).strip()
            idx += 1
        key_parts = _split_dotted_key(k_raw.strip())
        target = current
        for seg in key_parts[:-1]:
            nxt = target.setdefault(seg, {})
            if not isinstance(nxt, dict):
                raise TomlParseError(f"Key conflict on '{seg}' at line {idx}")
            target = nxt
        leaf = key_parts[-1]
        if leaf in target:
            raise TomlParseError(f"Duplicate key '{leaf}' at line {idx}")
        target[leaf] = _parse_value(val_buf)
    return root


def loads_toml(text: str) -> dict[str, Any]:
    """Parse a TOML string into a Python dictionary."""
    if _tomllib is not None:
        try:
            data = _tomllib.loads(text)
            if not isinstance(data, dict):
                raise TomlParseError("TOML root must be a table.")
            return data
        except Exception as exc:
            raise TomlParseError(str(exc)) from exc
    return _parse_toml_fallback(text)
