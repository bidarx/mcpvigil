"""Comprehensive unit and CLI tests for mcpvigil."""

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
from mcpvigil.formatters import (
    format_report_json,
    format_report_markdown,
    format_report_sarif,
    format_report_text,
)
from mcpvigil.models import Severity
from mcpvigil.secrets import detect_secret, mask_secret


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


class TestAuditor(unittest.TestCase):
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
        self.assertEqual(count, 1)
        self.assertEqual(findings, [])

    def test_invalid_json_syntax(self) -> None:
        cfg = self._write("bad.json", '{"mcpServers": {"a": },}')
        _, findings = audit_file(cfg)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].rule_id, "MCP001")
        self.assertEqual(findings[0].severity, Severity.ERROR)

    def test_case_colliding_duplicates(self) -> None:
        raw = '{"mcpServers": {"GitHub": {"url": "https://a.test"}, "github": {"url": "https://b.test"}}}'
        cfg = self._write("dup.json", raw)
        _, findings = audit_file(cfg)
        rules = {f.rule_id for f in findings}
        self.assertIn("MCP003", rules)

    def test_missing_bin_missing_path_secret_wildcard_http(self) -> None:
        cfg = self._write(
            "risky.json",
            json.dumps(
                {
                    "mcpServers": {
                        "broken": {
                            "command": "nonexistent_binary_xyz_9999",
                            "args": ["./missing_server.py"],
                            "env": {
                                "OPENAI_API_KEY": "sk-proj-abcdefghijklmnopqrstuvwxyz123456",
                                "EMPTY_KEY": "",
                            },
                            "autoApprove": ["*"],
                        },
                        "remote": {
                            "url": "http://example.com/mcp",
                            "headers": {
                                "Authorization": "Bearer abcdefghijklmnopqrstuvwxyz0123456789"
                            },
                        },
                    }
                }
            ),
        )
        count, findings = audit_file(cfg)
        self.assertEqual(count, 2)
        rule_ids = {f.rule_id for f in findings}
        self.assertTrue({"MCP006", "MCP007", "MCP008", "MCP009", "MCP010", "MCP011"}.issubset(rule_ids))

    def test_vscode_and_zed_containers(self) -> None:
        vscode = self._write("vscode.json", json.dumps({"servers": {"s1": {"url": "http://localhost:8080/mcp"}}}))
        zed = self._write(
            "zed.json",
            json.dumps({"context_servers": {"z1": {"command": {"path": sys.executable, "args": []}}}}),
        )
        c1, f1 = audit_file(vscode)
        c2, f2 = audit_file(zed)
        self.assertEqual((c1, f1), (1, []))
        self.assertEqual((c2, f2), (1, []))


class TestDiffAndCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_diff_detects_drift_without_leaking_values(self) -> None:
        a = self.root / "a.json"
        b = self.root / "b.json"
        a.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "shared": {"command": "npx", "args": ["a"], "env": {"TOKEN": "secret-a"}},
                        "onlyA": {"url": "https://a.example/mcp"},
                    }
                }
            ),
            encoding="utf-8",
        )
        b.write_text(
            json.dumps(
                {
                    "servers": {
                        "shared": {"command": "npx", "args": ["b"], "env": {"TOKEN": "secret-b"}},
                        "onlyB": {"url": "https://b.example/mcp"},
                    }
                }
            ),
            encoding="utf-8",
        )
        d = diff_configs(a, b)
        self.assertTrue(d.has_drift)
        self.assertEqual(d.only_in_a, ["onlyA"])
        self.assertEqual(d.only_in_b, ["onlyB"])
        self.assertEqual(len(d.modified), 1)
        serialized = json.dumps(d.to_dict())
        self.assertNotIn("secret-a", serialized)
        self.assertNotIn("secret-b", serialized)

    def test_formatters_and_cli_exit_codes(self) -> None:
        ok = self.root / "ok.json"
        ok.write_text(
            json.dumps({"mcpServers": {"s": {"url": "https://mcp.example.com"}}}),
            encoding="utf-8",
        )
        report = audit_files([ok])
        self.assertIn("PASS", format_report_text(report))
        self.assertEqual(json.loads(format_report_json(report))["summary"]["total"], 0)
        self.assertIn("## mcpvigil Audit Report", format_report_markdown(report))
        sarif = json.loads(format_report_sarif(report))
        self.assertEqual(sarif["version"], "2.1.0")

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["check", str(ok), "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())["servers_checked"], 1)

        out_example = self.root / "example.json"
        with redirect_stdout(io.StringIO()):
            code_init = main(["init-example", str(out_example)])
        self.assertEqual(code_init, 0)
        self.assertTrue(out_example.is_file())


if __name__ == "__main__":
    unittest.main()
