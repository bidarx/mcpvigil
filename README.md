<p align="center">
  <img src="assets/logo.svg" alt="mcpvigil logo" width="96" height="96">
</p>

# mcpvigil

> Zero-dependency MCP configuration auditor (JSON & TOML), secret scanner, safe fixer, and cross-client diff CLI.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Dependencies: None](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#installation)

<p align="center">
  <img src="assets/demo.gif" alt="mcpvigil terminal demo" width="760">
</p>

**Product Site:** https://bidarx.github.io/mcpvigil/

**mcpvigil** audits, discovers, diffs, backs up, and safely fixes Model Context Protocol (MCP) configurations across **OpenAI Codex CLI, Google Antigravity, Claude Desktop, Cursor, VS Code, Windsurf, Claude Code, and Zed**—100% locally with **zero external runtime dependencies**.

> **Safety First:** `mcpvigil` never executes your MCP servers and never modifies any configuration file unless you explicitly pass `mcpvigil fix --apply` (which always creates a timestamped backup first).

---

## Supported Clients & Formats

| Client | Format | Global / User Path | Project Path |
|---|---|---|---|
| **OpenAI Codex CLI** | TOML (`[mcp_servers]`) | `~/.codex/config.toml` | `.codex/config.toml` |
| **Google Antigravity** | JSON (`mcpServers`) | `~/.gemini/config/mcp_config.json` | `.agents/mcp_config.json` |
| **Claude Desktop** | JSON (`mcpServers`) | OS AppData / Application Support / `~/.config/claude` | — |
| **Cursor** | JSON (`mcpServers`) | `~/.cursor/mcp.json` | `.cursor/mcp.json` |
| **VS Code** | JSON (`servers` / `mcpServers`) | OS User `mcp.json` | `.vscode/mcp.json` |
| **Windsurf** | JSON (`mcpServers`) | `~/.codeium/windsurf/mcp_config.json` | — |
| **Claude Code** | JSON (`mcpServers`) | `~/.claude.json` | `.mcp.json` |
| **Zed** | JSON (`context_servers`) | OS Zed `settings.json` | — |

---

## Quick Start

### Installation
```bash
pip install .
# or with pipx / uvx once published to PyPI:
# pipx install mcpvigil
# uvx mcpvigil check --discover
```

### Audit all local MCP configs (read-only)
```bash
mcpvigil check --discover
```

### Generate a dark-mode HTML report or SARIF for GitHub Actions
```bash
mcpvigil check ~/.codex/config.toml .vscode/mcp.json --format html -o mcp-report.html
mcpvigil check .mcp.json --format sarif --no-check-bins -o mcpvigil.sarif
```

### Preview safe security fixes (dry-run by default) and apply with automatic backup
```bash
mcpvigil fix ./mcp.json                  # dry-run + masked diff preview (no changes written)
mcpvigil fix ./mcp.json --apply          # creates timestamped .bak then applies safe fixes
```

### Compare two clients (even JSON vs TOML!) without exposing secrets
```bash
mcpvigil diff ~/.codex/config.toml ~/.cursor/mcp.json
```

---

## CI exit codes

`mcpvigil check` returns `0` when the selected severity threshold is not exceeded, `1` when findings meet that threshold, and `2` when no configuration is available or the report cannot be written. The default `--fail-on error` fails on errors only; use `--fail-on warning` to also fail on warnings, or `--fail-on none` for report-only checks. `mcpvigil diff` returns `1` when configuration drift is detected and `0` when there is no drift.

## Audit Rules

| Rule | Severity | Description |
|---|---|---|
| `MCP001` | ERROR | Missing file, unreadable file, or invalid JSON/TOML syntax |
| `MCP002` | ERROR | Missing or invalid server container (`mcpServers`, `mcp_servers`, `servers`, `context_servers`) |
| `MCP003` | ERROR | Exact or case-colliding duplicate keys in JSON |
| `MCP004` | ERROR/WARN | Missing or conflicting transport (`command` vs `url`/`serverUrl`) |
| `MCP005` | ERROR | Invalid `args`, `env`, or `headers`/`http_headers` types |
| `MCP006` | WARNING | Command executable not found on `PATH` or disk (skipped for disabled servers) |
| `MCP007` | WARNING | Referenced local script/file path in `args` does not exist |
| `MCP008` | ERROR | Hardcoded secret/API key detected in `env`, `headers`, or `args` (masked in all output) |
| `MCP009` | WARNING | Wildcard tool auto-approval (`autoApprove: ["*"]` / `alwaysAllow: ["*"]`) |
| `MCP010` | WARNING | Unencrypted non-localhost `http://` or `ws://` remote endpoint |
| `MCP011` | INFO | Empty or placeholder environment variable value |
| `MCP012` | INFO | Server explicitly marked disabled (`enabled = false` / `disabled: true`) |

---

## Comparison With Related Tools

| Capability | `mcpvigil` | Schema-only JSON linters | Live MCP CLI clients (`mcpc`, etc.) |
|---|---|---|---|
| Runtime dependencies | Zero (Python 3.10+ stdlib) | Usually Node.js or Python deps | Node.js / Go runtime |
| JSON + Codex TOML support | Yes | JSON only | Varies |
| Runs MCP servers during audit | No (static, safe by default) | No | Yes (live RPC testing) |
| Secret-safe cross-client diff | Yes (JSON & TOML) | No | No |
| Dry-run fix + automatic backup | Yes (JSON) | No | No |
| HTML + SARIF 2.1.0 reports | Yes | Sometimes SARIF | No |

---

## FAQ & Troubleshooting

- **Does `mcpvigil` start my MCP servers?** No. All checks are purely static and read-only.
- **Will `mcpvigil fix` overwrite my config without backup?** No. `mcpvigil fix` runs in **dry-run mode by default** and only writes when `--apply` is explicitly provided, always creating a `.mcpvigil.<timestamp>.bak` backup first.
- **Why does `MCP006` warn in GitHub Actions?** CI runners may not have local tools like `npx` or `uvx` installed; pass `--no-check-bins` in CI.

## Sharing audit results safely

Before attaching HTML, SARIF, or terminal output to a public issue, review it for local usernames, filesystem paths, server names, and internal endpoint URLs. Secret masking is not a substitute for reviewing the entire report. Share a minimal configuration with dummy credentials when reporting a bug; never upload your original configuration or backup files.

## Known Limitations
- Automated `mcpvigil fix` currently rewrites JSON configs only; TOML files (e.g., Codex `config.toml`) are audited and diffed read-only to preserve user TOML comments and formatting.
- Static analysis cannot verify whether a remote HTTPS MCP server is currently online or whether a referenced environment variable is exported in your shell.

## Roadmap
- Optional TOML comment-preserving fixer.
- `.mcpvigil.toml` per-repo rule suppression and custom secret allowlists.
- Official GitHub Action wrapper for PR annotations.

## License

MIT License — see [LICENSE](LICENSE).
