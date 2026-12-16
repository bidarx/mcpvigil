# Changelog

All notable changes to **mcpvigil** will be documented in this file.

## [0.2.1] - 2026-12-16
### Fixed
- Fixed Python 3.10 TOML fallback literal string parsing for Windows paths and added [[array_of_tables]] support.
- Handled UnicodeDecodeError cleanly on binary/corrupt files (MCP001).
- Made mcpvigil fix --apply atomic (os.replace) with collision-free backup naming, Zed command.env support, and ws:// -> wss:// upgrades.
- Configured uff, mypy --strict, and optional [dev] dependencies (zero runtime dependencies preserved).

## [0.2.0] - 2026-12-14
### Added
- **OpenAI Codex CLI TOML support** (`~/.codex/config.toml`, `.codex/config.toml`, `[mcp_servers.<name>]`, `http_headers`, `enabled = false`) with zero-dependency Python 3.10–3.12 compatibility.
- **Google Antigravity discovery & validation** (`~/.gemini/config/mcp_config.json`, legacy path, `.agents/mcp_config.json`, `serverUrl`).
- **Safe Config Fixer (`mcpvigil fix`)** with **dry-run by default**, secret-masked unified diff preview, and automatic timestamped backup before `--apply`.
- **`mcpvigil backup`** command for one-shot timestamped config backups.
- **Dark-mode HTML audit report** (`--format html`, `-o report.html`).
- Cross-format **JSON ↔ TOML diffing** (`mcpvigil diff`).
- Project SVG logo (`assets/logo.svg`), expanded README (comparison table, FAQ, troubleshooting, roadmap, known limitations), and upgraded CI with package build validation.

## [0.1.0] - 2026-12-14
### Added
- Initial release of `mcpvigil` with zero third-party runtime dependencies.
- Multi-client JSON auditing (`MCP001`–`MCP011`), `discover`, `diff`, `init-example`, and `text`/`json`/`markdown`/`sarif` outputs.
