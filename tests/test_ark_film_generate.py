import base64
import html
import importlib.util
import io
import json
import os
import re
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
# The empty records table a Markdown starts with; the executor swaps it for its own rows.
RECORD_SKELETON = "| 时间 | 请求 | 响应 | 状态 |\n|---|---|---|---|\n| — | 尚无生成记录 | — | — |\n"
RECORD_HEADER = "<thead><tr><th>时间</th><th>请求</th><th>响应</th><th>状态</th></tr></thead>"
ROWS = lambda text: re.findall(r"<tr><td>.*?</tr>", text, re.S)  # noqa: E731  data rows of the records table
ASSET_SOURCES = "- 资产来源：`assets/character.md` / [C01]；服装：`assets/props.md` / [P010]\n\n"


def legacy_record(entry):
    """A record as the executor wrote it before the horizontal table: one vertical table per generation."""
    payload = base64.urlsafe_b64encode(COMPACT(entry).encode("utf-8")).decode("ascii")
    rows = [("Ark 请求", entry.get("request")), ("Ark 响应", entry.get("response")),
            ("Ark 执行状态", {"status": entry.get("status"), "task_id": entry.get("task_id")})]
    table = ["<table>", "<thead><tr><th>记录项</th><th>内容</th></tr></thead>", "<tbody>"]
    for label, value in rows:
        encoded = json.dumps(value, ensure_ascii=False, indent=2) if value is not None else "待生成"
        table.append(f"<tr><th>{label}</th><td><details><summary>查看完整记录</summary><pre>{html.escape(encoded)}</pre></details></td></tr>")
    table.extend(["</tbody>", "</table>"])
    return (f"<!-- ARKCLI_GENERATION:{entry['record_id']}:START -->\n### 生成记录 {entry.get('generation_number')}\n\n"
            + "\n".join(table) + "\n\n" + f"<!-- ARKCLI_DATA:{payload} -->\n<!-- ARKCLI_GENERATION:{entry['record_id']}:END -->")


def binding_tables(body):
    """The two binding tables of the current storyboard template, derived from a request body."""
    counts = {"image_url": 0, "video_url": 0, "audio_url": 0}
    names = {"image_url": "图片", "video_url": "视频", "audio_url": "音频"}
    binding = ["| 素材编号 | 资产ID | 素材类型 | 文件路径 | role | 提供什么 / 参考什么 |", "|---|---|---|---|---|---|"]
    voice = ["| 音频编号 | 角色 | 样音路径 | voice_spec | 台词与时间窗 | 语气 |", "|---|---|---|---|---|---|"]
    for item in body.get("content", []):
        kind = item.get("type")
        if kind not in counts:
            continue
        counts[kind] += 1
        number, url = names[kind] + str(counts[kind]), item[kind]["url"]
        binding.append(f"| {number} | C01 | 参考素材 | `{url}` | {item.get('role') or 'first_frame'} | 外观基准 |")
        if kind == "audio_url":
            voice.append(f"| {number} | 林云舟 | `{url}` | 中低音 | 2–4 秒 | 平静 |")
    if not counts["audio_url"]:
        voice.append("| 不适用 | — | — | — | — | — |")
    return "## 资产绑定\n\n" + "\n".join(binding) + "\n\n## 音色绑定\n\n" + "\n".join(voice) + "\n\n"


