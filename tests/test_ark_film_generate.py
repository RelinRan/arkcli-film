import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ark_film_generate.py"
SPEC = importlib.util.spec_from_file_location("ark_film_generate", SCRIPT)
film = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(film)

CREATE = film.CREATE["video"]
TRICKY = {"model": "model-id", "prompt": '中文 | <tag> & 100% ^ "引号" \\ 反斜杠', "watermark": False}
COMPACT = lambda body: json.dumps(body, ensure_ascii=False, separators=(",", ":"))  # noqa: E731


def write_request(path, body, heading="## 请求 JSON", extra=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (f"# {path.stem}\n\n{extra}## 对应的全部提示词内容\n\n当前提示词。\n\n{heading}\n\n"
            f"```json\n{json.dumps(body, ensure_ascii=False, indent=2)}\n```\n\n## Ark 生成记录\n")
    path.write_text(text, encoding="utf-8")
    return path


def process(returncode=0, stdout="", stderr=""):
    return type("Process", (), {"returncode": returncode, "stdout": stdout, "stderr": stderr})()


def same_paths(actual, expected):
    """Compare paths by identity on disk: temp roots may appear in 8.3 or long form."""
    wrap = lambda value: list(value) if isinstance(value, (list, tuple)) else [value]  # noqa: E731
    left, right = wrap(actual), wrap(expected)
    return len(left) == len(right) and all(
        os.path.samefile(str(a), str(e)) if os.path.exists(str(a)) and os.path.exists(str(e))
        else os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(e)))
        for a, e in zip(left, right))


class PathAssertions:
    def assertSamePaths(self, actual, expected):
        if not same_paths(actual, expected):
            show = lambda value: [str(item) for item in value] if isinstance(value, (list, tuple)) else str(value)  # noqa: E731
            self.fail(f"paths differ:\n actual   {show(actual)}\n expected {show(expected)}")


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

    def test_kind_and_shape_pick_the_real_request_among_examples(self):
        video = {"model": "v", "content": [{"type": "text", "text": "镜头"}]}
        image = {"model": "i", "prompt": "图", "watermark": False}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "EP001-S001-001.md"
            write_request(path, video, extra=(
                "## 音频内容项示例\n\n```json\n{\"type\": \"audio_url\", \"audio_url\": {\"url\": \"https://...\"}, \"role\": \"reference_audio\"}\n```\n\n"
                "## 作废的图片参数\n\n```json\n" + json.dumps(image, ensure_ascii=False) + "\n```\n\n"))
            self.assertEqual(film.request_from_markdown(path, "video"), video)
            self.assertEqual(film.request_from_markdown(path), video)
            self.assertEqual(film.request_from_markdown(path, "image"), image)

    def test_ambiguous_request_blocks_raise_instead_of_guessing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "EP001-S001-001.md"
            write_request(path, {"model": "a", "prompt": "a"}, heading="## 请求 JSON", extra=(
                "## 请求 JSON（旧版）\n\n```json\n{\"model\": \"b\", \"prompt\": \"b\"}\n```\n\n"))
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                film.request_from_markdown(path)
            duplicated = Path(tmp) / "dup.md"
            write_request(duplicated, {"model": "a", "prompt": "a"}, extra=(
                "## 请求 JSON 副本\n\n```json\n{\"prompt\": \"a\", \"model\": \"a\"}\n```\n\n"))
            self.assertEqual(film.request_from_markdown(duplicated), {"model": "a", "prompt": "a"})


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

    def test_legacy_migration_without_record_heading_appends_one(self):
        legacy = '{"status":"submitted","task_id":"task-1","kind":"video"}'
        self.path.write_text("# Shot\n" + film.STATE_START + "\n```json\n" + legacy + "\n```\n" + film.STATE_END, encoding="utf-8")
        with film.MarkdownLedger(self.path) as ledger:
            self.assertEqual(len(ledger.entries), 1)
        content = self.path.read_text(encoding="utf-8")
        self.assertIn("## Ark 生成记录", content)
        self.assertTrue(content.startswith("# Shot\n"))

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

    def test_first_record_replaces_the_template_placeholder_line(self):
        path = Path(self.temp.name) / "shot.md"
        path.write_text(
            "# Shot\n\n## 对应的全部提示词内容\n\n提示词\n\n## 请求 JSON\n\n```json\n{\"model\": \"m\"}\n```\n\n"
            "## Ark 生成记录\n\n尚无生成记录。\n\n## 媒体验收\n\n尚无生成记录。\n", encoding="utf-8")
        with film.MarkdownLedger(path) as ledger:
            ledger.save(self.entry())
        content = path.read_text(encoding="utf-8")
        self.assertEqual(content.count("尚无生成记录。"), 1)  # the review section keeps its own placeholder
        self.assertLess(content.index("### 生成记录"), content.index("## 媒体验收"))
        self.assertIn('{"model": "m"}', content)
        self.assertNotIn("ARKCLI_GENERATION", content.split("## 媒体验收")[1])

    def test_task_exit_codes_report_failures_and_pending_states(self):
        self.assertEqual(film.task_exit_code("completed"), 0)
        for status in ("failed", "cancelled", "download_failed", "not_submitted", "abandoned"):
            self.assertEqual(film.task_exit_code(status), 1)
        self.assertEqual(film.task_exit_code("unknown_or_running"), 2)

    def test_only_resolved_records_stop_blocking(self):
        ledger = film.MarkdownLedger(self.path)
        for status in ("completed", "failed", "cancelled", "not_submitted", "abandoned"):
            entry = self.entry()
            entry["status"] = status
            ledger.text = ledger._render(entry)
            ledger._parse()
            self.assertIsNone(ledger.latest_active(), status)
        for status in ("succeeded", "download_failed", "submitted", "submitting", "unknown_or_running"):
            entry = self.entry()
            entry["status"] = status
            ledger.text = ledger._render(entry)
            ledger._parse()
            self.assertEqual(ledger.latest_active()["status"], status)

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
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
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
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        request_path = Path(self.temp.name) / "shot.json"
        entry = {"return_last_frame": True}
        task_data = {"video_url": "https://example.invalid/v.mp4", "last_frame_url": "https://example.invalid/last.jpg"}
        written = {}

        def fake_download(url, dest, project=None):
            written[url] = dest
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            if Path(dest).suffix == ".jpg":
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
            self.assertEqual(Path(written[task_data["video_url"]]), Path(self.temp.name) / "video" / "shot.mp4")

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


