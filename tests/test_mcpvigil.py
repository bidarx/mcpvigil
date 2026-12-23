"""Comprehensive unit and CLI tests for mcpvigil v0.2.0."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from mcpvigil.auditor import audit_file, audit_files
from mcpvigil.cli import main
from mcpvigil.diff import diff_configs
from mcpvigil.discovery import candidate_config_paths
from mcpvigil.fixer import create_backup, plan_and_apply_fixes
from mcpvigil.formatters import (
    format_report_html,
    format_report_json,
    format_report_markdown,
    format_report_sarif,
    format_report_text,
)
from mcpvigil.models import Severity
from mcpvigil.secrets import detect_secret, mask_secret
from mcpvigil.toml_compat import loads_toml


class TestSecrets(unittest.TestCase):
    def test_detects_openai_and_github_tokens(self) -> None:
        m1 = detect_secret("sk-proj-1234567890abcdefghijklmno")
        self.assertIsNotNone(m1)
        assert m1 is not None
        self.assertEqual(m1.kind, "OpenAI API Key")
        self.assertNotIn("1234567890", m1.masked_value)

        m2 = detect_secret("ghp_1234567890abcdefghijklmnopqrstuvwxyz")
        self.assertIsNotNone(m2)
        assert m2 is not None
        self.assertEqual(m2.kind, "GitHub Token")

    def test_ignores_env_references_and_placeholders(self) -> None:
        self.assertIsNone(detect_secret("${OPENAI_API_KEY}", key_name="OPENAI_API_KEY"))
        self.assertIsNone(detect_secret("YOUR_API_KEY", key_name="API_KEY"))
        self.assertEqual(mask_secret("short"), "****")


class TestTomlAndClients(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_codex_toml_parsing_and_audit(self) -> None:
        toml_text = (
            "# Codex MCP config\n"
            "[mcp_servers.openaiDeveloperDocs]\n"
            'url = "https://developers.openai.com/mcp"\n'
            "enabled = true\n\n"
            "[mcp_servers.remoteSecret]\n"
            'url = "http://remote.example.com/mcp"\n'
            'http_headers = { Authorization = "Bearer abcdefghijklmnopqrstuvwxyz0123456789" }\n\n'
            "[mcp_servers.disabledTool]\n"
            'command = "nonexistent_tool_disabled"\n'
            "enabled = false\n"
        )
        parsed = loads_toml(toml_text)
        self.assertIn("mcp_servers", parsed)
        cfg = self.root / "config.toml"
        cfg.write_text(toml_text, encoding="utf-8")

        count, findings = audit_file(cfg)
        self.assertEqual(count, 3)
        rules = {f.rule_id for f in findings}
        self.assertIn("MCP008", rules)  # Bearer token in http_headers
        self.assertIn("MCP010", rules)  # http:// remote URL
        self.assertIn("MCP012", rules)  # disabled server info
        self.assertNotIn("MCP006", rules)  # disabled server should not warn on missing bin

    def test_antigravity_server_url_and_discovery_paths(self) -> None:
        cfg = self.root / "mcp_config.json"
        cfg.write_text(
            json.dumps({"mcpServers": {"ag": {"serverUrl": "https://example.com/mcp"}}}),
            encoding="utf-8",
        )
        count, findings = audit_file(cfg)
        self.assertEqual((count, findings), (1, []))

        clients = {c for c, _, _ in candidate_config_paths(self.root)}
        self.assertIn("OpenAI Codex (Global)", clients)
        self.assertIn("Project Codex", clients)
        self.assertIn("Antigravity (Global)", clients)
        self.assertIn("Project Antigravity", clients)
        self.assertIn("Claude Desktop", clients)
        self.assertIn("Cursor (Global)", clients)
        self.assertIn("VS Code (User)", clients)


class TestAuditorAndFixer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write(self, name: str, content: str) -> Path:
        p = self.root / name
        p.write_text(content, encoding="utf-8")
        return p

    def test_valid_config_passes(self) -> None:
        script = self._write("server.py", "print('ok')\n")
        cfg = self._write(
            "mcp.json",
            json.dumps(
                {
                    "mcpServers": {
                        "local_py": {
                            "command": sys.executable,
                            "args": [str(script)],
                            "env": {"API_KEY": "${API_KEY}"},
                        }
                    }
                }
            ),
        )
        count, findings = audit_file(cfg)
        self.assertEqual((count, findings), (1, []))

    def test_invalid_json_and_duplicates(self) -> None:
        bad = self._write("bad.json", '{"mcpServers": {"a": },}')
        _, f_bad = audit_file(bad)
        self.assertEqual(f_bad[0].rule_id, "MCP001")
        self.assertEqual(f_bad[0].severity, Severity.ERROR)

        dup = self._write("dup.json", '{"mcpServers": {"GitHub": {"url": "https://a.test"}, "github": {"url": "https://b.test"}}}')
        _, f_dup = audit_file(dup)
        self.assertIn("MCP003", {f.rule_id for f in f_dup})

    def test_dry_run_fix_does_not_modify_and_apply_creates_backup(self) -> None:
        secret = "sk-proj-abcdefghijklmnopqrstuvwxyz123456"
        cfg = self._write(
            "risky.json",
            json.dumps(
                {
                    "mcpServers": {
                        "srv": {
                            "url": "http://api.example.com/mcp",
                            "env": {"OPENAI_API_KEY": secret},
                            "autoApprove": ["*", "read_file"],
                        }
                    }
                }
            ),
        )
        before_raw = cfg.read_text(encoding="utf-8")

        dry = plan_and_apply_fixes(cfg, apply=False)
        self.assertTrue(dry.dry_run)
        self.assertFalse(dry.applied)
        self.assertEqual(len(dry.actions), 3)
        self.assertNotIn(secret, dry.diff_preview)
        self.assertEqual(cfg.read_text(encoding="utf-8"), before_raw)

        applied = plan_and_apply_fixes(cfg, apply=True)
        self.assertTrue(applied.applied)
        self.assertIsNotNone(applied.backup_path)
        assert applied.backup_path is not None
        self.assertTrue(Path(applied.backup_path).is_file())
        after = json.loads(cfg.read_text(encoding="utf-8"))
        self.assertEqual(after["mcpServers"]["srv"]["env"]["OPENAI_API_KEY"], "${OPENAI_API_KEY}")
        self.assertEqual(after["mcpServers"]["srv"]["autoApprove"], ["read_file"])
        self.assertEqual(after["mcpServers"]["srv"]["url"], "https://api.example.com/mcp")

    def test_fix_diff_masks_unmodified_secrets(self) -> None:
        # A proposed diff must not reveal credentials that the fixer did not
        # change, even when another safe fix causes a preview to be rendered.
        untouched_token = "ghp_abcdefghijklmnopqrstuvwxyz1234567890"
        changed_token = "sk-proj-abcdefghijklmnopqrstuvwxyz123456"
        cfg = self._write(
            "mixed.json",
            json.dumps(
                {
                    "mcpServers": {
                        "srv": {
                            "url": "http://api.example.com/mcp",
                            "env": {"OPENAI_API_KEY": changed_token},
                            "args": ["--token", untouched_token],
                        }
                    }
                }
            ),
        )
        before = cfg.read_text(encoding="utf-8")
        preview = plan_and_apply_fixes(cfg, apply=False)

        self.assertTrue(preview.actions)
        self.assertNotIn(untouched_token, preview.diff_preview)
        self.assertNotIn(changed_token, preview.diff_preview)
        self.assertIn("<REDACTED:", preview.diff_preview)
        self.assertEqual(cfg.read_text(encoding="utf-8"), before)

    def test_backup_command_and_html_report(self) -> None:
        cfg = self._write(
            "ok.json",
            json.dumps({"mcpServers": {"s": {"url": "https://mcp.example.com"}}}),
        )
        bak = create_backup(cfg)
        self.assertTrue(bak.is_file())

        report = audit_files([cfg])
        html_out = format_report_html(report)
        self.assertIn("<!DOCTYPE html>", html_out)
        self.assertIn("mcpvigil Audit Report", html_out)
        self.assertIn("PASS", format_report_text(report))
        self.assertEqual(json.loads(format_report_json(report))["summary"]["total"], 0)
        self.assertIn("## mcpvigil Audit Report", format_report_markdown(report))
        self.assertEqual(json.loads(format_report_sarif(report))["version"], "2.1.0")

    def test_diff_json_vs_toml_and_cli(self) -> None:
        j = self._write("a.json", json.dumps({"mcpServers": {"docs": {"url": "https://developers.openai.com/mcp"}}}))
        t = self._write("b.toml", '[mcp_servers.docs]\nurl = "https://developers.openai.com/mcp"\n')
        d = diff_configs(j, t)
        self.assertFalse(d.has_drift)
        self.assertEqual(d.identical, ["docs"])

        out_html = self.root / "report.html"
        with redirect_stdout(io.StringIO()):
            code = main(["check", str(t), "--format", "html", "-o", str(out_html)])
        self.assertEqual(code, 0)
        self.assertTrue(out_html.is_file())

    def test_edge_cases_binary_empty_toml_windows_paths_and_backup_collision(self) -> None:
        # 1. Corrupt binary bytes should return MCP001, never crash with UnicodeDecodeError
        corrupt = self.root / "corrupt.json"
        corrupt.write_bytes(b"\xff\xfe\x00\x80\x81invalid")
        _, f_corrupt = audit_file(corrupt)
        self.assertEqual(f_corrupt[0].rule_id, "MCP001")

        # 2. Empty file should return MCP001 cleanly
        empty = self.root / "empty.json"
        empty.write_text("", encoding="utf-8")
        _, f_empty = audit_file(empty)
        self.assertEqual(f_empty[0].rule_id, "MCP001")

        # 3. Empty url string explicitly caught as invalid URL (not silently dropped)
        empty_url = self._write("empty_url.json", json.dumps({"mcpServers": {"s": {"url": ""}}}))
        _, f_url = audit_file(empty_url)
        self.assertIn("invalid or empty 'url'", f_url[0].message)

        # 4. TOML literal Windows path & [[array_of_tables]] (real Codex config.toml structure)
        win_toml = (
            'model = "gpt-5"\n'
            "[[profiles]]\n"
            'name = "default"\n\n'
            "[mcp_servers.winTool]\n"
            "command = 'C:\\Tools\\mcp\\server.exe'\n"
            "args = ['--dir', 'C:\\Users\\dev\\project']\n"
            "enabled = true\n"
        )
        parsed = loads_toml(win_toml)
        self.assertEqual(parsed["mcp_servers"]["winTool"]["command"], r"C:\Tools\mcp\server.exe")
        self.assertEqual(parsed["profiles"][0]["name"], "default")

        # 5. Back-to-back backups in same second must not overwrite each other
        sample = self._write("sample.json", json.dumps({"mcpServers": {"s": {"url": "ws://remote.example/mcp"}}}))
        b1 = create_backup(sample)
        b2 = create_backup(sample)
        self.assertNotEqual(b1, b2)
        self.assertTrue(b1.is_file() and b2.is_file())

        # 6. Zed nested command.env secret fix + ws:// -> wss:// upgrade
        zed = self._write(
            "zed.json",
            json.dumps(
                {
                    "context_servers": {
                        "z": {
                            "command": {"path": sys.executable, "env": {"API_KEY": "sk-proj-abcdefghijklmnopqrstuvwxyz123456"}},
                            "url": "ws://remote.example.com/ws",
                        }
                    }
                }
            ),
        )
        res = plan_and_apply_fixes(zed, apply=True)
        self.assertEqual(len(res.actions), 2)
        updated = json.loads(zed.read_text(encoding="utf-8"))
        self.assertEqual(updated["context_servers"]["z"]["command"]["env"]["API_KEY"], "${API_KEY}")
        self.assertEqual(updated["context_servers"]["z"]["url"], "wss://remote.example.com/ws")

        # 7. AWS documentation example key must not trigger false positive
        self.assertIsNone(detect_secret("AKIAIOSFODNN7EXAMPLE", key_name="AWS_ACCESS_KEY_ID"))


if __name__ == "__main__":
    unittest.main()
