# Changelog

All notable changes to **mcpvigil** will be documented in this file.

## [0.1.0] - 2026-12-14
### Added
- Initial release of `mcpvigil` with zero third-party runtime dependencies.
- Multi-client schema support (`mcpServers`, VS Code `servers`, Zed `context_servers`).
- Rules `MCP001`–`MCP011` covering JSON syntax, duplicate/case-colliding keys, missing transports, executable PATH checks, missing local script paths, hardcoded secret detection with safe masking, wildcard auto-approval warnings, unencrypted remote URLs, and placeholder env values.
- `mcpvigil discover` for Windows, macOS, and Linux MCP client config detection.
- `mcpvigil diff` for secret-safe cross-client structural drift comparison.
- `mcpvigil init-example` for generating a clean template config.
- Output formats: `text`, `json`, `markdown`, and `sarif` (SARIF 2.1.0).