class CliTransportTests(PathAssertions, unittest.TestCase):
    """How the runner reaches arkcli: direct executable, one argv item, proven vs unknown failures."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exe = self.root / "node_modules" / "@volcengine" / "ark-cli" / "bin" / "arkcli-windows-amd64.exe"
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"MZ")
        self.shim = self.root / "arkcli.cmd"
        self.shim.write_text(
            '@ECHO off\r\nSET "dp0=%~dp0"\r\n'
            '"%dp0%.arkcli-update-bootstrap-volcengine-ark-cli-v1\\bootstrap-8a55.exe" _bootstrap-dispatch -- %*\r\n'
            'EXIT /b %ERRORLEVEL%\r\n'
            '"%dp0%node_modules\\@volcengine\\ark-cli\\bin\\arkcli-windows-amd64.exe" %*\r\n'
            'EXIT /b %ERRORLEVEL%\r\n',
            encoding="utf-8",
        )
        (self.root / ".arkcli-update-bootstrap-volcengine-ark-cli-v1").mkdir()
        (self.root / ".arkcli-update-bootstrap-volcengine-ark-cli-v1" / "bootstrap-8a55.exe").write_bytes(b"MZ")

    def which(self, name, *args, **kwargs):
        return {"arkcli.exe": None, "arkcli.cmd": str(self.shim), "arkcli.bat": None, "node": None}.get(name)

    def test_shim_resolves_to_platform_executable_not_bootstrap(self):
        self.assertSamePaths(film.windows_real_executable(str(self.shim)), self.exe)

    def test_windows_prefers_arkcli_exe_then_shim_target_then_env_override(self):
        with mock.patch.object(film.os, "name", "nt"):
            with mock.patch.object(film.shutil, "which", side_effect=self.which):
                target = film.resolve_cli()
            self.assertEqual(target["mode"], "exe")
            self.assertEqual(len(target["prefix"]), 1)
            self.assertSamePaths(target["prefix"], [self.exe])
            direct = {"arkcli.exe": str(self.exe), "arkcli.cmd": str(self.shim)}
            with mock.patch.object(film.shutil, "which", side_effect=lambda name, *a, **k: direct.get(name)):
                self.assertSamePaths(film.resolve_cli()["prefix"], [self.exe])
            other = self.root / "custom" / "arkcli.exe"
            other.parent.mkdir()
            other.write_bytes(b"MZ")
            with mock.patch.dict(film.os.environ, {"ARKCLI_FILM_CLI": str(other)}), \
                    mock.patch.object(film.shutil, "which", side_effect=self.which):
                self.assertSamePaths(film.resolve_cli()["prefix"], [other])
            with mock.patch.dict(film.os.environ, {"ARKCLI_FILM_CLI": str(self.shim)}):
                self.assertSamePaths(film.resolve_cli()["prefix"], [self.exe])  # a shim override follows through to the exe
            with mock.patch.dict(film.os.environ, {"ARKCLI_FILM_CLI": str(self.root / "missing.exe")}):
                with self.assertRaises(film.NotSubmitted):
                    film.resolve_cli()
            lone_shim = self.root / "elsewhere" / "arkcli.cmd"
            lone_shim.parent.mkdir()
            shutil.copy(str(self.shim), str(lone_shim))
            with mock.patch.dict(film.os.environ, {"ARKCLI_FILM_CLI": str(lone_shim)}):
                with self.assertRaisesRegex(film.NotSubmitted, "cannot carry a JSON body"):
                    film.resolve_cli()

    def test_cmd_shim_alone_fails_closed_with_guidance(self):
        self.exe.unlink()
        with mock.patch.dict(film.os.environ, {"ARKCLI_FILM_CLI": ""}), mock.patch.object(film.os, "name", "nt"), \
                mock.patch.object(film.shutil, "which", side_effect=self.which):
            with self.assertRaisesRegex(film.NotSubmitted, "ARKCLI_FILM_CLI"):
                film.resolve_cli()
        with mock.patch.dict(film.os.environ, {"ARKCLI_FILM_CLI": ""}), mock.patch.object(film.os, "name", "nt"), \
                mock.patch.object(film.shutil, "which", return_value=None):
            with self.assertRaisesRegex(film.NotSubmitted, "not found on PATH"):
                film.resolve_cli()

    def test_json_travels_as_one_argv_item_to_the_executable(self):
        captured = {}

        def fake_run(command, **kwargs):
            captured["command"] = command
            captured["env"] = kwargs["env"]
            return process(stdout='{"ok":true}')

        target = {"prefix": [str(self.exe)], "name": str(self.exe), "mode": "exe"}
        with mock.patch.object(film.subprocess, "run", side_effect=fake_run):
            result = film.invoke("arkruntime.example", TRICKY, film.build_env(), target)
        self.assertEqual(result, {"ok": True})
        command = captured["command"]
        self.assertEqual(command[0], str(self.exe))
        self.assertEqual(command[1:], ["api", "arkruntime.example", "--params", COMPACT(TRICKY), "--format", "json"])
        self.assertEqual(json.loads(command[command.index("--params") + 1]), TRICKY)
        self.assertNotIn("powershell", " ".join(command).lower())
        env = captured["env"]
        self.assertEqual(env["ARKCLI_CALLER_TYPE"], "ai_agent")
        self.assertEqual(env["ARKCLI_SKILL_NAME"], "arkcli-film")
        self.assertEqual(env["ARKCLI_NO_UPDATE_NOTIFIER"], "1")

    def test_caller_name_honours_environment_then_known_agents(self):
        base = {key: value for key, value in os_environ().items() if key not in ("ARKCLI_CALLER_NAME", "CLAUDECODE")}
        with mock.patch.dict(film.os.environ, base, clear=True):
            self.assertEqual(film.build_env()["ARKCLI_CALLER_NAME"], "unknown_agent")
            self.assertEqual(film.build_env()["ARKCLI_SKILL_NAME"], "arkcli-film")
        with mock.patch.dict(film.os.environ, dict(base, CLAUDECODE="1"), clear=True):
            self.assertEqual(film.build_env()["ARKCLI_CALLER_NAME"], "claude-code")
        with mock.patch.dict(film.os.environ, dict(base, CLAUDECODE="1", ARKCLI_CALLER_NAME="codex"), clear=True):
            self.assertEqual(film.build_env()["ARKCLI_CALLER_NAME"], "codex")
        with mock.patch.dict(film.os.environ, dict(base, ARKCLI_CALLER_NAME=""), clear=True):
            self.assertEqual(film.build_env()["ARKCLI_CALLER_NAME"], "unknown_agent")

    def test_only_proven_pre_request_failures_are_not_submitted(self):
        target = {"prefix": ["arkcli"], "name": "arkcli", "mode": "exe"}
        cases = [
            (process(2, "", '{"ok":false,"error":{"type":"validation","message":"invalid --params JSON"}}'), True),
            (process(2, "", '{"ok":false,"error":{"type":"requires_confirmation","message":"confirm"}}'), True),
            (process(1, "", '{"ok":false,"error":{"type":"error","message":"tos_not_activated: enable TOS first"}}'), True),
            (process(1, "", '{"ok":false,"error":{"type":"error","message":"upstream timeout"}}'), False),
            (process(1, "", '{"ok":false,"error":{"type":"not_found","message":"model missing"}}'), False),
            (process(0, '{"ok":false,"error":{"type":"error","message":"late failure"}}', ""), False),
            (process(0, '{"ok":false,"error":{"type":"validation","message":"rejected before sending"}}', ""), True),
            (process(0, "not json at all", ""), False),
        ]
        for outcome, proven in cases:
            with mock.patch.object(film.subprocess, "run", return_value=outcome):
                with self.assertRaises(film.CliFailure) as raised:
                    film.run_cli(target, ["api", "a", "--params", "{}"], {})
            self.assertEqual(raised.exception.not_submitted, proven, outcome.stdout + outcome.stderr)
        with mock.patch.object(film.subprocess, "run", side_effect=OSError("filename or extension is too long")):
            with self.assertRaises(film.NotSubmitted):
                film.run_cli(target, ["api", "a", "--params", "{}"], {})
        with mock.patch.object(film.subprocess, "run", side_effect=subprocess.TimeoutExpired("arkcli", film.CLI_TIMEOUT_SECONDS)):
            with self.assertRaises(film.CliFailure) as raised:
                film.run_cli(target, ["api", "a", "--params", "{}"], {})
        self.assertFalse(raised.exception.not_submitted)
        with mock.patch.object(film.subprocess, "run", return_value=process(stdout='{"id":"cgt-1"}')) as runner:
            self.assertEqual(film.run_cli(target, ["api", "a", "--params", "{}"], {}), {"id": "cgt-1"})
        self.assertEqual(runner.call_args.kwargs["timeout"], film.CLI_TIMEOUT_SECONDS)

    def test_oversized_command_line_is_refused_before_starting_arkcli(self):
        target = {"prefix": ["arkcli"], "name": "arkcli", "mode": "exe"}
        body = {"model": "m", "prompt": "中文" * 20000}
        with mock.patch.object(film.subprocess, "run") as runner:
            with self.assertRaisesRegex(film.NotSubmitted, "does not fit the arkcli command line"):
                film.invoke("arkruntime.example", body, {}, target)
        runner.assert_not_called()
        with mock.patch.object(film.subprocess, "run") as runner:
            with self.assertRaisesRegex(film.NotSubmitted, "does not fit"):
                film.run_cli(target, ["+gen", "x" * 40000, "--", "p"], {})
        runner.assert_not_called()

    def test_command_line_limits_follow_the_platform(self):
        with mock.patch.object(film.os, "name", "nt"):
            self.assertEqual(film.command_line_limit("exe"), 32000)
            self.assertEqual(film.command_line_length("中文" * 10), 20)
        with mock.patch.object(film.os, "name", "posix"):
            self.assertEqual(film.command_line_length("中文" * 10), 60)
            with mock.patch.object(film.sys, "platform", "linux"):
                self.assertEqual(film.command_line_limit("exe"), 131000)
            with mock.patch.object(film.sys, "platform", "darwin"):
                self.assertEqual(film.command_line_limit("exe"), 1000000)

    def test_captured_output_is_utf8_unless_the_user_configured_python(self):
        def captured(encoding, tty=False):
            class Stream(io.TextIOWrapper):
                def isatty(self):
                    return tty

            return Stream(io.BytesIO(), encoding=encoding, write_through=True)

        def apply(stream, env):
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "stdout", stream), \
                    mock.patch.object(sys, "stderr", io.TextIOWrapper(io.BytesIO())):
                film.configure_streams()
            return stream

        piped, console = captured("gbk"), captured("gbk", tty=True)
        self.assertEqual(apply(piped, {"PATH": "/usr/bin"}).encoding, "utf-8")  # an agent reads the pipe as UTF-8
        piped.write("tones/林云舟.mp3")
        self.assertIn("tones/林云舟.mp3".encode("utf-8"), piped.buffer.getvalue())
        self.assertEqual(apply(console, {}).encoding, "gbk")  # a real console keeps its own code page
        self.assertEqual(apply(captured("gbk"), {"PYTHONIOENCODING": "gbk"}).encoding, "gbk")  # an explicit setting wins


def os_environ():
    return dict(film.os.environ)


class RequestPlanTests(PathAssertions, unittest.TestCase):
    """Which route a request takes and the argv built for it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "proj"
        self.image = self.project / "reference" / "characters" / "C01.png"
        self.tone = self.project / "tones" / "林云舟.mp3"
        self.image.parent.mkdir(parents=True)
        self.tone.parent.mkdir(parents=True)
        self.image.write_bytes(b"png-bytes")
        self.tone.write_bytes(b"mp3-bytes")

    def text(self, prompt="镜头"):
        return {"type": "text", "text": prompt}

    def media(self, item_type, url, role):
        return {"type": item_type, item_type: {"url": url}, "role": role}

    def test_url_only_video_takes_the_raw_api_route(self):
        body = {"model": "m", "content": [self.text(), self.media("image_url", "https://example.invalid/a.png", "reference_image")],
                "duration": 5, "watermark": False}
        plan = film.plan_request(body, "video", self.project)
        self.assertEqual(plan["route"], "api")
        self.assertEqual(plan["argv"], ["api", CREATE, "--params", COMPACT(body), "--format", "json"])
        self.assertEqual(plan["local"], [])
        dry = film.plan_request(body, "video", self.project, dry_run=True, profile="agent-plan")
        self.assertEqual(dry["argv"], ["--profile", "agent-plan", "api", CREATE, "--params", COMPACT(body), "--format", "json", "--dry-run"])

    def test_local_video_media_takes_the_gen_route_with_explicit_roles(self):
        body = {"model": "m", "content": [
            self.media("image_url", "@reference/characters/C01.png", "reference_image"), self.text("- 以横杠开头的提示词"),
            self.media("audio_url", "@tones/林云舟.mp3", "reference_audio"),
            {"type": "image_url", "image_url": {"url": "https://example.invalid/relay.png"}, "role": "first_frame"},
        ], "duration": 5, "ratio": "16:9", "watermark": False, "generate_audio": True}
        plan = film.plan_request(body, "video", self.project, dry_run=True)
        self.assertEqual(plan["route"], "gen")
        argv = plan["argv"]
        self.assertEqual(argv[:5], ["+gen", "--model", "m", "--modality", "video"])
        self.assertEqual(argv[argv.index("--input") + 1], "reference_image:@" + str(self.image).replace("\\", "/"))
        self.assertEqual(argv.count("--input"), 3)
        self.assertEqual(json.loads(argv[argv.index("--extra-body") + 1]), {"duration": 5, "ratio": "16:9", "watermark": False, "generate_audio": True})
        self.assertLess(argv.index("--extra-body"), argv.index("--dry-run"))
        self.assertLess(argv.index("--save-to="), argv.index("--dry-run"))
        self.assertLess(argv.index("--dry-run"), argv.index("--"))
        self.assertEqual(argv[-2:], ["--", "- 以横杠开头的提示词"])
        self.assertEqual(argv[-1], body["content"][1]["text"])
        self.assertSamePaths([item["path"] for item in plan["local"]], [self.image, self.tone])
        self.assertEqual([item["role"] for item in plan["local"]], ["reference_image", "reference_audio"])
        self.assertEqual(plan["local"][1]["bytes"], len(b"mp3-bytes"))

    def test_gen_route_rejects_shapes_it_cannot_forward(self):
        good = self.media("image_url", "@reference/characters/C01.png", "reference_image")
        cases = {
            "missing role": [self.text(), good, self.media("audio_url", "@tones/林云舟.mp3", None)],
            "role with odd characters": [self.text(), good, self.media("audio_url", "@tones/林云舟.mp3", "reference audio")],
            "asset": [self.text(), good, self.media("audio_url", "asset://abc", "reference_audio")],
            "data": [self.text(), good, self.media("audio_url", "data:audio/mp3;base64,AAAA", "reference_audio")],
            "two texts": [self.text("a"), good, self.text("b")],
            "no text": [good],
            "blank text": [self.text("  "), good],
            "missing file": [self.text(), self.media("image_url", "@reference/characters/C09.png", "reference_image")],
            "non-string url": [self.text(), {"type": "image_url", "image_url": {"url": 5}, "role": "reference_image"}],
            "audio item pointing at an image": [self.text(), good, self.media("audio_url", "@reference/characters/C01.png", "reference_audio")],
            "video item pointing at a tone": [self.text(), self.media("video_url", "@tones/林云舟.mp3", "reference_video")],
            "unknown extension": [self.text(), self.media("image_url", "@reference/characters/C01.psd", "reference_image")],
        }
        for label, content in cases.items():
            with self.assertRaises(film.NotSubmitted, msg=label):
                film.plan_request({"model": "m", "content": content}, "video", self.project)
        (self.project / "reference" / "characters" / "C01.psd").write_bytes(b"x")
        with self.assertRaisesRegex(film.NotSubmitted, "routes a file by its extension"):
            film.plan_request({"model": "m", "content": [self.text(), self.media("image_url", "@reference/characters/C01.psd", "reference_image")]}, "video", self.project)
        with self.assertRaises(film.NotSubmitted):
            film.plan_request({"model": "m", "prompt": "p", "image": ["@tones/林云舟.mp3"]}, "image", self.project)
        # Hosted media stays on the pass-through route, where Ark itself validates the body.
        hosted = {"model": "m", "content": [self.text(), self.media("video_url", "https://e.invalid/v.mp4", None)]}
        self.assertEqual(film.plan_request(hosted, "video", self.project)["route"], "api")
        single = {"model": "m", "content": [self.text(), self.media("image_url", "@reference/characters/C01.png", None)]}
        argv = film.plan_request(single, "video", self.project)["argv"]
        self.assertEqual(argv[argv.index("--input") + 1], "@" + str(self.image).replace("\\", "/"))

    def test_data_urls_stay_legal_on_the_api_route_until_too_long(self):
        body = {"model": "m", "content": [self.text(), self.media("image_url", "data:image/png;base64,AAAA", "first_frame")]}
        self.assertEqual(film.plan_request(body, "video", self.project)["route"], "api")
        huge = {"model": "m", "content": [self.text(), self.media("image_url", "data:image/png;base64," + "A" * 40000, "first_frame")]}
        with self.assertRaisesRegex(film.NotSubmitted, "does not fit the arkcli command line"):
            film.plan_request(huge, "video", self.project)

    def test_image_requests_map_local_references_to_gen_flags(self):
        plain = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        self.assertEqual(film.plan_request(plain, "image", self.project)["route"], "api")
        local = dict(plain, image=["@reference/characters/C01.png", "https://example.invalid/style.png"])
        plan = film.plan_request(local, "image", self.project, inline_local=True)
        self.assertEqual(plan["route"], "gen")
        argv = plan["argv"]
        self.assertEqual(argv[:5], ["+gen", "--model", "m", "--modality", "image"])
        self.assertIn("--inline-local", argv)
        inputs = [argv[index + 1] for index, item in enumerate(argv) if item == "--input"]
        self.assertEqual(inputs[0], "@" + str(self.image).replace("\\", "/"))
        self.assertEqual(inputs[1], "https://example.invalid/style.png")
        for flag, value in (("--size", "1.5K"), ("--output-format", "png"), ("--watermark=false", None)):
            self.assertIn(flag, argv)
            if value is not None:
                self.assertEqual(argv[argv.index(flag) + 1], value)
        self.assertEqual(argv[-2:], ["--", "定妆图"])
        self.assertNotIn("--extra-body", argv)

    def test_image_fields_without_a_flag_are_never_dropped_silently(self):
        body = {"model": "m", "prompt": "p", "image": ["@reference/characters/C01.png"], "background": "transparent"}
        with self.assertRaisesRegex(film.NotSubmitted, "background"):
            film.plan_request(body, "image", self.project)
        hosted = dict(body, image=["https://example.invalid/c01.png"])
        self.assertEqual(film.plan_request(hosted, "image", self.project)["route"], "api")

    def test_media_sources_are_classified_safely(self):
        classify = lambda url: film.classify_media_ref(url, self.project)  # noqa: E731
        self.assertEqual(classify("https://e.invalid/a.png"), ("remote", "https://e.invalid/a.png"))
        self.assertEqual(classify("asset://abc"), ("asset", "asset://abc"))
        self.assertEqual(classify("tos://bucket/key"), ("tos", "tos://bucket/key"))
        kind, path = classify("reference/characters/C01.png")
        self.assertEqual(kind, "local")
        self.assertSamePaths(path, self.image)
        self.assertEqual(classify(str(self.image))[0], "local")
        self.assertEqual(classify("file:///" + str(self.image).replace("\\", "/"))[0], "local")
        with self.assertRaises(film.NotSubmitted):
            classify("")
        with self.assertRaises(film.NotSubmitted):
            classify("reference/characters/missing.png")

    def test_project_root_is_the_nearest_ancestor_with_a_source_directory(self):
        (self.project / "storyboard" / "video").mkdir(parents=True)
        shot = self.project / "storyboard" / "EP001-S001-001.md"
        self.assertSamePaths(film.locate_project(None, shot.parent, shot), self.project)
        self.assertSamePaths(film.locate_project(None, self.image.parent, self.image), self.project)
        deep = self.project / "storyboard" / "ep01" / "s01" / "EP001-S001-001.md"
        self.assertSamePaths(film.locate_project(None, deep.parent, deep), self.project)
        self.assertSamePaths(film.locate_project(None, self.project / "storyboard" / "video", shot), self.project)
        lone = Path(self.temp.name) / "lone" / "P001.md"
        lone.parent.mkdir()
        self.assertSamePaths(film.locate_project(None, lone.parent, lone), lone.parent)
        self.assertSamePaths(film.locate_project(Path(self.temp.name), shot.parent, shot), Path(self.temp.name))
        legacy = Path(self.temp.name) / "old" / "video" / "shot.json"
        legacy.parent.mkdir(parents=True)
        self.assertSamePaths(film.locate_project(None, legacy.parent, legacy), legacy.parent.parent)

    def test_video_extension_follows_the_returned_url_then_the_request(self):
        entry = {"request": {"output_format": "mov"}}
        self.assertEqual(film.video_extension(entry, {"video_url": "https://x/v.mov?sig=1"}), "mov")
        self.assertEqual(film.video_extension(entry, {"video_url": "https://x/v.mp4?sig=1"}), "mp4")
        self.assertEqual(film.video_extension(entry, {"video_url": "https://x/v"}), "mov")
        self.assertEqual(film.video_extension({"request": {"output_format": "../../run.sh"}}, {"video_url": "https://x/v"}), "mp4")
        self.assertEqual(film.video_extension({}, {"video_url": "https://x/v"}), "mp4")


