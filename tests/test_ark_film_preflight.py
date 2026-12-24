import hashlib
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

SEEDANCE_25 = "doubao-seedance-2-5-260628"
SEEDANCE_26 = "doubao-seedance-2-6-261215"
SEEDANCE_20 = "doubao-seedance-2-0-fast-260128"
ARK_DOC = "https://ark.volcengine.com/region:cn-beijing/docs/create-video-generation-task-api"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve() / "project"
        self.write("assets/character.md", "## C01 林云舟\n")
        self.write("screenplay/episode-001.md", "## EP001-S001 外景·街口·清晨\n")
        self.body = {"model": "model-test", "duration": 5,
                     "content": [{"type": "text", "text": "林云舟站在街口，画面无字幕。"}], "watermark": False}
        self.shot = self.root / "storyboard/EP001-S001-002.md"
        # The project's recorded model selection (settings/models.json), as ark_film_models.py select writes it.
        self.selection = self.write("settings/models.json", json.dumps({"schema": "arkcli-film.models.v1", "models": {
            "video": {"default": "model-test", "allowed": ["model-test", "ep-test"],
                      "choices": {"model-test": {"resolved_model_id": SEEDANCE_25}}},
            "tts": {"default": "doubao-seed-tts-2.0", "allowed": ["doubao-seed-tts-2.0"]}}}))
        self.refresh()

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    @staticmethod
    def binding_tables(body):
        counts = {"image_url": 0, "video_url": 0, "audio_url": 0}
        names = {"image_url": "图片", "video_url": "视频", "audio_url": "音频"}
        binding = ["| 素材编号 | 资产ID | 素材类型 | 文件路径 | role | 提供什么 / 参考什么 |", "|---|---|---|---|---|---|---|"]
        voice = ["| 音频编号 | 角色 | 样音路径 | voice_spec | 台词与时间窗 | 语气 |", "|---|---|---|---|---|---|"]
        for item in body["content"]:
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

    def refresh(self, gate="通过", extra="", relay="不适用", heading="视频提示词", tables=True,
                records_heading="## 生成记录", header="", request_heading="请求 JSON"):
        prompt = self.body["content"][0]["text"]
        self.write(self.shot.relative_to(self.root), (
            "# EP001-S001-002\n- 剧本：`screenplay/episode-001.md` / EP001-S001\n"
            f"- 时长：{self.body.get('duration', 5)} 秒\n"
            "- 资产：`assets/character.md` / [C01]\n- 接力：" + relay + "\n" + header
            + (self.binding_tables(self.body) if tables else "")
            + "## " + heading + "\n\n[SEEDANCE]提示词：" + prompt + "\n\n"
            "## " + request_heading + "\n```json\n" + json.dumps(self.body, ensure_ascii=False) + "\n```\n"
            "## 汇合门\n| 检查项 | 结论 |\n|---|---|\n"
            f"| 参考图 | {gate} |\n| 角色音色 | {gate} |\n| 提示词与请求 JSON | {gate} |\n| 接力 | {gate} |\n"
            + records_heading + "\n" + extra))

    def media(self, kind="image", role=None, url=None):
        field = kind + "_url"
        self.body["content"].append({"type": field, field: {"url": url or "@reference/characters/C01.png"},
                                      "role": role or {"image": "reference_image", "audio": "reference_audio",
                                                       "video": "reference_video"}[kind]})
        self.refresh()

    def image(self, reviewed=True):
        image = self.write("reference/characters/C01.png", b"test-image")
        review = "已验收\n- 文件指纹：" + sha256(image) if reviewed else "待生成"
        self.write("reference/characters/C01.md", "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：" + review + "\n")
        self.media()
        return image

    def audio(self, note="v1 · 已确认", path="tones/林云舟.mp3", fingerprint=True):
        self.body["content"][0]["text"] = "林云舟，中低音，只参考音频1的音色。画面无字幕。"
        audio = self.write(path, (b"\xff\xfb\x90\x64" + bytes(413)) * 230)
        if fingerprint:
            note += " · sha256=" + sha256(audio)
        self.write("tones/tones.md", "| character | speaker_id | voice_spec | tone_path | note |\n|---|---|---|---|---|\n"
                   f"| 林云舟 | test | 中低音 | `{path}` | {note} |\n")
        self.media("audio", url="@" + path)
        return audio

    @staticmethod
    def duration_label(model="model-test", mode="normal", span="4-8 秒", source=ARK_DOC, when="2026-12-23"):
        return f"- 时长核验：已核验 | {model} | {mode} | {span} | {source} | {when}\n"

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

    def test_executor_and_preflight_must_use_the_same_request_revision(self):
        self.assertTrue(self.check(expected_request=self.body)["ok"])
        changed = dict(self.body, duration=31)
        report = self.check(expected_request=changed)
        self.assertFalse(report["ok"])
        self.assertIn("request changed before preflight", report["issues"][-1]["message"])

    def test_only_a_video_model_the_user_selected_passes(self):
        self.assertTrue(self.check()["ok"], self.check())
        self.body["model"] = "doubao-seedance-2-6-261215"
        self.refresh()
        errors = [item for item in self.check()["issues"] if item["level"] == "error"]
        self.assertEqual([item["code"] for item in errors], ["model_selection"])  # reported once, not again as an invalid request
        self.assertIn("is not among the video models the user selected (model-test, ep-test)", errors[0]["message"])
        self.selection.unlink()
        self.assertEqual(self.codes(), {"model_selection"})
        self.selection.write_bytes(b"{broken")
        self.assertEqual(self.codes(), {"model_selection"})
        film = preflight.load_sibling("ark_film_generate")
        with mock.patch.object(film, "check_model_selection", None):  # an executor copied from an older skill version
            self.assertIn("script_version", {item["code"] for item in preflight.check_project(self.root, [self.shot], film=film)["issues"]})

    def test_duration_limits_come_from_the_selected_model_or_endpoint(self):
        flash = "doubao-seedance-2-5-flash-261115"
        fast = SEEDANCE_20
        self.selection.write_text(json.dumps({"models": {"video": {
            "allowed": [flash, fast, "ep-test"], "choices": {
                "ep-test": {"model": "doubao-seedance-2-5-flash", "resolved_model_id": fast}
            }
        }}}), encoding="utf-8")
        for model, seconds, valid in ((flash, 3, False), (flash, 4, True), (flash, 30, True),
                                      (flash, 31, False), (fast, 15, True), (fast, 16, False),
                                      ("ep-test", 15, True), ("ep-test", 16, False)):
            with self.subTest(model=model, seconds=seconds):
                self.body.update(model=model, duration=seconds)
                self.refresh()
                result = self.check()
                self.assertEqual(result["ok"], valid, result)
                self.assertNotIn("duration_review", {issue["code"] for issue in result["issues"]})

    def test_duration_must_be_explicit_and_match_the_shot_and_prompt(self):
        for invalid in (None, -1, 0, True, 5.0, "5"):
            with self.subTest(duration=invalid):
                self.body["duration"] = invalid
                self.refresh()
                self.assertEqual(self.codes(), {"video_duration"})
        self.body.pop("duration")
        self.refresh()
        self.assertEqual(self.codes(), {"video_duration"})
        self.body.update(duration=5)
        for prompt, expected in (("0s-2s：开场\n2–5秒：结尾", set()),
                                 ("0s-2s：开场\n3s-5s：留空", {"prompt_duration"}),
                                 ("0s-3s：开场\n2s-5s：重叠", {"prompt_duration"}),
                                 ("0s-6s：超出", {"prompt_duration"})):
            self.body["content"][0]["text"] = prompt
            self.refresh()
            self.assertEqual(self.codes(), expected)
        self.body["content"][0]["text"] = "0s-5s：开场至结尾"
        self.refresh()
        self.edit("- 时长：5 秒", "- 时长：6 秒")
        self.assertEqual(self.codes(), {"shot_duration"})
        self.edit("- 时长：6 秒\n", "")
        self.assertEqual(self.codes(), {"shot_duration"})

    def test_endpoint_without_exact_model_must_be_reselected(self):
        self.body["model"] = "ep-test"
        for resolved in ({}, {"resolved_model_id": "doubao-seedance-2-5"}):
            self.selection.write_text(json.dumps({"models": {"video": {"allowed": ["ep-test"], "choices": {
                "ep-test": {"model": "doubao-seedance-2-5", **resolved}}}}}), encoding="utf-8")
            self.refresh(header=self.duration_label(model=SEEDANCE_25))
            self.assertIn("duration_model", self.codes())
        self.selection.write_text(json.dumps({"models": {"video": {"allowed": ["ep-test"], "choices": {
            "ep-test": {"resolved_model_id": "custom-video-123456"}}}}}), encoding="utf-8")
        self.refresh(header=self.duration_label(model="custom-video-123456"))
        self.assertTrue(self.check()["ok"], self.check())

    def test_unknown_duration_requires_exact_model_mode_range_and_official_doc(self):
        self.selection.write_text(json.dumps({"models": {"video": {"allowed": ["model-test"]}}}), encoding="utf-8")
        self.assertEqual(self.codes(), {"duration_unverified"})
        for label in (self.duration_label(model=SEEDANCE_25), self.duration_label(mode="strict"),
                      self.duration_label(span="8-4 秒"), self.duration_label(span="4-0 秒"),
                      self.duration_label(when="2026-02-29"), self.duration_label(when="20261223"),
                      self.duration_label(source=ARK_DOC.replace("https:", "http:")),
                      self.duration_label(source=ARK_DOC.replace("ark.volcengine.com", "ark.volcengine.com.example.invalid")),
                      self.duration_label(source=ARK_DOC.replace("ark.volcengine.com", "stranger@ark.volcengine.com")),
                      self.duration_label() * 2):
            with self.subTest(label=label):
                self.refresh(header=label)
                self.assertEqual(self.codes(), {"duration_unverified"})
        self.refresh(header=self.duration_label())
        self.assertTrue(self.check()["ok"], self.check())
        self.body.update(duration=9)
        self.refresh(header=self.duration_label())
        self.assertEqual(self.codes(), {"video_duration"})

    def test_known_duration_range_cannot_override_pending_or_out_of_range(self):
        self.refresh(header="- 时长核验：待核验\n")
        self.assertEqual(self.codes(), {"duration_unverified"})
        self.body.update(duration=31)
        self.refresh(header=self.duration_label(model=SEEDANCE_25, span="4-60 秒"))
        self.assertEqual(self.codes(), {"video_duration"})

    def test_explicit_edit_is_a_separate_checked_duration_mode(self):
        self.body.update(omni_reference_task_type="edit", duration=-1, ratio="adaptive")
        self.refresh()
        self.assertEqual(self.codes(), {"video_task_source"})
        self.media("video", url="https://example.invalid/source.mp4")
        self.assertTrue(self.check()["ok"], self.check())
        self.assertIn("Video edit inherits the source length", str(self.check()["issues"]))
        self.refresh(header=self.duration_label(model=SEEDANCE_25, mode="edit", span="-1"))
        self.assertTrue(self.check()["ok"], self.check())
        self.refresh(header=self.duration_label(model=SEEDANCE_25, mode="edit"))
        self.assertEqual(self.codes(), {"duration_unverified"})
        for duration in (None, False, -1.0, 5):
            self.body.update(duration=duration)
            self.refresh()
            self.assertEqual(self.codes(), {"video_duration"})
        self.body.update(duration=-1, ratio="16:9")
        self.refresh()
        self.assertEqual(self.codes(), {"video_ratio"})
        self.body.pop("ratio")
        self.refresh()
        self.assertEqual(self.codes(), {"video_ratio"})
        for model, valid in ((SEEDANCE_26, True), (SEEDANCE_20, False), ("model-test", False)):
            with self.subTest(model=model):
                self.body.update(model=model, ratio="adaptive")
                self.selection.write_text(json.dumps({"models": {"video": {"allowed": [model]}}}), encoding="utf-8")
                self.refresh()
                self.assertEqual(self.codes(), set() if valid else {"video_task_model"})

    def test_extend_needs_reference_video_and_model_specific_ratio(self):
        self.body.update(omni_reference_task_type="extend", ratio="adaptive")
        self.refresh()
        self.assertEqual(self.codes(), {"video_task_source"})
        self.media("video", url="https://example.invalid/source.mp4")
        self.assertTrue(self.check()["ok"], self.check())
        # extend requires ratio adaptive for 2.5 and 2.6; ratio is moot for unsupported 2.0.
        for model, ratio, expected in ((SEEDANCE_25, "16:9", {"video_ratio"}),
                                       (SEEDANCE_26, "16:9", {"video_ratio"}),
                                       (SEEDANCE_26, "adaptive", set()),
                                       (SEEDANCE_20, "adaptive", {"video_task_model"}),
                                       ("model-test", "16:9", set())):
            with self.subTest(model=model, ratio=ratio):
                self.body.update(model=model, ratio=ratio)
                self.selection.write_text(json.dumps({"models": {"video": {"allowed": [model]}}}), encoding="utf-8")
                self.refresh(header=self.duration_label(model=model, mode="extend"))
                self.assertEqual(self.codes(), expected)
        self.body.update(model="model-test", ratio="adaptive")
        self.selection.write_text(json.dumps({"models": {"video": {"allowed": ["model-test"]}}}), encoding="utf-8")
        self.refresh(header=self.duration_label(model="model-test", mode="reference"))
        self.assertEqual(self.codes(), {"duration_unverified"})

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

    def edit(self, old, new):
        text = self.shot.read_text("utf-8")
        self.assertIn(old, text)
        self.shot.write_text(text.replace(old, new), encoding="utf-8")

    def test_legacy_prompt_heading_without_tables_is_still_accepted(self):
        self.image()
        self.refresh(heading="对应的全部提示词内容", tables=False)
        self.assertTrue(self.check()["ok"], self.check())
        self.body["content"] = self.body["content"][:1]
        self.audio()
        self.refresh(heading="对应的全部提示词内容", tables=False)
        self.assertTrue(self.check()["ok"], self.check())

    def test_legacy_prompt_section_cannot_remain_beside_the_new_one(self):
        self.refresh()
        self.edit("## 请求 JSON", "## 对应的全部提示词内容\n\n[SEEDANCE]提示词：旧稿提示词。\n\n## 请求 JSON")
        self.assertIn("prompt_duplicate", self.codes())

    def test_new_format_binding_table_is_required_and_must_match_the_request(self):
        self.image()
        self.refresh(tables=False)
        self.assertIn("binding_missing", self.codes())
        self.refresh()
        self.assertTrue(self.check()["ok"], self.check())
        for before, after in (("| 图片1 | C01 |", "| 图片2 | C01 |"),
                              ("`@reference/characters/C01.png` | reference_image", "`@reference/characters/C01.png` | first_frame"),
                              ("| `@reference/characters/C01.png` |", "| `@reference/characters/C09.png` |"),
                              ("| C01 | 参考素材 |", "| C01 | 多出一列 | 参考素材 |"),
                              ("| 图片1 | C01 | 参考素材 | `@reference/characters/C01.png` | reference_image | 外观基准 |",
                               "| 不适用 | — | — | — | — | — |")):
            with self.subTest(after=after):
                self.refresh()
                self.edit(before, after)
                self.assertIn("binding_mismatch", self.codes())

    def test_binding_role_must_match_an_allowed_role_exactly(self):
        self.image()
        self.edit("| reference_image | 外观基准 |", "| not_reference_image | 外观基准 |")
        self.assertIn("binding_mismatch", self.codes())

    def test_table_present_in_a_legacy_shot_is_checked_too(self):
        self.image()
        self.refresh(heading="对应的全部提示词内容")
        self.assertTrue(self.check()["ok"], self.check())
        self.edit("| 图片1 | C01 |", "| 图片1 | C09 | 素材列过多 |")
        self.assertIn("binding_mismatch", self.codes())

    def test_new_format_voice_table_copies_the_ledger(self):
        row = "| 音频1 | 林云舟 | `@tones/林云舟.mp3` | 中低音 | 2–4 秒 | 平静 |"
        self.audio()
        self.assertTrue(self.check()["ok"], self.check())
        for after in (row.replace("| 林云舟 |", "| 林舟 |"), row.replace("| 中低音 |", "| 高音 |"),
                      row.replace("@tones/林云舟.mp3", "@tones/别人.mp3"), row.replace("| 音频1 |", "| 音频2 |"),
                      row + "\n" + row, row.replace("| 音频1 |", "| 音频1（待定 |"),
                      row + "\n| 音频2 | 林云舟 | `@tones/林云舟.mp3` | 中低音 | 2–4 秒 | 平静 |"):
            with self.subTest(after=after):
                self.audio()
                self.edit(row, after)
                self.assertIn("voice_table", self.codes())
        self.audio()
        self.edit(row, "| 不适用 | — | — | — | — | — |")
        self.assertIn("voice_table", self.codes())

    def test_new_format_tables_are_required_with_reference_audio(self):
        self.audio()
        self.refresh(tables=False)
        self.assertEqual({"voice_table_missing", "binding_missing"}, self.codes())

    def test_voice_rows_without_reference_audio_are_rejected(self):
        self.refresh()
        self.edit("| 不适用 | — | — | — | — | — |", "| 音频1 | 林云舟 | `@tones/林云舟.mp3` | 中低音 | 2–4 秒 | 平静 |")
        self.assertIn("voice_table", self.codes())

    def test_two_speakers_are_bound_one_row_each(self):
        self.audio()
        audio = self.write("tones/赵岚.mp3", (b"\xff\xfb\x90\x64" + bytes(413)) * 230)
        with open(self.root / "tones/tones.md", "a", encoding="utf-8") as ledger:
            ledger.write(f"| 赵岚 | test2 | 清亮偏快 | `tones/赵岚.mp3` | v1 · 已确认 · sha256={sha256(audio)} |\n")
        self.body["content"][0]["text"] = "林云舟，中低音，只参考音频1的音色。赵岚，清亮偏快，只参考音频2的音色。"
        self.body["content"].append({"type": "audio_url", "audio_url": {"url": "@tones/赵岚.mp3"}, "role": "reference_audio"})
        self.refresh()
        self.assertIn("voice_table", self.codes())  # the fixture writes 林云舟's voice for every audio row
        self.edit("| 音频2 | 林云舟 | `@tones/赵岚.mp3` | 中低音 |", "| 音频2 | 赵岚 | `@tones/赵岚.mp3` | 清亮偏快 |")
        self.assertTrue(self.check()["ok"], self.check())

    def test_missing_local_image(self):
        self.media()
        self.assertIn("request_invalid", self.codes())

    def test_image_review_status_and_current_hash_are_required(self):
        image = self.image(reviewed=False)
        self.assertIn("image_unreviewed", self.codes())
        review = "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n"
        self.write("reference/characters/C01.md", review)
        self.assertEqual(self.codes(), {"image_fingerprint"})
        digest = sha256(image).upper()
        for lines in (f"## 非验收\n- 文件指纹：{digest}\n", f"~~~md\n- 文件指纹：{digest}\n~~~\n",
                      f"- 文件指纹：{digest}\n- 文件指纹：invalid\n"):
            self.write("reference/characters/C01.md", review + lines)
            self.assertEqual(self.codes(), {"image_fingerprint"})
        self.write("reference/characters/C01.md", review + f"- 文件指纹:{digest}\n")
        self.assertTrue(self.check()["ok"])
        image.write_bytes(b"replaced image")
        self.assertEqual(self.codes(), {"image_fingerprint"})

    def test_reference_sidecar_cannot_claim_another_asset(self):
        self.image()
        self.write("assets/props.md", "## P001 道具\n")
        self.write("reference/characters/C01.md", "- 来源：`assets/props.md` / [P001]\n\n## 验收\n\n- 状态：已验收\n")
        self.assertIn("image_asset_mismatch", self.codes())

    def test_unreferenced_reference_image_is_still_checked(self):
        image = self.write("reference/characters/C01.png", b"test-image")
        self.write("reference/characters/C01.md",
                   "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n- 文件指纹：" + sha256(image) + "\n")
        # No shot references C01; the project-wide scan still verifies its review and fingerprint.
        self.assertTrue(self.check()["ok"], self.check())
        image.write_bytes(b"stale image")
        self.assertEqual(self.codes(), {"image_fingerprint"})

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

    def test_tone_sha256_must_match_reviewed_bytes_and_be_unambiguous(self):
        for note in ("已确认", "已确认 · sha256=bad", "已确认 · sha256=" + "a" * 65):
            self.body["content"] = self.body["content"][:1]
            self.audio(note=note, fingerprint=False)
            self.assertEqual(self.codes(), {"tone_fingerprint"})
        self.body["content"] = self.body["content"][:1]
        tone = self.audio()
        tone.write_bytes(tone.read_bytes() + b"replacement")
        self.assertEqual(self.codes(), {"tone_fingerprint"})
        self.body["content"] = self.body["content"][:1]
        self.audio(note="已确认 · sha256=malformed")
        self.assertEqual(self.codes(), {"tone_fingerprint"})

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

    def test_seedance_25_strict_frame_only_allows_adaptive_or_omitted_ratio(self):
        self.image()
        self.body["content"][-1]["role"] = "first_frame"
        self.refresh()
        self.assertTrue(self.check()["ok"], self.check())
        for ratio, expected in (("adaptive", set()), ("16:9", {"video_ratio"}), (None, {"video_ratio"})):
            self.body.update(ratio=ratio)
            self.refresh()
            self.assertEqual(self.codes(), expected)
        self.body["content"][-1].pop("role")  # Ark's implicit strict first-frame input
        self.body.update(ratio="16:9")
        self.refresh()
        self.assertEqual(self.codes(), {"video_ratio"})

    def relay_fixture(self, reviewed=True):
        previous = "EP001-S001-001"
        frame = self.write(f"reference/frames/{previous}-L.png", b"frame")
        video = self.write(f"video/{previous}.mp4", b"video")
        review = "## 媒体验收\n- 状态：" + ("已验收" if reviewed else "待验收") + "\n"
        if reviewed:
            review += f"- 文件指纹：{sha256(video)}\n- 尾帧指纹：{sha256(frame)}\n"
        prior = self.write(f"storyboard/{previous}.md", review)
        self.media(url=f"@reference/frames/{previous}-L.png", role="first_frame")
        return prior, video, frame

    def test_relay_requires_previous_video_and_review(self):
        prior, video, frame = self.relay_fixture(reviewed=False)
        video.unlink()
        self.assertTrue({"relay_unreviewed", "relay_video"}.issubset(self.codes()))
        video.write_bytes(b"video")
        prior.write_text("## 媒体验收\n- 状态：已验收\n", encoding="utf-8")
        self.assertEqual(self.codes(), {"relay_frame_fingerprint", "relay_video_fingerprint"})
        prior.write_text(f"## 媒体验收\n- 状态：已验收\n- 文件指纹：{sha256(video)}\n- 尾帧指纹：{sha256(frame)}\n", encoding="utf-8")
        self.assertTrue(self.check()["ok"], self.check())
        frame.write_bytes(b"replaced frame")
        self.assertEqual(self.codes(), {"relay_frame_fingerprint"})
        video.write_bytes(b"replaced video")
        self.assertEqual(self.codes(), {"relay_frame_fingerprint", "relay_video_fingerprint"})

    def test_outgoing_relay_declaration_matches_boolean_return_last_frame(self):
        for label, enabled, valid in (("不适用", None, True), ("不适用", False, True), ("不适用", True, False),
                                      ("供 EP001-S001-003 使用本镜尾帧", True, True), ("用户明确要求尾帧", True, True),
                                      ("供 EP001-S001-003 使用本镜尾帧", False, False), ("用户明确要求尾帧", None, False),
                                      ("供 EP001-S001-003 使用本镜尾帧", 1, False), ("供 EP001-S001-002 使用本镜尾帧", True, False),
                                      ("待定", False, False)):
            with self.subTest(label=label, enabled=enabled):
                if enabled is None:
                    self.body.pop("return_last_frame", None)
                else:
                    self.body.update(return_last_frame=enabled)
                self.refresh(header=f"- 输出接力：{label}\n")
                self.assertEqual(self.codes(), set() if valid else {"output_relay"})
        self.body.update(return_last_frame=True)
        self.refresh()  # Legacy shots can omit the declaration.
        self.assertTrue(self.check()["ok"], self.check())

    def write_generation(self, path, serial, kind, outputs, status="completed", archive=False, fingerprints=True):
        film = preflight.load_sibling("ark_film_generate")
        with film.MarkdownLedger(path) as ledger:
            row = {"record_id": f"00000000-0000-0000-0000-{serial:012d}", "generation_number": str(serial),
                   "kind": kind, "status": status, "request": {}, "response": {}, "saved_files": list(map(str, outputs))}
            if archive:
                row["recovery_dir"] = str(self.root / "back/recovered" / row["record_id"])
            if fingerprints:
                row["saved_file_sha256"] = {str(output): sha256(output) for output in outputs}
            ledger.save(row)

    def test_reference_image_must_match_latest_canonical_generation(self):
        image = self.image()
        sidecar = image.with_suffix(".md")
        self.write_generation(sidecar, 1, "image", [image])
        film = preflight.load_sibling("ark_film_generate")
        with mock.patch.object(film.MarkdownLedger, "__enter__", side_effect=AssertionError("preflight must not lock")):
            self.assertTrue(self.check(film=film)["ok"], self.check(film=film))
        variant = self.write("reference/characters/C01-02.webp", b"new image")
        self.write_generation(sidecar, 2, "image", [variant], status="download_failed")
        self.write_generation(sidecar, 3, "image", [variant], archive=True)
        self.write_generation(sidecar, 4, "image", [variant], fingerprints=False)
        self.assertTrue(self.check()["ok"], self.check())
        self.write_generation(sidecar, 5, "image", [variant], status="partial")
        self.assertEqual(self.codes(), {"media_generation_revision"})

    def test_externally_replaced_image_can_be_re_reviewed(self):
        image = self.image()
        sidecar = image.with_suffix(".md")
        self.write_generation(sidecar, 1, "image", [image])  # the executor once produced C01.png
        self.assertTrue(self.check()["ok"], self.check())
        image.write_bytes(b"regenerated by another tool")  # replaced by hand: no new generation record
        review = "- 来源：`assets/character.md` / [C01]\n\n## 验收\n\n- 状态：已验收\n- 文件指纹：" + sha256(image) + "\n"
        self.write("reference/characters/C01.md", review)  # re-review the current bytes
        self.assertTrue(self.check()["ok"], self.check())  # must not deadlock on media_generation_revision

    def test_relay_files_must_belong_to_same_latest_canonical_record(self):
        prior, video, frame = self.relay_fixture()
        self.write_generation(prior, 1, "video", [video, frame])
        self.assertTrue(self.check()["ok"], self.check())
        self.write_generation(prior, 2, "video", [video])  # New output did not deliver a tail frame.
        self.assertEqual(self.codes(), {"media_generation_revision"})

    def test_unbound_relay_is_reported(self):
        self.refresh(relay="接 EP001-S001-001 尾帧（待回填）")
        self.assertIn("relay_unbound", self.codes())

    def keyframe(self, name, status="已验收", source=True):
        """One of this shot's keyframes under reference/frames/ with its same-named image Markdown."""
        frame = self.write(f"reference/frames/{name}", b"keyframe " + name.encode())
        self.write(f"reference/frames/{frame.stem}.md",
                   ("- 资产来源：`assets/character.md` / [C01]\n\n" if source else "")
                   + "## 验收\n\n- 状态：" + status + f"\n- 文件指纹：{sha256(frame)}\n")
        return frame

    def frames_request(self, *items):
        """Replace the request media with (file name, role) pairs under reference/frames/."""
        self.body["content"] = self.body["content"][:1]
        for name, role in items:
            self.media(url=f"@reference/frames/{name}", role=role)

    def test_own_keyframes_under_frames_are_reviewed_images(self):
        shot = self.shot.stem
        first, last = self.keyframe(f"{shot}-F.png"), self.keyframe(f"{shot}-L.png")
        self.frames_request((f"{shot}-F.png", "first_frame"), (f"{shot}-L.png", "last_frame"))
        self.assertTrue(self.check()["ok"], self.check())  # the shot's own frames are not a relay dependency
        self.assertNotIn("image_asset_review", {item["code"] for item in self.check()["issues"]})
        self.keyframe(f"{shot}-F.png", status="待验收")
        self.assertEqual(self.codes(), {"image_unreviewed"})
        first = self.keyframe(f"{shot}-F.png")
        first.write_bytes(b"replaced keyframe")
        self.assertEqual(self.codes(), {"image_fingerprint"})
        self.keyframe(f"{shot}-F.png")
        last.write_bytes(b"replaced keyframe")
        self.assertEqual(self.codes(), {"image_fingerprint"})
        self.keyframe(f"{shot}-L.png")
        first.with_suffix(".md").unlink()
        self.assertEqual(self.codes(), {"markdown"})
        self.keyframe(f"{shot}-F.png", source=False)  # a keyframe still names the asset entries it builds on
        self.assertEqual(self.codes(), {"asset_sources"})
        self.keyframe(f"{shot}-F.png")
        self.edit("| 参考图 | 通过 |", "| 参考图 | 不适用 |")
        self.assertIn("gate_required", self.codes())
        self.refresh(relay=f"接 {shot} 尾帧")  # a declared relay still needs a previous shot's tail
        self.assertIn("relay_unbound", self.codes())

    def test_keyframe_binding_follows_the_real_file_extension(self):
        shot = self.shot.stem
        self.keyframe(f"{shot}-M.jpg")
        self.frames_request((f"{shot}-M.jpg", "reference_image"))
        self.assertTrue(self.check()["ok"], self.check())

    def test_returned_tail_must_not_overwrite_the_shots_own_end_keyframe(self):
        shot = self.shot.stem
        self.keyframe(f"{shot}-F.png")
        self.keyframe(f"{shot}-L.png")
        self.frames_request((f"{shot}-F.png", "first_frame"), (f"{shot}-L.png", "last_frame"))
        self.body.update(return_last_frame=True)
        self.refresh(header="- 输出接力：供 EP001-S001-003 使用本镜尾帧\n")
        self.assertIn("tail_frame_overwrite", self.codes())
        self.body.update(return_last_frame=False)
        self.refresh(header="- 输出接力：不适用\n")
        self.assertNotIn("tail_frame_overwrite", self.codes())
        # A non-L own keyframe does not collide with the returned tail.
        self.body.update(return_last_frame=True)
        self.frames_request((f"{shot}-F.png", "first_frame"))
        self.refresh(header="- 输出接力：供 EP001-S001-003 使用本镜尾帧\n")
        self.assertNotIn("tail_frame_overwrite", self.codes())

    def test_only_a_previous_shot_tail_is_a_relay_frame_under_frames(self):
        for name in ("EP001-S001-001-F.png", "EP001-S001-001-M.png", f"{self.shot.stem}-K.png"):
            with self.subTest(name=name):
                self.write(f"reference/frames/{name}", b"frame")
                self.frames_request((name, "reference_image"))
                self.assertIn("relay_name", self.codes())

    def test_historical_ids_do_not_affect_current_sources(self):
        for heading in ("## 生成记录", "## Ark 生成记录"):  # the current section name and the one older projects carry
            self.refresh(records_heading=heading, extra="- 旧稿：`assets/props.md` / [P999]\n")
            self.assertTrue(self.check()["ok"], heading)
            self.shot.write_text(self.shot.read_text("utf-8").replace(heading, "## 历史请求"), encoding="utf-8")
            self.assertIn("asset_source", self.codes())  # only the records section is excluded from the checks

    def test_executor_records_and_asset_copies_are_ignored(self):
        film = preflight.load_sibling("ark_film_generate")
        self.image()
        with film.MarkdownLedger(self.shot) as ledger:  # rows the executor writes hold the request and its media again
            ledger.save({"record_id": "12345678-1234-1234-1234-123456789abc", "generation_number": "1", "kind": "video",
                         "request": self.body, "response": {"id": "cgt-1", "status": "succeeded"}, "status": "completed",
                         "saved_files": [str(self.root / "video" / "EP001-S001-002.mp4")], "task_id": "cgt-1"})
        entry = self.shot.read_text(encoding="utf-8").split("<tbody>\n")[1].split("\n</tbody>")[0]
        row = entry.split("\n", 1)[1].split("\n<!-- ARKCLI_DATA")[0]  # the visible row, without markers and machine data
        self.write("assets/character.md", (
            "## C01 林云舟\n\n- [SEEDREAM]提示词：三视图\n- 媒体状态：已验收\n- 生成记录：\n\n" + film.ASSET_RECORDS_START + "\n"
            "<table>\n<thead><tr><th>时间</th><th>请求</th><th>响应</th><th>状态</th></tr></thead>\n<tbody>\n" + row
            + "\n</tbody>\n</table>\n" + film.ASSET_RECORDS_END + "\n"))
        with mock.patch.object(film, "resolve_cli", side_effect=AssertionError("CLI forbidden")):
            self.assertTrue(self.check(film=film)["ok"])

    def test_exact_request_headings_share_executor_parser(self):
        self.refresh(request_heading="Request JSON")
        self.assertTrue(self.check()["ok"], self.check())
        self.refresh(request_heading="Request JSON Example")
        self.assertEqual(self.codes(), {"request_invalid"})
        self.refresh()
        self.edit("## 汇合门", "## Request JSON\n```json\n{}\n```\n## 汇合门")
        self.assertEqual(self.codes(), {"request_invalid"})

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

    def test_binding_order_follows_request_across_media_types(self):
        self.image()
        self.audio()
        self.assertTrue(self.check()["ok"], self.check())
        rows = [line for line in self.shot.read_text("utf-8").splitlines() if "| C01 | 参考素材 |" in line]
        self.assertEqual(len(rows), 2)
        self.edit("\n".join(rows), "\n".join(reversed(rows)))
        self.assertEqual(self.codes(), {"binding_order"})

    def assert_external_media_rejected(self, url):
        self.media(url=url)
        errors = [item["message"] for item in self.check()["issues"] if item["code"] == "request_invalid"]
        self.assertTrue(any("outside the project" in message for message in errors), errors)

    def test_existing_local_media_outside_project_is_blocked(self):
        outside = self.root.parent / "outside.png"
        outside.write_bytes(b"image")
        for url in (str(outside), "@../outside.png", outside.as_uri()):
            with self.subTest(url=url):
                del self.body["content"][1:]
                self.assert_external_media_rejected(url)

    def test_symlink_outside_project_is_blocked(self):
        outside = self.root.parent / "outside.png"
        outside.write_bytes(b"image")
        link = self.root / "reference" / "characters" / "outside.png"
        link.parent.mkdir(parents=True, exist_ok=True)
        try:
            link.symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"symlink creation is unavailable: {exc}")
        self.assert_external_media_rejected("@reference/characters/outside.png")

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
        for name in ("ark_film_preflight.py", "ark_film_generate.py", "ark_film_voice.py", "ark_film_models.py"):
            shutil.copy2(SCRIPTS / name, scripts / name)
        before = {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        root = str(self.root)
        runs = [([str(scripts / "ark_film_preflight.py"), root, "--shot", str(self.shot), "--json"], None),
                ([str(scripts / "ark_film_models.py"), "show", "--project-root", root], "视频：默认 `model-test`"),
                ([str(scripts / "ark_film_voice.py"), "--character", "林云舟", "--speaker", "test", "--text", "你好",
                  "--project-root", root], '"model": "doubao-seed-tts-2.0"')]
        for arguments, expected in runs:
            result = subprocess.run([sys.executable, "-X", "utf8"] + arguments, capture_output=True, encoding="utf-8", timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertTrue(json.loads(result.stdout)["ok"] if expected is None else expected in result.stdout)
        self.assertEqual(before, {str(p.relative_to(self.root)): p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_current_storyboard_template_can_be_completed(self):
        self.image()
        template = (SCRIPTS.parent / "references/templates/storyboard-shot.md").read_text("utf-8")
        request = re.search(r"```json\s*\n(.*?)\n```", template, re.S)
        self.body = json.loads(request[1])
        self.body.update(model="model-test", duration=7)
        prompt = "0s-7s：林云舟站在街口，画面无字幕。"
        self.body["content"][0]["text"] = prompt
        text = template[:request.start(1)] + json.dumps(self.body, ensure_ascii=False) + template[request.end(1):]
        text = re.sub(r"^- 时长：.*$", "- 时长：7 秒", text, flags=re.M)
        text = re.sub(r"^- 时长核验：.*$", self.duration_label(model=SEEDANCE_25, mode="reference").strip(), text, flags=re.M)
        text = re.sub(r"^- 输出接力：.*$", "- 输出接力：不适用", text, flags=re.M)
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
