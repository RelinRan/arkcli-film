import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
spec = importlib.util.spec_from_file_location("ark_film_preflight", SCRIPTS / "ark_film_preflight.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.write("assets/character.md", "## C01 林云舟\n")
        self.write("screenplay/episode-001.md", "## EP001-S001 外景·街口·清晨\n")
        self.body = {"model": "model-test", "content": [{"type": "text", "text": "林云舟站在街口，画面无字幕。"}], "watermark": False}
        self.shot = self.root / "storyboard/EP001-S001-002.md"
        self.refresh()

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def refresh(self, gate="通过", extra="", relay="不适用"):
        prompt = self.body["content"][0]["text"]
        self.write(self.shot.relative_to(self.root), (
            "# EP001-S001-002\n- 剧本：`screenplay/episode-001.md` / EP001-S001\n"
            "- 资产：`assets/character.md` / [C01]\n- 接力：" + relay + "\n"
            "## 对应的全部提示词内容\n\n[SEEDANCE]提示词：" + prompt + "\n\n"
            "## 请求 JSON\n```json\n" + json.dumps(self.body, ensure_ascii=False) + "\n```\n"
            "## 汇合门\n| 检查项 | 结论 |\n|---|---|\n"
            f"| 参考图 | {gate} |\n| 角色音色 | {gate} |\n| 提示词与请求 JSON | {gate} |\n| 接力 | {gate} |\n"
            "## Ark 生成记录\n" + extra))

    def media(self, kind="image", role=None, url=None):
        field = kind + "_url"
        self.body["content"].append({"type": field, field: {"url": url or "@reference/characters/C01.png"},
                                      "role": role or {"image": "reference_image", "audio": "reference_audio"}[kind]})
        self.refresh()

    def image(self, reviewed=True):
        self.write("reference/characters/C01.png", b"test-image")
        self.write("reference/characters/C01.md", "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：" + ("已验收" if reviewed else "待生成") + "\n")
        self.media()

    def audio(self, note="v1 · 已确认", path="tones/林云舟.mp3"):
        self.body["content"][0]["text"] = "林云舟，中低音，只参考音频1的音色。画面无字幕。"
        self.write(path, (b"\xff\xfb\x90\x64" + bytes(413)) * 230)
        self.write("tones/tones.md", "| character | speaker_id | voice_spec | tone_path | note |\n|---|---|---|---|---|\n"
                   f"| 林云舟 | test | 中低音 | `{path}` | {note} |\n")
        self.media("audio", url="@" + path)

    def check(self, **kwargs):
        return preflight.check_project(self.root, [self.shot], **kwargs)

    def codes(self):
        return {item["code"] for item in self.check()["issues"] if item["level"] == "error"}

    def test_silent_shot_needs_no_tones_directory(self):
        self.refresh(gate="不适用")
        # Prompt review is still mandatory.
        self.shot.write_text(self.shot.read_text("utf-8").replace("| 提示词与请求 JSON | 不适用 |", "| 提示词与请求 JSON | 通过 |"), encoding="utf-8")
        self.assertTrue(self.check()["ok"])
        self.assertFalse((self.root / "tones").exists())

    def test_full_project_scan_and_selected_shots_are_distinct(self):
        self.write("storyboard/incomplete.md", "# 待制作\n")
        self.assertTrue(self.check()["ok"])
        result = preflight.check_project(self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["shots_checked"], 2)

    def test_read_only_and_no_cli_resolution(self):
        film = preflight.load_sibling("ark_film_generate")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with mock.patch.object(film, "resolve_cli", side_effect=AssertionError("CLI forbidden")), \
                mock.patch.object(film, "run_cli", side_effect=AssertionError("CLI forbidden")):
            self.assertTrue(preflight.check_project(self.root, [self.shot], film=film)["ok"])
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_asset_duplicates_and_missing_ids(self):
        self.write("assets/props.md", "## C01 同名ID\n")
        self.assertIn("asset_duplicate", self.codes())
        self.write("assets/character.md", "## C09 其他角色\n")
        self.write("assets/props.md", "## P001 道具\n")
        self.assertIn("asset_source", self.codes())

    def test_missing_screenplay_and_wrong_scene(self):
        self.write("screenplay/episode-001.md", "## EP002-S001 内景\n")
        self.assertIn("screenplay_scene", self.codes())
        (self.root / "screenplay/episode-001.md").unlink()
        self.assertIn("markdown", self.codes())

    def test_prompt_divergence_and_pending_gate(self):
        self.refresh(gate="待办")
        self.shot.write_text(self.shot.read_text("utf-8").replace("[SEEDANCE]提示词：", "[SEEDANCE]提示词：不同"), encoding="utf-8")
        self.assertTrue({"prompt_mismatch", "gate_pending"}.issubset(self.codes()))

    def test_missing_local_image(self):
        self.media()
        self.assertIn("request_invalid", self.codes())

    def test_image_review_status_is_required(self):
        self.image(reviewed=False)
        self.assertIn("image_unreviewed", self.codes())
        self.write("reference/characters/C01.md", "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n")
        self.assertTrue(self.check()["ok"])

    def test_reference_sidecar_cannot_claim_another_asset(self):
        self.image()
        self.write("assets/props.md", "## P001 道具\n")
        self.write("reference/characters/C01.md", "- 来源：`assets/props.md` / [P001]\n\n## 验收\n\n- 状态：已验收\n")
        self.assertIn("image_asset_mismatch", self.codes())

    def test_confirmed_sample_and_exact_voice_spec(self):
        self.audio()
        self.assertTrue(self.check()["ok"], self.check())
        self.body["content"][0]["text"] = "林云舟，高音"
        self.refresh()
        self.assertIn("tone_prompt", self.codes())

    def test_pending_or_negated_confirmation_is_rejected(self):
        for note in ("待试听", "未确认", "已确认 · 待试听", "已确认 · 已撤销"):
            with self.subTest(note=note):
                self.body["content"] = self.body["content"][:1]
                self.audio(note=note)
                self.assertIn("tone_unconfirmed", self.codes())

    def test_duplicate_ledger_bindings_are_rejected(self):
        self.audio()
        ledger = self.root / "tones/tones.md"
        text = ledger.read_text("utf-8")
        ledger.write_text(text + text.splitlines()[-1] + "\n", encoding="utf-8")
        self.assertTrue({"tone_duplicate", "tone_binding"}.issubset(self.codes()))

    def test_corrupt_mp3_and_unbound_sample(self):
        self.audio()
        self.write("tones/林云舟.mp3", b"broken")
        self.assertIn("tone_mp3", self.codes())
        self.write("tones/tones.md", "| character | speaker_id | voice_spec | tone_path | note |\n|---|---|---|---|---|\n")
        self.assertIn("tone_binding", self.codes())

    def test_strict_frames_conflict_with_reference_audio(self):
        self.audio()
        self.image()
        self.body["content"][-1]["role"] = "first_frame"
        self.refresh()
        self.assertIn("audio_frame_conflict", self.codes())

    def test_strict_frame_alone_passes(self):
        self.image()
        self.body["content"][-1]["role"] = "first_frame"
        self.refresh()
        self.assertTrue(self.check()["ok"])

    def test_relay_requires_previous_video_and_review(self):
        previous = "EP001-S001-001"
        self.write(f"reference/relay/{previous}-L.png", b"frame")
        self.write(f"storyboard/{previous}.md", "## 媒体验收\n- 状态：待验收\n")
        self.media(url=f"@reference/relay/{previous}-L.png", role="first_frame")
        self.assertTrue({"relay_unreviewed", "relay_video"}.issubset(self.codes()))
        self.write(f"storyboard/{previous}.md", "## 媒体验收\n- 状态：已验收\n")
        self.write(f"video/{previous}.mp4", b"video")
        self.assertTrue(self.check()["ok"])

    def test_unbound_relay_and_self_dependency(self):
        self.refresh(relay="接 EP001-S001-001 尾帧（待回填）")
        self.assertIn("relay_unbound", self.codes())
        self.write(f"reference/relay/{self.shot.stem}-L.png", b"frame")
        self.media(url=f"@reference/relay/{self.shot.stem}-L.png")
        self.assertIn("relay_cycle", self.codes())

    def test_historical_ids_do_not_affect_current_sources(self):
        self.refresh(extra="- 旧稿：`assets/props.md` / [P999]\n")
        self.assertTrue(self.check()["ok"])

    def test_invalid_current_json_cannot_fall_back_to_historical_request(self):
        historical = json.dumps(self.body, ensure_ascii=False)
        text = self.shot.read_text("utf-8").replace(historical, "{invalid JSON}")
        self.shot.write_text(text + "\n## Old request\n```json\n" + historical + "\n```\n", encoding="utf-8")
        self.assertIn("request_invalid", self.codes())

    def test_invalid_json_bom_and_placeholder_fail(self):
        self.body["model"] = "[当期可调用模型]"
        self.refresh()
        self.assertIn("request_placeholder", self.codes())
        self.shot.write_bytes(b"\xef\xbb\xbf" + self.shot.read_bytes())
        self.assertIn("markdown", self.codes())

    def test_custom_asset_and_voice_paths(self):
        self.audio()
        (self.root / "assets").rename(self.root / "资产")
        (self.root / "tones/tones.md").rename(self.root / "tones/绑定.md")
        self.shot.write_text(self.shot.read_text("utf-8").replace("assets/character.md", "资产/character.md"), encoding="utf-8")
        self.assertTrue(self.check(assets_dir="资产", tones_md="tones/绑定.md")["ok"])

    def test_remote_media_remains_manual_without_fetching(self):
        self.media(url="https://example.invalid/reference.png")
        report = self.check()
        self.assertTrue(report["ok"])
        self.assertIn("remote_review", {item["code"] for item in report["issues"]})

    def test_invalid_media_numbers_and_missing_audio_binding(self):
        self.audio()
        self.body["content"][0]["text"] = "林云舟，中低音，使用音频2。图片1是外观基准。"
        self.refresh()
        self.assertTrue({"media_index", "audio_index_binding"}.issubset(self.codes()))

    def test_incomplete_frame_mode_is_rejected(self):
        self.image()
        self.body["content"][-1]["role"] = "last_frame"
        self.refresh()
        self.assertIn("frame_mode", self.codes())

    def test_referenced_images_cannot_use_not_applicable_gate(self):
        self.image()
        self.refresh()
        self.shot.write_text(self.shot.read_text("utf-8").replace("| 参考图 | 通过 |", "| 参考图 | 不适用 |"), encoding="utf-8")
        self.assertIn("gate_required", self.codes())

    def test_copied_helpers_run_without_writing_pycache(self):
        self.audio()
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("ark_film_preflight.py", "ark_film_generate.py", "ark_film_voice.py"):
            shutil.copy2(SCRIPTS / name, scripts / name)
        before = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = subprocess.run([sys.executable, "-X", "utf8", str(scripts / "ark_film_preflight.py"),
                                 str(self.root), "--shot", str(self.shot), "--json"],
                                capture_output=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(json.loads(result.stdout)["ok"])
        self.assertEqual(before, {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_current_storyboard_template_can_be_completed(self):
        self.image()
        template = (SCRIPTS.parent / "references/templates/storyboard-shot.md").read_text("utf-8")
        request = re.search(r"```json\s*\n(.*?)\n```", template, re.S)
        self.body = json.loads(request[1])
        self.body["model"] = "model-test"
        prompt = "林云舟站在街口，画面无字幕。"
        self.body["content"][0]["text"] = prompt
        text = template[:request.start(1)] + json.dumps(self.body, ensure_ascii=False) + template[request.end(1):]
        text = text.replace("[C01 角色]、[P010 服装]、[SC003 场景]、[SND002 雨声]", "[C01 角色]")
        text = re.sub(r"^- 接力：.*$", "- 接力：不适用", text, flags=re.M)
        text = re.sub(r"^\[SEEDANCE\]提示词：.*$", "[SEEDANCE]提示词：" + prompt, text, flags=re.M)
        for value in ("[通过 / 待办]", "[通过 / 待办 / 不适用]", "[通过 / 待修]"):
            text = text.replace(value, "通过")
        text = text.replace("[不适用 / 通过 / 待办]", "不适用")
        self.shot.write_text(text, encoding="utf-8")
        self.assertTrue(self.check()["ok"], self.check())

    def test_cli_json_and_empty_project_exit_codes(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            code = preflight.main([str(self.root), "--shot", str(self.shot), "--json"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(stream.getvalue())["ok"])
        with tempfile.TemporaryDirectory() as empty, redirect_stdout(io.StringIO()):
            self.assertEqual(preflight.main([empty]), 1)


if __name__ == "__main__":
    unittest.main()
