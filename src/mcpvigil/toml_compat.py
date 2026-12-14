"""Zero-dependency TOML loader: uses stdlib tomllib on Python 3.11+ with a Python 3.10 fallback."""

from __future__ import annotations

import ast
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


def _parse_value(raw: str) -> Any:
    val = raw.strip()
    if not val:
        raise TomlParseError("Empty TOML value.")
    if val == "true":
        return True
    if val == "false":
        return False
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        try:
            return ast.literal_eval(val)
        except (SyntaxError, ValueError) as exc:
            raise TomlParseError(f"Invalid string literal: {val}") from exc
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_value(item) for item in _split_top_level(inner)]
    if val.startswith("{") and val.endswith("}"):
        inner = val[1:-1].strip()
        if not inner:
            return {}
        table: dict[str, Any] = {}
        for item in _split_top_level(inner):
            if "=" not in item:
                raise TomlParseError(f"Invalid inline table entry: {item}")
            k_raw, v_raw = item.split("=", 1)
            key = _unquote_key(k_raw.strip())
            table[key] = _parse_value(v_raw)
        return table
    if re.fullmatch(r"[+-]?\d+", val):
        return int(val)
    if re.fullmatch(r"[+-]?\d+\.\d+", val):
        return float(val)
    raise TomlParseError(f"Unsupported TOML value: {val}")


def _unquote_key(segment: str) -> str:
    s = segment.strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return str(ast.literal_eval(s))
    return s


def _split_dotted_key(header: str) -> list[str]:
    return [_unquote_key(p) for p in _split_top_level(header, sep=".")]


def _parse_toml_fallback(text: str) -> dict[str, Any]:
    root: dict[str, Any] = {}
    current = root
    lines = text.splitlines()
    idx = 0
    while idx < len(lines):
        line = _strip_comment(lines[idx]).strip()
        idx += 1
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and not line.startswith("[["):
            path = _split_dotted_key(line[1:-1].strip())
            if not path:
                raise TomlParseError(f"Empty table header on line {idx}")
            node = root
            for seg in path:
                existing = node.get(seg)
                if existing is None:
                    node[seg] = {}
                elif not isinstance(existing, dict):
                    raise TomlParseError(f"Table conflict on '{seg}' at line {idx}")
                node = node[seg]
            current = node
            continue
        if "=" not in line:
            raise TomlParseError(f"Expected key = value on line {idx}: {line}")
        k_raw, v_raw = line.split("=", 1)
        val_buf = v_raw.strip()
        # Handle simple multi-line arrays
        while val_buf.startswith("[") and not val_buf.endswith("]") and idx < len(lines):
            val_buf += " " + _strip_comment(lines[idx]).strip()
            idx += 1
        key_parts = _split_dotted_key(k_raw.strip())
        target = current
        for seg in key_parts[:-1]:
            target = target.setdefault(seg, {})
        target[key_parts[-1]] = _parse_value(val_buf)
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
