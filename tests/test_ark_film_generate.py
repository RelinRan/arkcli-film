import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ark_film_generate.py"
SPEC = importlib.util.spec_from_file_location("ark_film_generate", SCRIPT)
film = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(film)


class MarkdownLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "shot.md"
        self.path.write_text(
            "# Shot\n\n## Current prompt\n\nOriginal prompt\n\n## Ark generation records\n",
            encoding="utf-8",
        )

    def entry(self):
        return {
            "record_id": "12345678-1234-1234-1234-123456789abc",
            "generation_number": "1",
            "request": {"prompt": "中文 | 台词\n第二行 `code` & <tag>"},
            "response": {"output": "你好 | world"},
            "status": "submitted",
        }

    def test_multiline_json_renders_in_html_and_round_trips(self):
        entry = self.entry()
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
            content = self.path.read_text(encoding="utf-8")
            self.assertIn("<table>", content)
            self.assertIn("中文 | 台词", content)
            self.assertIn("&lt;tag&gt;", content)
            self.assertEqual(content.count("<!-- ARKCLI_GENERATION:"), 2)
            ledger._parse()
            stored = ledger.entries[entry["record_id"]]["entry"]
            self.assertEqual(stored["request"]["prompt"], entry["request"]["prompt"])

    def test_status_update_preserves_prompt_edits_made_during_polling(self):
        entry = self.entry()
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
            content = self.path.read_text(encoding="utf-8")
            self.path.write_text(content.replace("Original prompt", "User's revised prompt"), encoding="utf-8")
            entry["status"] = "completed"
            ledger.save(entry)
            content = self.path.read_text(encoding="utf-8")
            self.assertIn("User's revised prompt", content)
            self.assertNotIn("Original prompt", content)
            self.assertEqual(content.count("<!-- ARKCLI_GENERATION:"), 2)

    def test_atomic_write_preserves_utf8_without_bom(self):
        target = Path(self.temp.name) / "资产.md"
        film.atomic_write(target, "# 角色资产\n描述：林云舟\n")
        raw = target.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(raw.decode("utf-8"), "# 角色资产\n描述：林云舟\n")


if __name__ == "__main__":
    unittest.main()
