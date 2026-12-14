# mcpvigil

> Zero-dependency MCP configuration auditor, secret scanner, and cross-client diff CLI.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Dependencies: None](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#installation)

Developers increasingly maintain separate Model Context Protocol (MCP) JSON configurations across **Claude Desktop, Cursor, Windsurf, VS Code, Claude Code, and Zed**. Silent JSON mistakes, missing executables on `PATH`, broken script paths, wildcard tool auto-approvals, and accidentally hardcoded API keys break workflows or leak credentials.

**mcpvigil** audits, discovers, and diffs MCP configurations completely locally with **zero external runtime dependencies**.

## Features

- **Multi-Client Support**: Understands `mcpServers` (Claude/Cursor/Windsurf/Cline), `servers` (VS Code), and `context_servers` (Zed).
- **11 Actionable Audit Rules (`MCP001`–`MCP011`)**:
  - JSON syntax & root object validation (`MCP001`)
  - Recognized server container checks (`MCP002`)
  - Exact and case-colliding duplicate key detection (`MCP003`)
  - Transport validation (`command` vs `url`/`serverUrl`) (`MCP004`)
  - `args`, `env`, and `headers` type checks (`MCP005`)
  - Executable availability on `PATH` / disk (`MCP006`)
  - Local script/file path verification in `args` (`MCP007`)
  - Hardcoded secret & API key scanner with automatic masking (`MCP008`)
  - Wildcard auto-approval warnings (`autoApprove: ["*"]`) (`MCP009`)
  - Unencrypted remote `http://` / `ws://` endpoint warnings (`MCP010`)
  - Empty or placeholder environment variable notices (`MCP011`)
- **Cross-Client Diff (`mcpvigil diff`)**: Compare two client configs for structural drift without ever printing secret values.
- **Auto-Discovery (`mcpvigil discover`)**: Locate local MCP config files across Windows, macOS, and Linux.
- **CI-Ready Outputs**: Export as `text`, `json`, `markdown`, or `sarif` (SARIF 2.1.0 for GitHub Code Scanning).

## Installation

Requires Python 3.10 or newer. No third-party packages required.

```bash
pip install .
```

Or run directly without installing:

```bash
PYTHONPATH=src python -m mcpvigil --help
```

## Quick Start

### Audit specific MCP config files
```bash
mcpvigil check ./mcp.json .vscode/mcp.json
```

### Auto-discover and audit all local client configs
```bash
mcpvigil check --discover
```

### Example Output
```text
mcpvigil v0.1.0 — scanned 1 file(s), 2 server(s)
--------------------------------------------------------------------
WARNING MCP006  mcp.json [mcpServers.broken.command]
        Executable 'nonexistent_binary' for server 'broken' was not found on PATH or disk.
        Hint: Verify the executable is installed or provide an absolute path.
ERROR   MCP008  mcp.json [mcpServers.broken.env.OPENAI_API_KEY]
        Hardcoded OpenAI API Key (sk-p...3456) in env 'OPENAI_API_KEY' of server 'broken'.
        Hint: Use an environment variable reference like ${OPENAI_API_KEY} instead of a literal secret.
WARNING MCP009  mcp.json [mcpServers.broken.autoApprove]
        Server 'broken' enables wildcard tool approval in 'autoApprove'.
        Hint: Explicitly list only read-only or trusted tool names instead of '*'.
--------------------------------------------------------------------
Summary: 1 error(s), 2 warning(s), 0 info
```

### Compare two client configs for drift
```bash
mcpvigil diff ~/.cursor/mcp.json .vscode/mcp.json
```

### Generate SARIF for GitHub Actions
```bash
mcpvigil check .mcp.json --format sarif --no-check-bins > mcpvigil.sarif
```

### Create a secret-safe starter config
```bash
mcpvigil init-example mcp.example.json
```

## Development & Testing

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License

MIT License — see [LICENSE](LICENSE).
