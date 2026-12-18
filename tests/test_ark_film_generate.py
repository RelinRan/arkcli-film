import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ark_film_generate.py"
SPEC = importlib.util.spec_from_file_location("ark_film_generate", SCRIPT)
film = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(film)


class MarkdownRequestTests(unittest.TestCase):
    def test_extracts_fenced_json_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "P001.md"
            path.write_text(
                "# P001\n\n## 请求 JSON\n\n```json\n{\"model\": \"m\", \"watermark\": false}\n```\n",
                encoding="utf-8",
            )
            body = film.request_from_markdown(path)
            self.assertEqual(body, {"model": "m", "watermark": False})

    def test_missing_block_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "P001.md"
            path.write_text("# P001\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                film.request_from_markdown(path)

    def test_embedded_body_wins_over_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "req.json"
            path.write_text('{"model": "file"}', encoding="utf-8")
            body = film.load_request_body(path, {"model": "embedded"})
            self.assertEqual(body, {"model": "embedded"})
            self.assertEqual(film.load_request_body(path, None), {"model": "file"})

    def test_prefers_block_under_request_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "P001.md"
            path.write_text(
                "# P001\n\n## 示例\n\n```json\n{\"model\": \"example\"}\n```\n\n"
                "## 请求 JSON\n\n```json\n{\"model\": \"real\"}\n```\n",
                encoding="utf-8",
            )
            self.assertEqual(film.request_from_markdown(path), {"model": "real"})

    def test_accepts_indented_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "P001.md"
            path.write_text(
                "# P001\n\n- 请求体:\n\n  ```json\n  {\"model\": \"indented\"}\n  ```\n",
                encoding="utf-8",
            )
            self.assertEqual(film.request_from_markdown(path), {"model": "indented"})


class WatermarkWarningTests(unittest.TestCase):
    def test_missing_watermark_warns(self):
        self.assertIn("watermark", film.watermark_warning({"model": "m", "prompt": "p"}))

    def test_true_watermark_warns(self):
        self.assertIsNotNone(film.watermark_warning({"model": "m", "watermark": True}))

    def test_explicit_false_is_silent(self):
        self.assertIsNone(film.watermark_warning({"model": "m", "watermark": False}))

    def test_non_dict_body_is_silent(self):
        self.assertIsNone(film.watermark_warning(None))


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

    def test_compare_and_swap_refuses_to_clobber_concurrent_edit(self):
        before = b"original"
        self.path.write_bytes(b"user edit")
        with self.assertRaisesRegex(RuntimeError, "Concurrent edit"):
            film.atomic_write(self.path, "runner update", expected_bytes=before)
        self.assertEqual(self.path.read_bytes(), b"user edit")

    def test_legacy_migration_preserves_human_notes(self):
        legacy = '{"status":"submitted","task_id":"task-1","kind":"video"}'
        self.path.write_text(
            "# Shot\n\n## Ark 执行状态\n\n人工备注：保留\n\n"
            + film.STATE_START + "\n```json\n" + legacy + "\n```\n" + film.STATE_END
            + "\n\n## Later section\nKeep this too\n",
            encoding="utf-8",
        )
        with film.MarkdownLedger(self.path) as ledger:
            content = self.path.read_text(encoding="utf-8")
            self.assertIn("人工备注：保留", content)
            self.assertIn("## Later section", content)
            self.assertNotIn(film.STATE_START, content)
            self.assertEqual(len(ledger.entries), 1)
            self.assertEqual(ledger.find_task("task-1")["status"], "submitted")

    def test_legacy_migration_write_failure_keeps_original_file(self):
        legacy = '{"status":"submitted","task_id":"task-1"}'
        original = "# Shot\n" + film.STATE_START + "\n```json\n" + legacy + "\n```\n" + film.STATE_END
        self.path.write_text(original, encoding="utf-8")
        with mock.patch.object(film, "atomic_write", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                with film.MarkdownLedger(self.path):
                    pass
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)

    def test_parser_rejects_crossed_markers_and_duplicate_task_ids(self):
        ledger = film.MarkdownLedger(self.path)
        ledger.text = "<!-- ARKCLI_GENERATION:11111111-1111-1111-1111-111111111111:START --><!-- ARKCLI_GENERATION:22222222-2222-2222-2222-222222222222:START --><!-- ARKCLI_GENERATION:11111111-1111-1111-1111-111111111111:END --><!-- ARKCLI_GENERATION:22222222-2222-2222-2222-222222222222:END -->"
        with self.assertRaisesRegex(RuntimeError, "Nested or mismatched"):
            ledger._parse()
        first, second = self.entry(), self.entry()
        second["record_id"] = "22345678-1234-1234-1234-123456789abc"
        first["task_id"] = second["task_id"] = "same-task"
        ledger.text = ledger._render(first) + "\n" + ledger._render(second)
        with self.assertRaisesRegex(RuntimeError, "Duplicate task ID"):
            ledger._parse()
        malformed = self.entry()
        malformed["saved_files"] = "not-a-list"
        ledger.text = ledger._render(malformed)
        with self.assertRaisesRegex(RuntimeError, "Invalid saved_files"):
            ledger._parse()

    def test_task_exit_codes_report_failures_and_pending_states(self):
        self.assertEqual(film.task_exit_code("completed"), 0)
        for status in ("failed", "cancelled", "download_failed"):
            self.assertEqual(film.task_exit_code(status), 1)
        self.assertEqual(film.task_exit_code("unknown_or_running"), 2)

    def test_completed_output_is_only_trusted_when_recorded_files_exist(self):
        self.assertFalse(film.outputs_exist({"saved_files": []}))
        self.assertFalse(film.outputs_exist({"saved_files": [str(Path(self.temp.name) / "missing.mp4")]}))
        artifact = Path(self.temp.name) / "saved.mp4"
        artifact.write_bytes(b"media")
        self.assertTrue(film.outputs_exist({"saved_files": [str(artifact)]}))

    def test_query_terminal_failure_is_persisted_and_returns_failure(self):
        entry = self.entry()
        entry.update({"task_id": "task-fail", "status": "submitted", "response": {"submit_response": {"id": "task-fail"}}})
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
            with mock.patch.object(film, "invoke", return_value={"status": "failed", "error": "rejected"}):
                result = film.query_task("task-fail", {}, entry, ledger, Path(self.temp.name), Path(self.temp.name) / "shot.json")
            self.assertEqual(result["status"], "failed")
            self.assertEqual(film.task_exit_code(result["status"]), 1)
            self.assertEqual(ledger.find_task("task-fail")["response"]["task_query"]["status"], "failed")

    def test_succeeded_without_download_blocks_new_submission(self):
        entry = self.entry()
        entry.update({"status": "succeeded", "response": {"submit_response": {"id": "task-ok"}}})
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
            self.assertEqual(ledger.latest_active()["status"], "succeeded")

    def test_query_handles_missing_response_object(self):
        entry = self.entry()
        entry.update({"task_id": "task-running", "status": "submitted", "response": None})
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
            with mock.patch.object(film, "invoke", return_value={"status": "running"}):
                result = film.query_task("task-running", {}, entry, ledger, Path(self.temp.name), Path(self.temp.name) / "shot.json")
            self.assertEqual(result["status"], "unknown_or_running")
            self.assertIsNone(result["response"]["submit_response"])

    def test_resume_task_failure_returns_nonzero_from_cli(self):
        entry = self.entry()
        entry.update({"task_id": "task-cli-fail", "status": "submitted", "request_file": str(Path(self.temp.name) / "shot.json"),
                      "response": {"submit_response": {"id": "task-cli-fail"}}})
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
        argv = [str(SCRIPT), "--record-md", str(self.path), "--resume-task", "task-cli-fail", "--confirm"]
        with mock.patch.object(film.sys, "argv", argv), \
                mock.patch.object(film.shutil, "which", return_value="arkcli"), \
                mock.patch.object(film, "invoke", return_value={"status": "failed"}), \
                redirect_stdout(io.StringIO()):
            code = film.main()
        self.assertEqual(code, 1)

    def test_download_failure_keeps_response_and_recovery_clears_old_error(self):
        entry = self.entry()
        entry.update({"task_id": "task-ok", "status": "submitted", "response": {"submit_response": {"id": "task-ok"}}})
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(entry)
            with mock.patch.object(film, "invoke", return_value={"status": "succeeded"}), \
                    mock.patch.object(film, "download_video_result", side_effect=OSError("network interrupted")):
                result = film.query_task("task-ok", {}, entry, ledger, Path(self.temp.name), Path(self.temp.name) / "shot.json")
            self.assertEqual(result["status"], "download_failed")
            self.assertEqual(ledger.find_task("task-ok")["response"]["task_query"]["status"], "succeeded")
            self.assertIn("network interrupted", result["error"])
            with mock.patch.object(film, "invoke", return_value={"status": "succeeded"}), \
                    mock.patch.object(film, "download_video_result", return_value=["shot.mp4"]):
                result = film.query_task("task-ok", {}, entry, ledger, Path(self.temp.name), Path(self.temp.name) / "shot.json")
            self.assertEqual(result["status"], "completed")
            self.assertNotIn("error", result)
            self.assertEqual(result["saved_files"], ["shot.mp4"])

    def test_relay_frame_uses_reference_dir_with_legacy_fallback(self):
        request_path = Path(self.temp.name) / "shot.json"
        entry = {"return_last_frame": True}
        task_data = {"video_url": "https://example.invalid/v.mp4", "last_frame_url": "https://example.invalid/last.jpg"}
        written = {}

        def fake_download(url, dest):
            written[url] = dest
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            if Path(dest).suffix == ".jpg":
                from PIL import Image
                Image.new("RGB", (4, 4)).save(dest, format="JPEG")
            else:
                Path(dest).write_bytes(b"media")

        roots = ("reference", "参考图", "reference-images")
        for existing, expected in ((("reference",), "reference"), (("参考图",), "参考图"),
                                   (("reference-images",), "reference-images"), (("参考图", "reference"), "reference")):
            for name in roots:
                film.shutil.rmtree(Path(self.temp.name, name), ignore_errors=True)
            for name in existing:
                Path(self.temp.name, name).mkdir()
            written.clear()
            with mock.patch.object(film, "download", side_effect=fake_download):
                film.download_video_result(entry, task_data, Path(self.temp.name), request_path, "video")
            self.assertEqual(Path(written[task_data["last_frame_url"]]).parent, Path(self.temp.name) / expected / "relay")
            self.assertEqual(Path(written[task_data["video_url"]]), Path(self.temp.name) / "shot.mp4")

    def test_utf8_markdown_writer_rejects_suspicious_source_and_writes_clean_source(self):
        helper = SCRIPT.with_name("write_utf8_markdown.py")
        source = Path(self.temp.name) / "source.md"
        destination = Path(self.temp.name) / "assets" / "character.md"
        source.write_bytes("# ?????\n".encode("utf-8"))
        rejected = subprocess.run([sys.executable, str(helper), str(source), str(destination)], capture_output=True, text=True)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertFalse(destination.exists())
        expected = "# 角色基准\n描述：林云舟\n"
        source.write_bytes(expected.encode("utf-8"))
        accepted = subprocess.run([sys.executable, str(helper), str(source), str(destination)], capture_output=True, text=True)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(destination.read_bytes(), expected.encode("utf-8"))

    def test_windows_cli_payload_uses_utf8_temp_file_not_environment_value(self):
        body = {"model": "model-id", "prompt": "中文", "audio": "x" * 40000}
        captured = {}

        def fake_run(command, **kwargs):
            env = kwargs["env"]
            payload_path = Path(env["ARKCLI_FILM_PARAMS_FILE"])
            captured["payload"] = payload_path.read_bytes().decode("utf-8")
            captured["command"] = command
            captured["had_temp_file"] = payload_path.exists()
            captured["large_payload_in_env"] = env.get("ARKCLI_FILM_PARAMS") is not None
            captured["payload_path"] = payload_path
            return type("Process", (), {"returncode": 0, "stdout": '{"ok":true}', "stderr": ""})()

        with mock.patch.object(film.os, "name", "nt"), \
                mock.patch.object(film.shutil, "which", return_value="arkcli.cmd"), \
                mock.patch.object(film.subprocess, "run", side_effect=fake_run):
            result = film.invoke("arkruntime.example", body, {})
        self.assertEqual(result, {"ok": True})
        self.assertEqual(json.loads(captured["payload"]), body)
        self.assertTrue(captured["had_temp_file"])
        self.assertFalse(captured["large_payload_in_env"])
        self.assertFalse(captured["payload_path"].exists())
        self.assertIn("ReadAllText", " ".join(captured["command"]))


if __name__ == "__main__":
    unittest.main()