def write_request(path, body, heading="## 请求 JSON", extra="", prompt_heading="## 视频提示词", records=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (f"# {path.stem}\n\n{extra}{prompt_heading}\n\n当前提示词。\n\n{heading}\n\n"
            f"```json\n{json.dumps(body, ensure_ascii=False, indent=2)}\n```\n\n"
            + (film.LEDGER_HEADING + "\n\n" + RECORD_SKELETON if records is None else records))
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


def select_models(project, video=("m", "ep-1"), image=("m", "ep-1"), profiles=None):
    """Record a selection the way ark_film_models.py select does; `profiles` binds a model to one profile."""
    models = {}
    for kind, ids in (("video", video), ("image", image)):
        if ids:
            models[kind] = {"default": ids[0], "allowed": list(ids), "choices": {
                model_id: {"model": model_id, "display_name": model_id, "kind": "model",
                           "profile": (profiles or {}).get(model_id), "status": "Available",
                           **({"kind": "endpoint", "resolved_model_id": "doubao-seedance-2-5-flash-261115"} if model_id == "ep-1" else {})} for model_id in ids}}
    return film.save_model_selection(project, {"schema": "arkcli-film.models.v1", "selected_at": "2026-12-22 10:00 +0800",
                                               "cli_version": "1.0.50", "profiles": [], "evidence_failures": [], "models": models})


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
                "# P001\n\n## Request JSON\n\n  ```json\n  {\"model\": \"indented\"}\n  ```\n",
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
            with self.assertRaisesRegex(ValueError, "does not match --kind image"):
                film.request_from_markdown(path, "image")

    def test_ambiguous_request_blocks_raise_instead_of_guessing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "EP001-S001-001.md"
            write_request(path, {"model": "a", "prompt": "a"}, heading="## 请求 JSON", extra=(
                "## 请求 JSON\n\n```json\n{\"model\": \"b\", \"prompt\": \"b\"}\n```\n\n"))
            with self.assertRaisesRegex(ValueError, "exactly one"):
                film.request_from_markdown(path)
            duplicated = Path(tmp) / "dup.md"
            write_request(duplicated, {"model": "a", "prompt": "a"}, extra=(
                "## 请求 JSON\n\n```json\n{\"prompt\": \"a\", \"model\": \"a\"}\n```\n\n"))
            with self.assertRaisesRegex(ValueError, "exactly one"):
                film.request_from_markdown(duplicated)


class AuditGuardrailTests(unittest.TestCase):
    def test_invalid_current_request_never_uses_an_example(self):
        path = Path("fixture.md")
        example = '\n## 示例\n```json\n{"model":"m","prompt":"old"}\n```'
        for request in ('{"model":"m","prompt":"new",}', '[1]', '{"model":"m","content":[]}'):
            text = '## 请求 JSON\n```json\n' + request + '\n```\n' + example
            with self.subTest(request=request), mock.patch.object(Path, "read_text", return_value=text):
                with self.assertRaises(ValueError):
                    film.request_from_markdown(path, "image")
        fake_heading = '````md\n## 请求 JSON\n```json\n{"model":"m","prompt":"old"}\n```\n````\n'
        with mock.patch.object(Path, "read_text", return_value=fake_heading + example):
            with self.assertRaisesRegex(ValueError, "exactly one"):
                film.request_from_markdown(path, "image")

    def test_seedream_4_requires_its_own_size_and_format_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = "doubao-seedream-4-0-20260415"
            select_models(root, image=(model,))
            body = {"model": model, "prompt": "角色参考图", "watermark": False}
            with self.assertRaisesRegex(film.NotSubmitted, "size explicitly"):
                film.plan_request(body, "image", root)
            with self.assertRaisesRegex(film.NotSubmitted, "size must be"):
                film.plan_request(dict(body, size="1.5K"), "image", root)
            with self.assertRaisesRegex(film.NotSubmitted, "output_format"):
                film.plan_request(dict(body, size="2048x1152", output_format="png"), "image", root)
            self.assertEqual(film.plan_request(dict(body, size="2048x1152"), "image", root)["route"], "api")

    def test_partial_image_keeps_response_slot_and_actual_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = {"response": {"submit_response": {"data": [{"error": {"code": "excluded"}},
                     {"b64_json": "/9j/dGVzdA==", "output_format": "png"}]}}}
            film.finish_image(entry, "C01", root, root)
            result = root / "C01-02.jpg"
            self.assertEqual(entry["status"], "partial")
            self.assertEqual(entry["image_failed_indices"], [1])
            self.assertFalse((root / "C01.png").exists())
            self.assertEqual(entry["saved_file_sha256"], {str(result): film.file_sha256(result)})
            self.assertTrue(film.outputs_exist(entry))

    def test_expired_is_terminal_and_stored_success_beats_query_failure(self):
        ledger = mock.Mock()
        entry = {"status": "submitted"}
        with mock.patch.object(film, "invoke", return_value={"status": "expired"}):
            film.query_task("task", {}, entry, ledger, Path.cwd(), Path("shot.md"))
        self.assertEqual(entry["status"], "expired")
        self.assertIn(entry["status"], film.TERMINAL_STATUSES)
        known = {"status": "succeeded", "video_url": "https://example.invalid/clip"}
        entry = {"status": "download_failed", "response": {"task_query": known}}
        with mock.patch.object(film, "download_video_result", side_effect=OSError("locked")) as recover, \
                mock.patch.object(film, "invoke", side_effect=OSError("offline")):
            film.query_task("task", {}, entry, ledger, Path.cwd(), Path("shot.md"))
        self.assertIs(recover.call_args.args[1], known)
        self.assertEqual(entry["status"], "download_failed")
        self.assertEqual(entry["response"]["task_query"], known)

    def test_historical_recovery_uses_separate_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "C01.png"
            target.write_bytes(b"newer")
            old = {"record_id": "a1", "saved_files": [str(target)], "saved_file_sha256": {str(target): "old"}}
            ledger = mock.Mock(entries={"a1": {"start": 1, "entry": old},
                                       "b2": {"start": 2, "entry": {"record_id": "b2", "status": "completed"}}})
            film.protect_recovery_destination(old, ledger, root)
            self.assertEqual(Path(old["recovery_dir"]), root / "back" / "recovered" / "a1")
            self.assertEqual(target.read_bytes(), b"newer")

    def test_missing_pillow_never_downloads_or_reports_relay_complete(self):
        entry = {"return_last_frame": True}
        data = {"video_url": "https://example.invalid/clip", "last_frame_url": "https://example.invalid/tail"}
        with mock.patch.dict(sys.modules, {"PIL": None}), mock.patch.object(film, "download") as download:
            film.finish_video(entry, data, Path.cwd(), Path("shot.md"))
        download.assert_not_called()
        self.assertEqual(entry["status"], "download_failed")
        self.assertIn("Pillow", entry["error"])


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

    def test_atomic_write_refuses_when_another_writer_holds_the_path_lock(self):
        self.path.write_bytes(b"original")
        lock = self.path.with_name(self.path.name + ".arkcli.lock")
        lock.write_text(str(os.getpid()) + " held", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "Concurrent write in progress"):
            film.atomic_write(self.path, "runner update", expected_bytes=b"original")
        self.assertEqual(self.path.read_bytes(), b"original")
        self.assertTrue(lock.exists())

    def test_atomic_write_recovers_a_lock_left_by_a_dead_process(self):
        self.path.write_bytes(b"original")
        lock = self.path.with_name(self.path.name + ".arkcli.lock")
        lock.write_text(str(os.getpid()) + " stale", encoding="utf-8")
        with mock.patch.object(film, "process_is_alive", return_value=False):
            film.atomic_write(self.path, "runner update", expected_bytes=b"original")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "runner update")
        self.assertFalse(lock.exists())

    def test_lock_metadata_failure_cleans_up_lock_file(self):
        target = Path(self.temp.name) / "target.md"
        target.write_bytes(b"original")
        lock = target.with_name(target.name + ".arkcli.lock")
        with mock.patch.object(film.os, "write", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                film.atomic_write(target, "new")
        self.assertFalse(lock.exists())
        self.assertEqual(target.read_bytes(), b"original")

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
        self.assertIn("## 生成记录", content)
        self.assertNotIn("## Ark 生成记录", content)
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

    def test_first_record_replaces_the_template_placeholder_but_not_the_review_section(self):
        path = Path(self.temp.name) / "shot.md"
        path.write_text(
            "# Shot\n\n## 视频提示词\n\n提示词\n\n## 请求 JSON\n\n```json\n{\"model\": \"m\"}\n```\n\n"
            "## 生成记录\n\n" + RECORD_SKELETON + "\n## 媒体验收\n\n尚无生成记录。\n", encoding="utf-8")
        with film.MarkdownLedger(path) as ledger:
            ledger.save(self.entry())
        content = path.read_text(encoding="utf-8")
        self.assertEqual(content.count("尚无生成记录。"), 1)  # the review section keeps its own placeholder
        self.assertNotIn("| 时间 | 请求 | 响应 | 状态 |", content)
        self.assertLess(content.index("</table>"), content.index("## 媒体验收"))
        self.assertIn('{"model": "m"}', content)
        self.assertNotIn("ARKCLI_GENERATION", content.split("## 媒体验收")[1])
        for other in ("尚无生成记录。\n", "No generation records yet.\n"):
            path.write_text("# Shot\n\n## 生成记录\n\n" + other, encoding="utf-8")
            with film.MarkdownLedger(path) as ledger:
                ledger.save(self.entry())
            self.assertNotIn("records yet", path.read_text(encoding="utf-8"))
            self.assertNotIn("尚无生成记录", path.read_text(encoding="utf-8"))

    def test_notes_written_into_the_records_section_are_kept(self):
        self.path.write_text("# Shot\n\n## 生成记录\n\n人工备注：这一镜返修过两次。\n", encoding="utf-8")
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(self.entry())
            ledger.save(dict(self.entry(), record_id="22345678-1234-1234-1234-123456789abc"))
        content = self.path.read_text(encoding="utf-8")
        self.assertEqual(content.count("人工备注：这一镜返修过两次。"), 1)
        self.assertEqual(content.count("<table>"), 1)

    def test_each_execution_is_one_row_of_a_single_horizontal_table(self):
        first = self.entry()
        second = dict(self.entry(), record_id="22345678-1234-1234-1234-123456789abc", generation_number="2",
                      response={"id": "cgt-2"}, status="submitted")
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(first)
            ledger.save(second)
            first.update(status="completed", response={"video_url": "https://example.invalid/v.mp4"})
            ledger.save(first)  # polling updates its own row instead of adding one
        content = self.path.read_text(encoding="utf-8")
        self.assertEqual(content.count("<table>"), 1)
        self.assertEqual(content.count(RECORD_HEADER), 1)
        rows = ROWS(content)
        self.assertEqual([row.count("第 1 次生成") for row in rows], [1, 0])
        self.assertEqual([row.count("第 2 次生成") for row in rows], [0, 1])
        self.assertIn("<td>completed<br><details><summary>查看状态 JSON</summary>", rows[0])
        self.assertIn('"id": "cgt-2"', rows[1])
        self.assertIn("<td>submitted<br><details><summary>查看状态 JSON</summary>", rows[1])
        self.assertTrue(rows[1].endswith("</pre></details></td></tr>"))
        self.assertTrue(rows[0].index("查看请求 JSON") < rows[0].index("查看响应 JSON") < rows[0].index("查看状态 JSON"))
        # One HTML block: a blank line inside the table would end it and expose the JSON as Markdown.
        self.assertNotIn("\n\n", content[content.index("<table>"):content.index("</table>")])
        with film.MarkdownLedger(self.path) as ledger:
            stored = [item["entry"] for item in film.ledger_entries_in_order(ledger)]
        self.assertEqual([item["status"] for item in stored], ["completed", "submitted"])
        self.assertEqual(stored[0]["response"], {"video_url": "https://example.invalid/v.mp4"})

    def test_cells_show_json_as_json_without_entity_encoded_quotes(self):
        entry = self.entry()
        entry["request"] = dict(TRICKY)
        entry["error"] = "line one\nline two <script>"
        entry["status"] = "download_failed"
        row = film.record_row(entry)
        expected = json.dumps(dict(TRICKY), ensure_ascii=False, indent=2).replace("&", "&amp;").replace("<tag>", "&lt;tag&gt;")
        self.assertIn("<pre>" + expected + "</pre>", row)
        self.assertNotIn("&quot;", row)
        self.assertNotIn("&#x27;", row)
        self.assertIn("download_failed<br>line one<br>line two &lt;script&gt;", row)
        self.assertIn("无响应</td>", film.record_row(dict(entry, response=None)))
        self.assertIn("无请求</td>", film.record_row(dict(entry, request=None)))
        self.assertIn("时间未记录", film.record_row({"record_id": "x"}))
        self.assertIn("not_submitted<br>", film.record_row({"record_id": "x", "status": "not_submitted"}))

    def test_vertical_records_of_older_projects_fold_into_the_horizontal_table(self):
        old = dict(self.entry(), record_id="11111111-1111-1111-1111-111111111111", generation_number="1",
                   status="completed", task_id="task-1", response={"video_url": "https://example.invalid/old.mp4"})
        middle = dict(self.entry(), record_id="22345678-1234-1234-1234-123456789abc", generation_number="2",
                      status="failed", task_id="task-2", error="rejected by Ark")
        self.path.write_text(
            "# Shot\n\n## 视频提示词\n\n提示词\n\n## Ark 生成记录\n\n人工备注：保留我\n\n"
            + legacy_record(old) + "\n\n" + legacy_record(middle) + "\n\n## 媒体验收\n\n- 状态：待验收\n", encoding="utf-8")
        with film.MarkdownLedger(self.path) as ledger:
            self.assertEqual(len(ledger.entries), 2)  # files written by the earlier layout still load
            ledger.save(self.entry())
        content = self.path.read_text(encoding="utf-8")
        self.assertIn("## 生成记录", content)
        self.assertNotIn("## Ark 生成记录", content)
        for stale in ("### 生成记录", "记录项", "查看完整记录"):
            self.assertNotIn(stale, content)
        self.assertEqual(content.count("<table>"), 1)
        self.assertEqual(len(ROWS(content)), 3)
        self.assertLess(content.index("人工备注：保留我"), content.index("<table>"))
        self.assertLess(content.index("</table>"), content.index("## 媒体验收"))
        rows = ROWS(content)
        self.assertIn("https://example.invalid/old.mp4", rows[0])
        self.assertIn("rejected by Ark", rows[1])
        with film.MarkdownLedger(self.path) as ledger:
            stored = [item["entry"] for item in film.ledger_entries_in_order(ledger)]
        self.assertEqual([item["record_id"] for item in stored], [old["record_id"], middle["record_id"], self.entry()["record_id"]])
        self.assertEqual((stored[0]["status"], stored[0]["response"]), ("completed", old["response"]))
        self.assertEqual((stored[1]["task_id"], stored[1]["error"]), ("task-2", "rejected by Ark"))
        self.assertEqual(stored[2]["generation_number"], "1")

    def test_a_file_with_crlf_line_endings_keeps_them_and_one_table(self):
        # A project checked out by git with core.autocrlf=true, or saved by an editor that uses CRLF.
        second = dict(self.entry(), record_id="22345678-1234-1234-1234-123456789abc", generation_number="2")
        self.path.write_bytes("# Shot\r\n\r\n## 生成记录\r\n\r\n人工备注：保留\r\n\r\n## 媒体验收\r\n\r\n- 状态：待验收\r\n".encode("utf-8"))
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(self.entry())
            raw = self.path.read_bytes()
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))  # every line, the rows of the table included
            ledger.save(second)
            raw = self.path.read_bytes()
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        content = raw.decode("utf-8")
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(content.count("<table>"), 1)
        self.assertEqual(len(ROWS(content)), 2)
        self.assertLess(content.index("人工备注：保留"), content.index("<table>"))
        self.assertLess(content.index("</table>"), content.index("## 媒体验收"))
        self.assertNotIn("\n\n", content[content.index("<table>"):content.index("</table>")])

    def test_blank_lines_and_notes_inside_the_table_frame_do_not_break_it(self):
        first = self.entry()
        second = dict(self.entry(), record_id="22345678-1234-1234-1234-123456789abc", generation_number="2")
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(first)
            ledger.save(second)
        text = self.path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        edited = text.replace("<tbody>\n<!--", "<tbody>\n\n备注：写在表格里面。\n<!--", 1)
        edited = re.sub(r"(:END -->\n)(?=</tbody>)", r"\1\n\1备注：最后一行后面的一句。\n", edited, count=1)
        self.assertNotEqual(edited, text)
        self.path.write_bytes(edited.encode("utf-8"))
        with film.MarkdownLedger(self.path) as ledger:
            self.assertEqual(len(ledger.entries), 2)
            ledger.save(dict(self.entry(), record_id="33345678-1234-1234-1234-123456789abc", generation_number="3"))
        content = self.path.read_bytes().decode("utf-8")
        self.assertNotIn("\r\n", content)  # a file written with LF stays LF
        for tag in ("<table>", "</table>", "<tbody>", "</tbody>", "<thead>"):
            self.assertEqual(content.count(tag), 1, tag)
        self.assertEqual(len(ROWS(content)), 3)
        table = content[content.index("<table>"):content.index("</table>")]
        self.assertNotIn("\n\n", table)  # one HTML block; a blank line would expose the rows as Markdown
        self.assertEqual(content.count("备注：写在表格里面。"), 1)
        self.assertEqual(content.count("备注：最后一行后面的一句。"), 1)
        self.assertLess(content.index("备注：写在表格里面。"), content.index("<table>"))
        self.assertGreater(content.index("备注：最后一行后面的一句。"), content.index("</table>"))

    def test_a_table_of_the_users_own_above_the_records_is_left_alone(self):
        first, second = self.entry(), self.entry()
        second["record_id"] = "22345678-1234-1234-1234-123456789abc"
        self.path.write_bytes(("# Shot\n\n## 自查\n\n<table>\n<tr><td>自查项</td></tr>\n</table>\n\n## 生成记录\n\n"
                               + legacy_record(first) + "\n" + legacy_record(second)).encode("utf-8"))
        with film.MarkdownLedger(self.path) as ledger:
            self.assertEqual(len(ledger.entries), 2)
            ledger.save(second)
        content = self.path.read_bytes().decode("utf-8")
        self.assertIn("<table>\n<tr><td>自查项</td></tr>\n</table>\n\n## 生成记录\n\n<table>", content)
        self.assertEqual(content.count("<table>"), 2)
        self.assertEqual(len(ROWS(content[content.index("## 生成记录"):])), 2)

    def test_notes_next_to_the_placeholder_table_keep_their_place(self):
        self.path.write_bytes(("## 生成记录\n\n人工备注：先出一版看构图。\n\n" + RECORD_SKELETON).encode("utf-8"))
        with film.MarkdownLedger(self.path) as ledger:
            ledger.save(self.entry())
        content = self.path.read_bytes().decode("utf-8")
        self.assertNotIn("尚无生成记录", content)  # the empty table gives way to the real rows
        self.assertNotIn("| 时间 | 请求 | 响应 | 状态 |", content)
        self.assertLess(content.index("人工备注：先出一版看构图。"), content.index("<table>"))
        self.assertEqual(len(ROWS(content)), 1)

    def test_task_exit_codes_report_failures_and_pending_states(self):
        self.assertEqual(film.task_exit_code("completed"), 0)
        for status in ("failed", "cancelled", "expired", "partial", "download_failed", "not_submitted", "abandoned"):
            self.assertEqual(film.task_exit_code(status), 1)
        self.assertEqual(film.task_exit_code("unknown_or_running"), 2)

    def test_only_resolved_records_stop_blocking(self):
        ledger = film.MarkdownLedger(self.path)
        for status in ("completed", "partial", "failed", "cancelled", "expired", "not_submitted", "abandoned"):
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
        record = {"saved_files": [str(artifact)], "saved_file_sha256": {str(artifact): film.file_sha256(artifact)}}
        self.assertTrue(film.outputs_exist(record))
        artifact.write_bytes(b"newer")
        self.assertFalse(film.outputs_exist(record))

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
            self.assertEqual(Path(written[task_data["last_frame_url"]]).parent, Path(self.temp.name) / expected / "frames")
            self.assertEqual(Path(written[task_data["video_url"]]).parent, Path(self.temp.name) / "video")
            self.assertTrue((Path(self.temp.name) / "video" / "shot.mp4").is_file())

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
        select_models(self.project)

    def text(self, prompt="镜头"):
        return {"type": "text", "text": prompt}

    def media(self, item_type, url, role):
        return {"type": item_type, item_type: {"url": url}, "role": role}

    def test_only_a_model_the_user_selected_is_ever_planned(self):
        body = {"model": "m", "content": [self.text()], "watermark": False}
        for kind, model in (("video", "doubao-seedance-2-6-261215"), ("image", "ep-9"), ("image", "doubao-seedream-5-5-261028")):
            with self.subTest(kind=kind, model=model), self.assertRaisesRegex(film.ModelNotSelected, "not among the " + kind):
                film.plan_request(dict(body, model=model) if kind == "video" else {"model": model, "prompt": "图"}, kind, self.project)
        path = film.model_selection_path(self.project)
        for content in (b'{"models": []}', b"\xff"):
            path.write_bytes(content)
            with self.subTest(content=content), self.assertRaisesRegex(film.ModelNotSelected, "model selection"):
                film.plan_request(body, "video", self.project)  # a broken selection never falls back to any model
        self.assertIsInstance(film.ModelNotSelected("x"), film.NotSubmitted)

    def test_a_selected_model_runs_on_the_profile_it_is_selected_on(self):
        body = {"model": "m", "content": [self.text()], "watermark": False}
        self.assertEqual(film.plan_request(body, "video", self.project)["argv"][:2], ["api", CREATE])  # unbound: as called
        select_models(self.project, profiles={"m": "film-team"})
        for given in (None, "film-team"):
            plan = film.plan_request(body, "video", self.project, profile=given)
            self.assertEqual((plan["profile"], plan["argv"][:2]), ("film-team", ["--profile", "film-team"]))
        local = dict(body, content=[self.text(), self.media("image_url", "@reference/characters/C01.png", "reference_image")])
        self.assertEqual(film.plan_request(local, "video", self.project)["argv"][:4], ["+gen", "--profile", "film-team", "--model"])
        with self.assertRaisesRegex(film.ModelNotSelected, "was selected on profile 'film-team', not 'other'"):
            film.plan_request(body, "video", self.project, profile="other")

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
        self.assertEqual(argv[argv.index("--input") + 1], "reference_image:@" + str(self.image.resolve()).replace("\\", "/"))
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
        self.assertEqual(argv[argv.index("--input") + 1], "@" + str(self.image.resolve()).replace("\\", "/"))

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
        self.assertEqual(inputs[0], "@" + str(self.image.resolve()).replace("\\", "/"))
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
        self.assertEqual(classify("file:///" + str(self.image.resolve()).replace("\\", "/"))[0], "local")
        outside = Path(self.temp.name) / "outside.png"
        outside.write_bytes(b"outside")
        for value in (str(outside), "@../outside.png", outside.as_uri()):
            with self.subTest(value=value), self.assertRaisesRegex(film.NotSubmitted, "outside the project"):
                classify(value)
        symlink = self.project / "reference" / "characters" / "outside.png"
        try:
            symlink.symlink_to(outside)
        except OSError:
            pass  # symlink creation may be disabled on Windows; regular traversal and absolute paths are still covered
        else:
            with self.assertRaisesRegex(film.NotSubmitted, "outside the project"):
                classify("@reference/characters/outside.png")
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
        select_models(self.project)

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
            elif dest.name.startswith(".ark-film-image-"):
                dest.write_bytes(b"\x89PNG\r\n\x1a\n" + url.encode("utf-8"))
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

    def shot(self, body, name="EP001-S001-001.md", legacy=False):
        # Real preflight fixtures keep transport tests representative of a reviewed project.
        (self.project / "assets" / "character.md").write_text("## C01 林云舟\n", encoding="utf-8")
        script = self.project / "screenplay" / "episode-001.md"
        script.parent.mkdir(exist_ok=True)
        script.write_text("## EP001-S001 外景·街口·清晨\n", encoding="utf-8")
        body.setdefault("duration", 5)
        mode = "reference" if any(item.get("type") in ("image_url", "audio_url", "video_url") for item in body["content"]) else "normal"
        evidence = (f"- 时长核验：已核验 | m | {mode} | 4-30 秒 | https://ark.volcengine.com/region:cn-beijing/docs/create-video-generation-task-api | 2026-12-23\n"
                    if body["model"] == "m" else "")
        extra = ("- 剧本：`screenplay/episode-001.md` / EP001-S001\n"
                 f"- 时长：{body['duration']} 秒\n" + evidence +
                 "- 资产：`assets/character.md` / [C01]\n"
                 + ("" if legacy else binding_tables(body)) +
                 "## 汇合门\n\n| 检查项 | 结论 |\n|---|---|\n"
                 "| 参考图 | 通过 |\n| 角色音色 | 通过 |\n| 提示词与请求 JSON | 通过 |\n| 接力 | 不适用 |\n\n")
        path = write_request(self.project / "storyboard" / name, body, extra=extra,
                             prompt_heading="## 对应的全部提示词内容" if legacy else "## 视频提示词")
        prompt = next(item["text"] for item in body["content"] if item.get("type") == "text")
        path.write_text(path.read_text(encoding="utf-8").replace("当前提示词。", "[SEEDANCE]提示词：" + prompt), encoding="utf-8")
        return path

    def image_md(self, body, name="C01.md", extra=""):
        return write_request(self.project / "reference" / "characters" / name, body, prompt_heading="## 提示词", extra=extra)

    def test_a_model_the_user_has_not_selected_never_reaches_arkcli(self):
        shot = self.shot({"model": "doubao-seedance-2-6-261215", "content": [{"type": "text", "text": "镜头"}], "watermark": False})
        before = shot.read_text(encoding="utf-8")
        for flags, stream, expected in (((), "output", "ROUTE ERROR: model"), (("--dry-run",), "errors", "error: model"),
                                        (("--confirm",), "errors", "error: video preflight blocked submission. [model_selection]")):
            code, output, errors = self.run_main([str(shot), "--kind", "video"] + list(flags))
            self.assertEqual((code, self.calls), (1, []), flags)
            self.assertIn(expected, locals()[stream])
            self.assertIn("is not among the video models the user selected (m, ep-1)", output + errors)
            self.assertIn("ark_film_models.py select", output + errors)
        self.assertEqual(shot.read_text(encoding="utf-8"), before)  # a refused request leaves no record

    def test_without_a_recorded_selection_nothing_is_submitted(self):
        film.model_selection_path(self.project).unlink()
        shot = self.shot({"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False})
        markdown = self.image_md(self.IMAGE_BODY)
        for args in ([str(shot), "--kind", "video", "--confirm"], [str(markdown), "--kind", "image", "--confirm"],
                     [str(markdown), "--kind", "image", "--dry-run"]):
            code, output, errors = self.run_main(args)
            self.assertEqual((code, self.calls), (1, []), args)
            self.assertIn("no video model has been selected" if "video" in args else "no image model has been selected", errors)
        self.assertEqual(self.records(markdown), [])

    def test_the_selected_models_profile_is_applied_to_the_call_and_the_record(self):
        select_models(self.project, profiles={"m": "film-team"})
        body = {"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False}
        shot = self.shot(body)
        done = [{"id": "cgt-p"}, {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"}]
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], done)
        self.assertEqual((code, self.calls[0][:2]), (0, ["--profile", "film-team"]))  # no --profile was given
        [record] = self.records(shot)
        self.assertEqual(record["profile"], "film-team")
        Path(record["saved_files"][0]).unlink()
        self.calls.clear()
        code, output, _ = self.run_main([str(shot), "--kind", "video"])
        self.assertEqual((code, self.calls), (0, []))  # the offline preview only reports it
        self.assertIn("profile=film-team", output)
        other = self.shot(body, name="EP001-S001-002.md")
        code, _, errors = self.run_main([str(other), "--kind", "video", "--confirm", "--profile", "film-other"], done)
        self.assertEqual((code, self.calls), (1, []))  # another profile would mean another account or billing
        self.assertIn("was selected on profile 'film-team', not 'film-other'", errors)
        self.assertEqual(self.records(other), [])

    def test_storyboard_video_lands_in_project_video_and_frames(self):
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
        self.assertTrue((self.project / "reference" / "frames" / "EP001-S001-001-L.png").is_file())
        self.assertFalse((self.project / "storyboard" / "video").exists())
        [record] = self.records(shot)
        self.assertEqual(record["status"], "completed")
        self.assertEqual(record["task_id"], "cgt-1")
        self.assertEqual(record["route"], "api")
        self.assertSamePaths(record["project_root"], self.project)
        self.assertSamePaths(record["saved_files"], [self.project / "video" / "EP001-S001-001.mp4",
                                                     self.project / "reference" / "frames" / "EP001-S001-001-L.png"])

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
        calls_before = len(self.calls)
        code, _, errors = self.run_main(["--record-md", str(shot), "--resume-task", "cgt-profile", "--confirm"])
        self.assertEqual(code, 0, errors)
        self.assertEqual(len(self.calls), calls_before)  # saved success URLs can still work
        Path(record["saved_files"][0]).unlink()
        code, _, errors = self.run_main(["--record-md", str(shot), "--resume-task", "cgt-profile",
                                         "--profile", "film-override", "--confirm"])
        self.assertEqual(code, 1, errors)
        self.assertIn("original generation profile", errors)
        self.assertEqual(len(self.calls), calls_before)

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

    def test_image_failure_of_unknown_cause_blocks_a_retry(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [film.CliFailure("exit=1; type=error; reset")])
        self.assertEqual(code, 1)
        self.assertEqual(self.records(markdown)[0]["status"], "unknown_or_running")
        self.assertEqual(film.task_exit_code("unknown_or_running"), 2)

    IMAGE_BODY = {"model": "m", "prompt": "定妆图 | 细节", "size": "1.5K", "output_format": "png", "watermark": False}
    IMAGE_RESULT = {"data": [{"url": "https://example.invalid/c01.png"}]}

    def asset_file(self, entry="- 媒体状态：描述已定，参考图待制作与验收。\n- 生成记录：\n\n" + RECORD_SKELETON, key="C01"):
        """assets/character.md with an unrelated entry first and the image's own entry after it."""
        path = self.project / "assets" / "character.md"
        path.write_text("# 资产库\n\n## C00 群演\n\n- 用途：Seedream 群演\n\n- 媒体状态：不需要参考图\n\n"
                        f"## {key} 林云舟\n\n- 用途：Seedream 角色三视图\n- [SEEDREAM]提示词：三视图……\n" + entry, encoding="utf-8")
        return path

    def test_image_records_are_copied_into_their_asset_entry(self):
        assets = self.asset_file()
        markdown = self.image_md(self.IMAGE_BODY, extra=ASSET_SOURCES)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        before, own = assets.read_text(encoding="utf-8").split("## C01 林云舟")
        self.assertNotIn("<table>", before)  # the other entry is left alone
        self.assertNotIn("尚无生成记录", own)
        self.assertLess(own.index("- 媒体状态："), own.index("- 生成记录："))
        self.assertLess(own.index("- 生成记录："), own.index(film.ASSET_RECORDS_START))
        self.assertEqual(len(ROWS(own)), 1)
        self.assertIn("completed<br>", own)
        self.assertIn('"prompt": "定妆图 | 细节",', own)  # the request as JSON, pipe and all
        self.assertNotIn("ARKCLI_DATA", own)  # machine data stays with the image Markdown
        self.assertNotIn("ARKCLI_GENERATION", own)
        self.assertFalse((self.project / "assets" / "props.md").exists())  # the costume is not what was generated
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm", "--regenerate"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        self.assertEqual(len(ROWS(assets.read_text(encoding="utf-8").split("## C01 林云舟")[1])), 2)  # one more run, one more row
        # A copy that went missing is rebuilt from the image Markdown by the next run.
        text = assets.read_text(encoding="utf-8")
        assets.write_text(re.sub(re.escape(film.ASSET_RECORDS_START) + ".*?" + re.escape(film.ASSET_RECORDS_END), "", text, flags=re.S), encoding="utf-8")
        self.assertEqual(len(ROWS(assets.read_text(encoding="utf-8"))), 0)
        code, _, errors = self.run_main(["--record-md", str(markdown), "--resume-record", self.records(markdown)[1]["record_id"], "--confirm"])
        self.assertEqual(code, 0, errors)
        self.assertEqual(len(ROWS(assets.read_text(encoding="utf-8"))), 2)

    def test_adjacent_markdown_table_after_the_empty_records_table_is_preserved(self):
        entry = ("- 媒体状态：描述已定，参考图待制作。\n- 生成记录：\n\n" + RECORD_SKELETON
                 + "| 名称 | 状态 |\n|---|---|\n| 道具 | 完好 |\n")
        assets = self.asset_file(entry=entry)
        markdown = self.image_md(self.IMAGE_BODY, extra=ASSET_SOURCES)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        text = assets.read_text(encoding="utf-8").split("## C01 林云舟")[1]
        self.assertIn("| 名称 | 状态 |\n|---|---|\n| 道具 | 完好 |", text)
        self.assertEqual(len(ROWS(text)), 1)

    def test_the_copied_table_keeps_the_line_endings_of_the_asset_file(self):
        assets = self.asset_file()
        assets.write_bytes(assets.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        markdown = self.image_md(self.IMAGE_BODY, extra=ASSET_SOURCES)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        raw = assets.read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))  # the asset file keeps its own line endings
        self.assertIn(film.ASSET_RECORDS_START.encode("utf-8") + b"\r\n<table>\r\n<thead>", raw)
        self.assertEqual(len(ROWS(raw.decode("utf-8"))), 1)

    def test_variant_images_report_to_the_asset_they_belong_to(self):
        assets = self.asset_file(entry="")  # an entry written before the record table existed
        costume = self.project / "assets" / "props.md"
        costume.write_text("## P010 校服\n\n- 用途：服装\n", encoding="utf-8")
        markdown = self.image_md(self.IMAGE_BODY, name="C01-表情.md", extra=ASSET_SOURCES)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        text = assets.read_text(encoding="utf-8")
        self.assertIn("- 生成记录：\n\n" + film.ASSET_RECORDS_START, text.split("## C01 林云舟")[1])
        self.assertNotIn("<table>", text.split("## C01 林云舟")[0])
        self.assertNotIn("<table>", costume.read_text(encoding="utf-8"))

    def test_records_from_separate_variant_markdowns_are_merged_into_the_asset_copy(self):
        assets = self.asset_file()
        base = self.image_md(self.IMAGE_BODY, name="C01.md", extra=ASSET_SOURCES)
        variant = self.image_md(self.IMAGE_BODY, name="C01-表情.md", extra=ASSET_SOURCES)
        for markdown in (base, variant):
            code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
            self.assertEqual(code, 0, errors)
        records = self.records(base) + self.records(variant)
        asset_text = assets.read_text(encoding="utf-8")
        self.assertEqual(len(ROWS(asset_text.split("## C01 林云舟")[1])), 2)
        for record in records:
            self.assertIn(record["record_id"], asset_text)

    def test_costume_reference_does_not_make_character_records_belong_to_costume(self):
        character = self.asset_file()
        costume = self.project / "assets" / "props.md"
        costume.write_text("## P010 校服\n\n- 用途：服装\n- 生成记录：\n\n" + RECORD_SKELETON, encoding="utf-8")
        base = self.image_md(self.IMAGE_BODY, name="C01.md", extra=ASSET_SOURCES)
        outfit = self.image_md(self.IMAGE_BODY, name="P010.md", extra=ASSET_SOURCES)
        for markdown in (base, outfit):
            code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
            self.assertEqual(code, 0, errors)
        character_text = character.read_text(encoding="utf-8")
        costume_text = costume.read_text(encoding="utf-8")
        self.assertEqual(len(ROWS(character_text.split("## C01 林云舟")[1])), 1)
        self.assertEqual(len(ROWS(costume_text.split("## P010 校服")[1])), 1)
        self.assertNotIn(self.records(base)[0]["record_id"], costume_text)
        self.assertNotIn(self.records(outfit)[0]["record_id"], character_text)

    def test_corrupt_owned_variant_keeps_existing_asset_copy(self):
        assets = self.asset_file()
        base = self.image_md(self.IMAGE_BODY, name="C01.md", extra=ASSET_SOURCES)
        code, _, errors = self.run_main([str(base), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        before = assets.read_bytes()
        variant = self.image_md(self.IMAGE_BODY, name="C01-表情.md", extra=ASSET_SOURCES)
        # A malformed sibling ledger must fail closed without replacing the prior complete copy.
        variant.write_text(variant.read_text("utf-8") + "\n<!-- ARKCLI_GENERATION:broken:START -->\n", encoding="utf-8")
        current = self.image_md(self.IMAGE_BODY, name="C01-正面.md", extra=ASSET_SOURCES)
        code, _, warnings = self.run_main([str(current), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, warnings)
        self.assertIn("kept the asset copy unchanged", warnings)
        self.assertEqual(assets.read_bytes(), before)

    def test_a_failed_copy_into_the_asset_file_is_only_a_warning(self):
        markdown = self.image_md(self.IMAGE_BODY, extra=ASSET_SOURCES)
        path = self.asset_file(key="C09")  # does not hold the image's entry
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        self.assertIn("WARNING: generation records were not copied into the asset Markdown: asset entry C01 was not found", errors)
        path.unlink()
        path.mkdir()  # cannot be read as a file
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm", "--regenerate"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        self.assertIn("WARNING: generation records were not copied into the asset Markdown", errors)
        self.assertEqual([item["status"] for item in self.records(markdown)], ["completed", "completed"])  # both runs are still on record

    def test_asset_sources_outside_the_project_are_never_written(self):
        outside = Path(self.temp.name) / "escape.md"
        outside.write_text("## C01 林云舟\n", encoding="utf-8")
        markdown = self.image_md(self.IMAGE_BODY, extra="- 资产来源：`../escape.md` / [C01]\n\n")
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        self.assertIn("outside the project", errors)
        self.assertEqual(outside.read_text(encoding="utf-8"), "## C01 林云舟\n")

    def test_unmatched_image_stem_is_not_assigned_to_first_declared_asset(self):
        character = self.asset_file()
        props = self.project / "assets" / "props.md"
        props.write_text("## P010 校服\n\n- 用途：服装\n", encoding="utf-8")
        markdown = self.image_md(
            self.IMAGE_BODY, name="unmatched-view.md",
            extra="- 资产来源：`assets/character.md` / [C01]；服装：`assets/props.md` / [P010]\n\n")
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        self.assertNotIn(film.ASSET_RECORDS_START, character.read_text(encoding="utf-8"))
        self.assertNotIn(film.ASSET_RECORDS_START, props.read_text(encoding="utf-8"))

    def test_images_that_are_not_an_asset_have_nothing_to_copy(self):
        markdown = self.image_md(self.IMAGE_BODY)
        code, _, errors = self.run_main([str(markdown), "--kind", "image", "--confirm"], [self.IMAGE_RESULT])
        self.assertEqual(code, 0, errors)
        self.assertEqual(list((self.project / "assets").iterdir()), [])

    def test_video_records_stay_in_the_storyboard_as_rows(self):
        shot = self.shot({"model": "m", "content": [{"type": "text", "text": "镜头"}], "watermark": False})
        assets = self.project / "assets" / "character.md"
        before = assets.read_bytes()
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], [
            {"id": "cgt-1"}, {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"}])
        self.assertEqual(code, 0, errors)
        self.assertEqual(assets.read_bytes(), before)
        content = shot.read_text(encoding="utf-8")
        self.assertIn(RECORD_HEADER, content)
        self.assertEqual(len(ROWS(content)), 1)  # submitting, submitted and polled states share one row
        self.assertIn("cgt-1", content)
        self.assertNotIn("| 时间 | 请求 | 响应 | 状态 |", content)

    def test_regeneration_backs_up_the_previous_image_under_back(self):
        body = {"model": "m", "prompt": "定妆图", "size": "1.5K", "output_format": "png", "watermark": False}
        markdown = self.image_md(body)
        target = self.project / "reference" / "characters" / "C01.png"
        target.write_bytes(b"older")
        result = {"data": [{"url": "https://example.invalid/c01.png"}]}
        code, _, _ = self.run_main([str(markdown), "--kind", "image", "--confirm"], [result])
        self.assertEqual(code, 0)
        self.assertEqual(film.image_encoding(target), "png")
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
            f"| 林云舟 | speaker | 中低音 | `tones/林云舟.mp3` | v1 · 已确认 · sha256={film.file_sha256(tone)} |\n", encoding="utf-8")
        image = self.project / "reference" / "characters" / "C01.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"png-bytes")
        image.with_suffix(".md").write_text(
            f"- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n- 文件指纹：{film.file_sha256(image)}\n", encoding="utf-8")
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

    def test_out_of_range_shot_is_blocked_before_cli_or_record_creation(self):
        model = "doubao-seedance-2-5-flash-261115"
        select_models(self.project, video=(model,))
        shot = self.shot({"model": model, "duration": 31, "content": [{"type": "text", "text": "0s-31s：镜头"}],
                          "watermark": False})
        before = shot.read_bytes()
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"])
        self.assertEqual((code, self.calls), (1, []))
        self.assertIn("[video_duration]", errors)
        self.assertEqual(shot.read_bytes(), before)

    def reviewed_image(self):
        image = self.project / "reference" / "characters" / "C01.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"png-bytes")
        image.with_suffix(".md").write_text(
            f"- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n- 文件指纹：{film.file_sha256(image)}\n", encoding="utf-8")
        return {"model": "m", "content": [
            {"type": "text", "text": "林云舟站在街口。"},
            {"type": "image_url", "image_url": {"url": "@reference/characters/C01.png"}, "role": "reference_image"},
        ], "watermark": False}

    def test_legacy_shot_format_still_passes_the_submission_preflight(self):
        shot = self.shot(self.reviewed_image(), legacy=True)
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"], [
            {"task_id": "cgt-legacy", "status": "queued"}, {"status": "succeeded", "video_url": "https://example.invalid/v.mp4"}])
        self.assertEqual(code, 0, errors)
        self.assertEqual(self.calls[0][0], "+gen")

    def test_new_format_shot_without_binding_table_is_blocked(self):
        shot = self.shot(self.reviewed_image())
        row = "| 图片1 | C01 | 参考素材 | `@reference/characters/C01.png` | reference_image | 外观基准 |\n"
        shot.write_text(shot.read_text(encoding="utf-8").replace(row, ""), encoding="utf-8")
        before = shot.read_bytes()
        code, _, errors = self.run_main([str(shot), "--kind", "video", "--confirm"])
        self.assertEqual(code, 1)
        self.assertIn("binding_missing", errors)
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