class GenerationFlowTests(PathAssertions, unittest.TestCase):
    """End-to-end runner flows with arkcli mocked at the process boundary."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "proj"
        (self.project / "assets").mkdir(parents=True)
        self.target = {"prefix": ["arkcli"], "name": "arkcli", "mode": "exe"}
        self.calls = []

    def run_main(self, argv, responses=()):
        pending = list(responses)
        output, errors = io.StringIO(), io.StringIO()

        def fake_run_cli(target, cli_argv, env):
            self.calls.append(list(cli_argv))
            item = pending.pop(0) if pending else {"status": "running"}
            if isinstance(item, Exception):
                raise item
            return item

        def fake_download(url, dest, project=None):
            # The real download backs the previous file up before the new bytes land.
            dest = Path(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            # The real download backs the previous file up before the new bytes land.
            backup = film.backup_existing(dest, project) if project is not None else None
            if dest.suffix == ".jpg":
                try:
                    from PIL import Image
                except ImportError:
                    self.skipTest("Pillow is not installed")
                Image.new("RGB", (4, 4)).save(dest, format="JPEG")
            else:
                dest.write_bytes(b"media")
            return backup

        with mock.patch.object(film.sys, "argv", [str(SCRIPT)] + argv), \
                mock.patch.object(film, "resolve_cli", return_value=self.target), \
                mock.patch.object(film, "run_cli", side_effect=fake_run_cli), \
                mock.patch.object(film, "download", side_effect=fake_download), \
                mock.patch.object(film.time, "sleep"), \
                redirect_stdout(output), redirect_stderr(errors):
            code = film.main()
        return code, output.getvalue(), errors.getvalue()

    def records(self, markdown):
        with film.MarkdownLedger(markdown) as ledger:
            number = lambda entry: int(entry["generation_number"]) if str(entry.get("generation_number")).isdigit() else 0  # noqa: E731
            return sorted((item["entry"] for item in ledger.entries.values()), key=number)

    def shot(self, body, name="EP001-S001-001.md"):
        # Real preflight fixtures keep transport tests representative of a reviewed project.
        (self.project / "assets" / "character.md").write_text("## C01 林云舟\n", encoding="utf-8")
        script = self.project / "screenplay" / "episode-001.md"
        script.parent.mkdir(exist_ok=True)
        script.write_text("## EP001-S001 外景·街口·清晨\n", encoding="utf-8")
        extra = ("- 剧本：`screenplay/episode-001.md` / EP001-S001\n"
                 "- 资产：`assets/character.md` / [C01]\n"
                 "## 汇合门\n\n| 检查项 | 结论 |\n|---|---|\n"
                 "| 参考图 | 通过 |\n| 角色音色 | 通过 |\n| 提示词与请求 JSON | 通过 |\n| 接力 | 不适用 |\n\n")
        path = write_request(self.project / "storyboard" / name, body, extra=extra)
        prompt = next(item["text"] for item in body["content"] if item.get("type") == "text")
        path.write_text(path.read_text(encoding="utf-8").replace("当前提示词。", "[SEEDANCE]提示词：" + prompt), encoding="utf-8")
        return path

    def image_md(self, body, name="C01.md"):
        return write_request(self.project / "reference" / "characters" / name, body)

    def test_storyboard_video_lands_in_project_video_and_relay(self):
        body = {"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False, "return_last_frame": True}
        shot = self.shot(body)
        code, _, _ = self.run_main([str(shot), "--kind", "video", "--confirm"], [
            {"id": "cgt-1"},
            {"status": "succeeded", "video_url": "https://example.invalid/v.mp4", "last_frame_url": "https://example.invalid/last.jpg"},
        ])
        self.assertEqual(code, 0)
        self.assertEqual(self.calls[0][:3], ["api", CREATE, "--params"])
        self.assertEqual(self.calls[1][:2], ["api", film.QUERY])
        self.assertTrue((self.project / "video" / "EP001-S001-001.mp4").is_file())
        self.assertTrue((self.project / "reference" / "relay" / "EP001-S001-001-L.png").is_file())
        self.assertFalse((self.project / "storyboard" / "video").exists())
        [record] = self.records(shot)
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["task_id"], "cgt-1")
        self.assertEqual(record["route"], "api")
        self.assertSamePaths(record["project_root"], self.project)
        self.assertSamePaths(record["saved_files"], [self.project / "video" / "EP001-S001-001.mp4",
                                                     self.project / "reference" / "relay" / "EP001-S001-001-L.png"])

    def test_video_polling_and_resume_keep_the_submission_profile(self):
        shot = self.shot({"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False})
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--profile", "film-team", "--confirm"], [
            {"id": "cgt-profile"}, {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"},
        ])
        self.assertEqual(code, 0, errors)
        self.assertEqual(self.calls[0][:2], ["--profile", "film-team"])
        self.assertEqual(self.calls[1][:2], ["--profile", "film-team"])
        [record] = self.records(shot)
        self.assertEqual(record["profile"], "film-team")
        Path(record["saved_files"][0]).unlink()
        code, _, errors = self.run_main(["--record-md", str(shot), "--resume-task", "cgt-profile", "--confirm"], [
            {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"},
        ])
        self.assertEqual(code, 0, errors)
        self.assertEqual(self.calls[-1][:2], ["--profile", "film-team"])
        Path(record["saved_files"][0]).unlink()
        code, _, errors = self.run_main(["--record-md", str(shot), "--resume-task", "cgt-profile",
                                         "--profile", "film-override", "--confirm"], [
            {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"},
        ])
        self.assertEqual(code, 0, errors)
        self.assertEqual(self.calls[-1][:2], ["--profile", "film-override"])

    def test_proven_failure_is_not_submitted_and_does_not_block_the_next_attempt(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        stuck = film.CliFailure("arkcli exit=2; type=validation; invalid --params JSON", returncode=2, error_type="validation", not_submitted=True)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [stuck])
        self.assertEqual(code, 1)
        [record] = self.records(markdown)
        self.assertEqual(record["status"], "not_submitted")
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [{"data": [{"url": "https://example.invalid/c01.png"}]}])
        self.assertEqual(code, 0)
        first, second = self.records(markdown)
        self.assertEqual([first["status"], second["status"]], ["not_submitted", "completed"])
        self.assertTrue((self.project / "reference" / "characters" / "C01.png").is_file())
        self.assertSamePaths(second["saved_files"], [self.project / "reference" / "characters" / "C01.png"])
        self.assertNotIn("error", second)

    def test_unproven_video_failure_blocks_until_the_task_is_attached_or_abandoned(self):
        body = {"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False}
        shot = self.shot(body)
        lost = film.CliFailure("arkcli exit=1; type=error; upstream timeout", returncode=1, error_type="error")
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], [lost])
        self.assertEqual(code, 1)
        self.assertIn("--attach-task", errors)
        [record] = self.records(shot)
        record_id = record["record_id"]
        self.assertEqual(record["status"], "unknown_or_running")
        self.assertIsNone(record.get("task_id"))
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], [{"id": "cgt-new"}])
        self.assertEqual(code, 1)
        self.assertEqual(len(self.calls), 1)  # the second submission never reached arkcli
        self.assertIn("previous task may still be active", errors)
        with mock.patch.object(film.sys, "argv", [str(SCRIPT), str(shot), "--attach-task", record_id, "--task-id", "cgt-9"]), \
                redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                film.main()
        code, _, _ = self.run_main([str(shot), "--attach-task", record_id, "--task-id", "cgt-9", "--confirm"], [
            {"status": "succeeded", "video_url": "https://example.invalid/v.mov"},
        ])
        self.assertEqual(code, 0)
        [record] = self.records(shot)
        self.assertEqual((record["status"], record["task_id"]), ("completed", "cgt-9"))
        self.assertTrue((self.project / "video" / "EP001-S001-001.mov").is_file())
        self.assertNotIn("error", record)

    def test_abandon_record_closes_a_stuck_record_only_when_confirmed(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        unproven = film.CliFailure("arkcli exit=1; type=error; transport closed", returncode=1)
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [unproven])
        self.assertEqual(code, 1)
        with mock.patch.object(film.sys, "argv", [str(SCRIPT), str(markdown), "--abandon-record", "x"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                film.main()
        body2 = {"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False}
        shot = self.shot(body2)
        lost = film.CliFailure("arkcli exit=1; type=error; upstream timeout")
        self.run_main([str(shot), "--kind", "video", "--confirm"], [lost])
        record_id = self.records(shot)[0]["record_id"]
        code, output, _ = self.run_main([str(shot), "--abandon-record", record_id, "--note", "Ark task list shows no task", "--confirm"])
        self.assertEqual(code, 0)
        self.assertIn('"status": "abandoned"', output)
        [record] = self.records(shot)
        self.assertEqual(record["status"], "abandoned")
        self.assertIn("no task id recorded", record["error"])
        self.assertIn("Ark task list shows no task", record["error"])
        code, _, _ = self.run_main([str(shot), "--kind", "video", "--confirm"], [{"id": "cgt-2"}, {"status": "failed"}])
        self.assertEqual(code, 1)
        self.assertEqual([item["status"] for item in self.records(shot)], ["abandoned", "failed"])

    def test_image_failure_of_unknown_cause_is_terminal_because_nothing_is_trackable(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [film.CliFailure("exit=1; type=error; reset")])
        self.assertEqual(code, 1)
        self.assertEqual(self.records(markdown)[0]["status"], "failed")

    def test_regeneration_backs_up_the_previous_image_under_back(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        target = self.project / "reference" / "characters" / "C01.png"
        target.write_bytes(b"older")
        result = {"data": [{"url": "https://example.invalid/c01.png"}]}
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [result])
        self.assertEqual(code, 0)
        self.assertEqual(target.read_bytes(), b"media")
        first, = self.records(markdown)
        backups = list((self.project / "back" / "reference" / "characters").glob("C01-*.png"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), b"older")
        self.assertSamePaths(first["backups"], [backups[0]])
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [result])
        self.assertEqual(code, 1)
        self.assertIn("--regenerate", errors)
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm", "--regenerate"], [result])
        self.assertEqual(code, 0)
        backups = sorted((self.project / "back" / "reference" / "characters").glob("C01-*.png"))
        self.assertEqual(len(backups), 2)
        self.assertEqual(sum(path.read_bytes() == b"older" for path in backups), 1)

    def test_local_media_submission_uses_the_gen_route_and_records_it(self):
        tone = self.project / "tones" / "林云舟.mp3"
        tone.parent.mkdir()
        tone.write_bytes((b"\xff\xfb\x90\x64" + bytes(413)) * 230)
        (tone.parent / "tones.md").write_text(
            "| character | speaker_id | voice_spec | tone_path | note |\n|---|---|---|---|---|\n"
            "| 林云舟 | speaker | 中低音 | `tones/林云舟.mp3` | v1 · 已确认 |\n", encoding="utf-8")
        image = self.project / "reference" / "characters" / "C01.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"png-bytes")
        image.with_suffix(".md").write_text(
            "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n", encoding="utf-8")
        body = {"model": "ep-1", "content": [
            {"type": "text", "text": "林云舟，音色中低音，只参考音频1的音色。"},
            {"type": "image_url", "image_url": {"url": "@reference/characters/C01.png"}, "role": "reference_image"},
            {"type": "audio_url", "audio_url": {"url": "@tones/林云舟.mp3"}, "role": "reference_audio"},
        ], "duration": 5, "watermark": False}
        shot = self.shot(body)
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], [
            {"task_id": "cgt-7", "status": "queued"}, {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"},
        ])
        self.assertEqual(code, 0)
        self.assertEqual(self.calls[0][0], "+gen")
        self.assertIn("route=gen", errors)
        [record] = self.records(shot)
        self.assertEqual(record["route"], "gen")
        self.assertEqual(record["task_id"], "cgt-7")
        self.assertEqual(record["cli_argv"], self.calls[0])
        self.assertSamePaths([item["path"] for item in record["local_assets"]], [image, tone])
        self.assertEqual(record["response"]["submit_response"], {"task_id": "cgt-7", "status": "queued"})

    def test_local_image_reference_result_is_normalised_for_saving(self):
        image = self.project / "reference" / "characters" / "C01.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"png-bytes")
        body = {"model": "m", "prompt": "表情图", "image": ["@reference/characters/C01.png"], "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body, "C01-表情.md")
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [
            {"kind": "image", "status": "succeeded", "output_urls": ["https://example.invalid/a.png"], "local_path": ""},
        ])
        self.assertEqual(code, 0)
        self.assertEqual(self.calls[0][0], "+gen")
        self.assertTrue((self.project / "reference" / "characters" / "C01-表情.png").is_file())
        [record] = self.records(markdown)
        self.assertEqual(record["response"]["submit_response"], {"data": [{"url": "https://example.invalid/a.png"}]})
        self.assertEqual(record["response"]["gen_result"]["kind"], "image")
        self.assertEqual(film.image_result_from_gen({"output_url": "https://e.invalid/one.png"}), {"data": [{"url": "https://e.invalid/one.png"}]})

    def test_missing_local_media_leaves_no_ledger_record(self):
        body = {"model": "ep-1", "content": [
            {"type": "text", "text": "镜头"},
            {"type": "image_url", "image_url": {"url": "@reference/characters/C09.png"}, "role": "reference_image"},
        ], "watermark": False}
        shot = self.shot(body)
        before = shot.read_text(encoding="utf-8")
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"])
        self.assertEqual(code, 1)
        self.assertEqual(self.calls, [])
        self.assertIn("local media file not found", errors)
        self.assertEqual(shot.read_text(encoding="utf-8"), before)

    def test_offline_preview_reports_the_route_without_touching_arkcli(self):
        body = {"model": "m", "content": [
            {"type": "text", "text": "镜头"},
            {"type": "image_url", "image_url": {"url": "@reference/characters/C01.png"}, "role": "reference_image"},
        ], "watermark": False}
        shot = self.shot(body)
        code, output, errors = self.run_main([str(shot), "--kind", "video"])
        self.assertEqual(code, 1)
        self.assertIn("ROUTE ERROR", output)
        self.assertIn("local media file not found", output)
        (self.project / "reference" / "characters").mkdir(parents=True)
        (self.project / "reference" / "characters" / "C01.png").write_bytes(b"png-bytes")
        code, output, _ = self.run_main([str(shot), "--kind", "video"])
        self.assertEqual(code, 0)
        self.assertIn("route=gen", output)
        self.assertIn("C01.png (9 bytes)", output)
        self.assertIn("OFFLINE PREVIEW ONLY", output)
        self.assertEqual(self.calls, [])
        self.assertNotIn("ARKCLI_GENERATION", shot.read_text(encoding="utf-8"))
        code, output, errors = self.run_main([str(shot), "--kind", "video", "--confirm"])
        self.assertEqual(code, 1)
        self.assertIn("preflight blocked", errors)
        self.assertEqual(self.calls, [])  # image has no review Markdown, so even submission is blocked
        self.assertNotIn("ARKCLI_GENERATION", shot.read_text(encoding="utf-8"))

    def test_project_preflight_blocks_before_cli_and_record_creation(self):
        shot = self.shot({"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False})
        (self.project / "assets" / "character.md").write_text("## C09 别的角色\n", encoding="utf-8")
        before = shot.read_bytes()
        with mock.patch.object(film, "resolve_cli", side_effect=AssertionError("must not resolve CLI")):
            code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"])
        self.assertEqual(code, 1)
        self.assertIn("asset_source", errors)
        self.assertEqual(self.calls, [])
        self.assertEqual(shot.read_bytes(), before)

    def test_resume_does_not_require_new_submission_preflight(self):
        shot = self.shot({"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False})
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], [
            {"id": "cgt-recover"}, {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"}])
        self.assertEqual(code, 0, errors)
        Path(self.records(shot)[0]["saved_files"][0]).unlink()
        (self.project / "screenplay" / "episode-001.md").unlink()
        with mock.patch.object(film, "preflight_video", side_effect=AssertionError("recovery must remain available")):
            code, _, errors = self.run_main(["--record-md", str(shot), "--kind", "video", "--resume-task", "cgt-recover", "--confirm"], [
                {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"}])
        self.assertEqual(code, 0, errors)

    def test_missing_preflight_helper_is_actionable(self):
        with mock.patch.object(film.Path, "is_file", return_value=False):
            with self.assertRaisesRegex(film.NotSubmitted, "requires ark_film_preflight.py"):
                film.preflight_video(self.project, self.project / "shot.md")

    def test_cli_preview_never_writes_a_ledger_and_requires_a_real_preview(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        before = markdown.read_text(encoding="utf-8")
        code, output, _ = self.run_main([str(markdown), "--kind", "image", "--dry-run"], [{"dry_run": True, "schema_version": "preview.v1"}])
        self.assertEqual(code, 0)
        self.assertIn("CLIENT PREVIEW", output)
        self.assertEqual(self.calls[0], ["api", film.CREATE["image"], "--params", COMPACT(body), "--format", "json", "--dry-run"])
        self.assertEqual(markdown.read_text(encoding="utf-8"), before)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--dry-run"], [{"id": "cgt-1"}])
        self.assertEqual(code, 1)
        self.assertIn("did not report a client preview", errors)
        self.assertEqual(markdown.read_text(encoding="utf-8"), before)
        with mock.patch.object(film.sys, "argv", [str(SCRIPT), str(markdown), "--kind", "image", "--dry-run", "--confirm"]), \
                redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                film.main()


if __name__ == "__main__":
    unittest.main()
