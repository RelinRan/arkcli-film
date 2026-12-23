import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


voice = load("ark_film_voice")
film = load("ark_film_generate")
TEXT = "这条路，我走了十年，从没想过回头。"
SPEC = "30岁男性，中低音，略带沙哑，语速偏慢"
# arkcli's audio branch takes the TTS family in this dotted form.
TTS_MODEL = "doubao-seed-tts-2.0"


def plan(args, project):
    return voice.plan_from_args(args, project, film)


def select_tts(project, profile=None):
    """Record the project's TTS choice the way ark_film_models.py select does; `profile` binds it to one profile."""
    return film.save_model_selection(project, {
        "schema": "arkcli-film.models.v1", "selected_at": "2026-12-22 10:00 +0800", "cli_version": "1.0.50",
        "profiles": [], "evidence_failures": [],
        "models": {"tts": {"default": TTS_MODEL, "allowed": [TTS_MODEL], "choices": {
            TTS_MODEL: {"model": "doubao-seed-tts-2-0", "display_name": "Doubao-语音合成-2.0", "kind": "plan",
                        "profile": profile, "status": "可用"}}}}})


def mp3_stream(seconds, version=2, bitrate_index=8, rate_index=1, tag=True, id3=False):
    """A synthetic MPEG audio Layer III stream: valid frame headers followed by zero payload."""
    rate = voice.SAMPLE_RATES[version][rate_index]
    bitrate = (voice.BITRATES_V1_L3 if version == 3 else voice.BITRATES_V2_L3)[bitrate_index] * 1000
    length = (144 if version == 3 else 72) * bitrate // rate
    per_frame = (1152 if version == 3 else 576) / rate
    header = bytes((0xFF, 0xE0 | (version << 3) | 0x03, (bitrate_index << 4) | (rate_index << 2), 0xC0))
    frames = int(round(seconds / per_frame))
    data = (header + bytes(length - 4)) * frames
    if id3:
        data = b"ID3\x04\x00\x00\x00\x00\x00\x12" + bytes(18) + data
    if tag:
        data += b"TAG" + bytes(125)
    return data


def namespace(**overrides):
    values = dict(character="林云舟", speaker="zh_male_example", text=TEXT, text_file=None, voice_spec=SPEC, out_name=None,
                  project_root=None, profile=None, model=None, speech_rate=None, loudness_rate=None, emotion=None,
                  additions=None, sample_rate="24000", dry_run=False, confirm=False, no_ledger=False, note="")
    values.update(overrides)
    return Namespace(**values)


class VoiceUnitTests(unittest.TestCase):
    def test_retrieval_tags_are_removed_and_wording_kept(self):
        self.assertEqual(voice.clean_text("[DIALOGUE]林云舟 这条路。\n[PARENTHETICAL]（低声）[ACTION] 他停下。"),
                         "林云舟 这条路。\n（低声）他停下。")

    def test_character_names_become_safe_file_stems(self):
        self.assertEqual(voice.safe_file_stem("林云舟"), "林云舟")
        self.assertEqual(voice.safe_file_stem("林云舟（激动）"), "林云舟（激动）")
        self.assertEqual(voice.safe_file_stem(' Ann "The Blade" '), 'Ann The Blade')
        for bad in ("", "...", "CON", "com1.txt", "lpt9"):
            with self.assertRaises(voice.VoiceError, msg=bad):
                voice.safe_file_stem(bad)
        for odd in ("a/b", "..\\..\\x", "甲:乙*丙"):
            stem = voice.safe_file_stem(odd)
            self.assertNotRegex(stem, r'[<>:"/\\|?*]')

    def test_length_estimate_scales_with_text_and_rate(self):
        self.assertLess(voice.estimate_seconds("短句"), voice.estimate_seconds(TEXT))
        self.assertLess(voice.estimate_seconds(TEXT, speech_rate=20), voice.estimate_seconds(TEXT))
        self.assertGreater(voice.estimate_seconds(TEXT, speech_rate=-30), voice.estimate_seconds(TEXT))
        self.assertAlmostEqual(voice.estimate_seconds("一" * 45), 10.0, places=6)

    def test_arguments_are_validated_before_anything_is_sent(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            with self.assertRaisesRegex(voice.VoiceError, "no TTS model was given and the project has no selected tts model"):
                plan(namespace(), project)  # nothing is invented in place of the user's choice
            select_tts(project)
            good = plan(namespace(), project)
            self.assertEqual(good["speaker"], "zh_male_example")
            self.assertEqual(good["model"], TTS_MODEL)
            self.assertEqual(Path(good["tone_path"]).relative_to(project).as_posix(), "tones/林云舟.mp3")
            self.assertEqual(Path(plan(namespace(out_name="林云舟-激动"), project)["tone_path"]).name, "林云舟-激动.mp3")
            cases = [
                namespace(speaker="bad speaker"), namespace(text="   "), namespace(text="[ACTION] "),
                namespace(text="含|竖线"), namespace(character="甲|乙"), namespace(voice_spec="a|b"),
                namespace(speech_rate=101), namespace(loudness_rate=-51), namespace(sample_rate="22050 "),
                namespace(additions="[1,2]"), namespace(additions="{not json"), namespace(emotion="very happy!"),
                namespace(text=None, text_file=Path(tempfile.gettempdir()) / "missing-voice-text.txt"),
                namespace(profile="bad profile"), namespace(model="bad model"), namespace(model="doubao-seed-tts-3-0"),
                namespace(character="multiple\nrows"), namespace(voice_spec="multiple\nrows"),
                namespace(note="multiple\nrows"), namespace(note="已确认"), namespace(note="sha256=" + "0" * 64),
            ]
            for number, args in enumerate(cases):
                with self.assertRaises(voice.VoiceError, msg=f"case {number}"):
                    plan(args, project)
            additions = plan(namespace(additions='{"context_texts":["平静"]}', speech_rate=0), project)
            self.assertEqual(json.loads(additions["additions"]), {"context_texts": ["平静"]})
            self.assertEqual(additions["speech_rate"], 0)  # an explicit 0 is forwarded, not dropped

    def test_duration_is_read_from_mp3_frame_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice.mp3"
            for data, expected in ((mp3_stream(6.0), 6.0), (mp3_stream(6.0, id3=True), 6.0),
                                   (mp3_stream(11.52, version=3, rate_index=0), 11.52), (mp3_stream(6.0, tag=False), 6.0)):
                path.write_bytes(data)
                self.assertEqual(voice.mp3_duration_seconds(path), expected)
            path.write_bytes(b"not an audio file at all")
            self.assertIsNone(voice.mp3_duration_seconds(path))
            path.write_bytes(b"")
            self.assertIsNone(voice.mp3_duration_seconds(path))
        self.assertIsNone(voice.duration_warning(12.0))
        self.assertIn("0.5s", voice.duration_warning(0.5))
        self.assertIn("31s", voice.duration_warning(31.0))
        self.assertIsNotNone(voice.duration_warning(None))

    def test_argv_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            select_tts(Path(tmp))
            built = plan(namespace(speech_rate=0, emotion="sad", profile="agent-plan"), Path(tmp))
        self.assertEqual(Path(built["tone_path"]).name, "林云舟.mp3")
        argv = voice.build_argv(built, Path("stage dir"), True)
        self.assertEqual(argv[:2], ["+gen", "--profile"])
        self.assertEqual(argv[2:8], ["agent-plan", "--modality", "audio", "--model", TTS_MODEL, "--speaker"])
        self.assertEqual(argv[argv.index("--speech-rate") + 1], "0")
        self.assertEqual(argv[argv.index("--emotion") + 1], "sad")
        self.assertNotIn("--loudness-rate", argv)
        self.assertEqual(argv[argv.index("--save-to") + 1], str(Path("stage dir")))
        self.assertLess(argv.index("--dry-run"), argv.index("--"))
        self.assertEqual(argv[-2:], ["--", TEXT])
        self.assertNotIn("--dry-run", voice.build_argv(built, Path("stage dir"), False))

    def test_the_recorded_choice_decides_the_model_and_the_profile_it_runs_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            select_tts(project, profile="agent-plan")
            built = plan(namespace(), project)
            self.assertEqual((built["model"], built["profile"]), (TTS_MODEL, "agent-plan"))
            self.assertEqual(voice.build_argv(built, Path("stage dir"), True)[:4], ["+gen", "--profile", "agent-plan", "--modality"])
            self.assertEqual(plan(namespace(profile="agent-plan"), project)["profile"], "agent-plan")
            for args in (namespace(profile="film-team"), namespace(model="doubao-seed-tts-3-0")):
                with self.assertRaisesRegex(voice.VoiceError, "ark_film_models.py list"):
                    plan(args, project)
            film.model_selection_path(project).write_bytes(b"{broken")
            with self.assertRaisesRegex(voice.VoiceError, "is not valid UTF-8 JSON"):
                plan(namespace(), project)



class VoiceFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name).resolve() / "proj"
        (self.project / "assets").mkdir(parents=True)
        self.calls, self.staging = [], []
        self.samples = self.project / "tones"
        self.ledger = self.samples / "tones.md"
        self.back = self.project / "back" / "tones"
        select_tts(self.project)

    def run_voice(self, argv, error=None, late_error=None, seconds=6.0, payload=None):
        def fake_run_cli(target, cli_argv, env):
            self.calls.append(list(cli_argv))
            save_to = Path(cli_argv[cli_argv.index("--save-to") + 1])
            if "--dry-run" in cli_argv:
                return {"dry_run": True, "schema_version": "preview.v1"}
            if error is not None:
                raise error
            save_to.mkdir(parents=True, exist_ok=True)
            saved = save_to / "voice-7f3a.mp3"
            saved.write_bytes(payload if payload is not None else mp3_stream(seconds))
            self.staging.append(save_to)
            if late_error is not None:
                raise late_error
            return {"local_path": str(saved), "log_id": "log-1", "usage": {"text_words": 10}}

        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(voice, "load_runner", return_value=film), \
                mock.patch.object(film, "resolve_cli", return_value={"prefix": ["arkcli"], "name": "arkcli", "mode": "exe"}), \
                mock.patch.object(film, "run_cli", side_effect=fake_run_cli), \
                redirect_stdout(output), redirect_stderr(errors):
            code = voice.main(argv)
        return code, output.getvalue(), errors.getvalue()

    def synthesize(self, *, payload=None, during_call=None, **overrides):
        args = namespace(**overrides)
        built = plan(args, self.project)
        output, errors = io.StringIO(), io.StringIO()
        payload = mp3_stream(6) if payload is None else payload

        def fake_run_cli(target, cli_argv, env):
            self.calls.append(list(cli_argv))
            save_to = Path(cli_argv[cli_argv.index("--save-to") + 1])
            self.staging.append(save_to)
            saved = save_to / "voice-synthetic.mp3"
            saved.write_bytes(payload)
            if during_call is not None:
                during_call()
            return {"local_path": str(saved)}

        with mock.patch.object(film, "run_cli", side_effect=fake_run_cli), \
                redirect_stdout(output), redirect_stderr(errors):
            code = voice.synthesize(args, built, {}, film, {}, None, self.project)
        self.assertEqual(code, 0)
        return output.getvalue(), errors.getvalue()

    def assert_recovery(self, error, expected, label="recovery"):
        files = list(self.back.glob(f"*-{label}-*.mp3"))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].read_bytes(), expected)
        self.assertIn(str(files[0]), str(error))
        self.assertFalse(self.staging[-1].exists())

    def confirm(self, *extra):
        return ["--character", "林云舟", "--speaker", "zh_male_example", "--text", TEXT,
                "--project-root", str(self.project), "--confirm"] + list(extra)

    def tones(self):
        return (self.project / "tones" / "tones.md").read_text(encoding="utf-8")

    def test_offline_preview_never_reaches_arkcli(self):
        code, output, errors = self.run_voice(["--character", "林云舟", "--text", TEXT, "--project-root", str(self.project)])
        self.assertEqual(code, 0)
        self.assertEqual(self.calls, [])
        self.assertIn("OFFLINE PREVIEW ONLY", output)
        preview = json.loads(output.split("\n", 1)[1])
        self.assertEqual(Path(preview["tone_path"]).relative_to(preview["project_root"]).as_posix(), "tones/林云舟.mp3")
        self.assertFalse((self.project / "tones").exists())

    def test_client_preview_is_forwarded_and_writes_nothing(self):
        argv = ["--character", "林云舟", "--speaker", "zh_male_example", "--text", "- 以横杠开头的样音", "--project-root", str(self.project), "--dry-run"]
        code, output, _ = self.run_voice(argv)
        self.assertEqual(code, 0)
        self.assertEqual(self.calls[0][0], "+gen")
        self.assertEqual(self.calls[0][-2:], ["--", "- 以横杠开头的样音"])
        self.assertIn("CLIENT PREVIEW", output)
        self.assertFalse((self.project / "tones").exists())
        with mock.patch.object(film, "run_cli", return_value={"log_id": "x"}), mock.patch.object(voice, "load_runner", return_value=film), \
                mock.patch.object(film, "resolve_cli", return_value={"prefix": ["arkcli"], "name": "arkcli", "mode": "exe"}), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(voice.main(argv), 1)  # output that is not a client preview is never presented as one
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                voice.main(argv + ["--confirm"])

    def test_confirm_saves_the_sample_and_creates_the_ledger(self):
        code, output, errors = self.run_voice(self.confirm("--voice-spec", SPEC, "--note", "首次建角"))
        self.assertEqual(code, 0, errors)
        sample = self.project / "tones" / "林云舟.mp3"
        self.assertEqual(sample.read_bytes(), mp3_stream(6.0))
        argv = self.calls[0]
        self.assertNotIn("--dry-run", argv)
        self.assertEqual(argv[argv.index("--speaker") + 1], "zh_male_example")
        self.assertEqual(argv[argv.index("--output-format") + 1], "mp3")
        self.assertIn("--no-open", argv)
        self.assertFalse(self.staging[0].exists())  # the private staging folder is removed
        tones = self.tones()
        self.assertIn(voice.TONES_HEADER, tones)
        self.assertIn("| 林云舟 | `zh_male_example` | " + SPEC + " | `tones/林云舟.mp3` | v1 · ", tones)
        self.assertIn("待试听 · 首次建角", tones)
        result = json.loads(output.split("\n}\n", 1)[0] + "\n}")
        self.assertEqual(result["sha256"], hashlib.sha256(sample.read_bytes()).hexdigest())
        self.assertEqual(tones.count("sha256="), 2)  # explanatory text and exactly one binding fingerprint
        self.assertIn(f"sha256={result['sha256']} · 待试听", result["tones_row"])
        self.assertNotIn("已确认", result["tones_row"])
        self.assertEqual((result["duration_s"], result["duration_ok"], result["version"]), (6.0, True, "v1"))
        self.assertEqual(result["log_id"], "log-1")
        self.assertEqual(result["backups"], [])
        self.assertIn("@tones/林云舟.mp3", output)

    def test_regeneration_backs_up_previous_files_and_bumps_the_version(self):
        self.run_voice(self.confirm("--voice-spec", SPEC))
        first = mp3_stream(6.0)
        again = ["--character", "林云舟", "--speaker", "zh_male_other", "--text", TEXT, "--speech-rate", "10",
                 "--project-root", str(self.project), "--confirm"]
        code, output, _ = self.run_voice(again, seconds=7.2)
        self.assertEqual(code, 0)
        self.assertEqual((self.project / "tones" / "林云舟.mp3").read_bytes(), mp3_stream(7.2))
        self.assertEqual(self.calls[1][self.calls[1].index("--speech-rate") + 1], "10")
        backups = sorted((self.project / "back" / "tones").glob("林云舟-*.mp3"))
        self.assertEqual([path.read_bytes() for path in backups], [first])
        self.assertEqual(len(list((self.project / "back" / "tones").glob("tones-*.md"))), 1)
        tones = self.tones()
        self.assertEqual(tones.count("| 林云舟 |"), 1)
        self.assertIn("| 林云舟 | `zh_male_other` | " + SPEC + " | `tones/林云舟.mp3` | v2 · ", tones)
        result = json.loads(output.split("\n}\n", 1)[0] + "\n}")
        self.assertEqual(len(result["backups"]), 2)

    def test_ledger_failure_restores_previous_sample_and_preserves_backups(self):
        self.assertEqual(self.run_voice(self.confirm())[0], 0)
        sample = self.project / "tones" / "林云舟.mp3"
        ledger = sample.with_name("tones.md")
        old_audio, old_ledger = sample.read_bytes(), ledger.read_bytes()
        replace = voice.os.replace
        def fail_ledger(source, target):
            if Path(target) == ledger:
                raise OSError("ledger locked")
            return replace(source, target)
        with mock.patch.object(voice.os, "replace", side_effect=fail_ledger):
            code, _, errors = self.run_voice(self.confirm(), seconds=8.0)
        self.assertEqual(code, 1)
        self.assertIn("ledger locked", errors)
        self.assertIn("restored the previous sample", errors)
        self.assertEqual(sample.read_bytes(), old_audio)
        self.assertEqual(ledger.read_bytes(), old_ledger)
        backups = self.project / "back" / "tones"
        self.assertEqual([p.read_bytes() for p in backups.glob("林云舟-*.mp3") if "-recovery-" not in p.name], [old_audio])
        self.assertEqual([p.read_bytes() for p in backups.glob("tones-*.md")], [old_ledger])
        self.assertFalse(list(sample.parent.glob("*.tmp-*")))
        self.assert_recovery(errors, mp3_stream(8.0))

    def test_first_ledger_failure_removes_unbound_sample(self):
        with mock.patch.object(voice, "write_tones_row", side_effect=OSError("ledger locked")):
            code, _, errors = self.run_voice(self.confirm())
        self.assertEqual(code, 1)
        self.assertIn("removed the new sample", errors)
        self.assertFalse(list((self.project / "tones").iterdir()))

    def test_sample_install_failure_does_not_report_a_ledger_error(self):
        with mock.patch.object(voice, "install_sample", side_effect=PermissionError("sample locked")), \
                mock.patch.object(voice, "write_tones_row") as write_row:
            code, _, errors = self.run_voice(self.confirm())
        self.assertEqual(code, 1)
        self.assertIn("could not install voice sample", errors)
        self.assertIn("sample locked", errors)
        write_row.assert_not_called()
        self.assertFalse(list((self.project / "tones").iterdir()))
        self.assert_recovery(errors, mp3_stream(6.0))

    def test_failed_sample_rollback_reports_recovery_path(self):
        self.assertEqual(self.run_voice(self.confirm())[0], 0)
        old_ledger = self.tones()
        with mock.patch.object(voice, "write_tones_row", side_effect=OSError("ledger locked")), \
                mock.patch.object(film, "atomic_write_bytes", side_effect=OSError("disk full")):
            code, _, errors = self.run_voice(self.confirm(), seconds=8.0)
        self.assertEqual(code, 1)
        self.assertIn("sample rollback failed", errors)
        self.assertIn("disk full", errors)
        backup = next(p for p in self.back.glob("林云舟-*.mp3") if "-recovery-" not in p.name)
        self.assertIn(f" and backup {backup}", errors)
        self.assert_recovery(errors, mp3_stream(8.0))
        self.assertEqual(backup.read_bytes(), mp3_stream(6.0))
        self.assertEqual(self.tones(), old_ledger)

    def test_malformed_ledger_blocks_before_synthesis_even_without_enrollment(self):
        tone_dir = self.project / "tones"
        tone_dir.mkdir()
        (tone_dir / "tones.md").write_text("# broken ledger\n", encoding="utf-8")
        for flag in (False, True):
            with self.subTest(no_ledger=flag), self.assertRaisesRegex(voice.VoiceError, "malformed tone ledger"):
                self.synthesize(no_ledger=flag)
        self.assertEqual(self.calls, [])

    def test_unbound_alternate_does_not_reuse_a_confirmed_binding(self):
        self.synthesize(voice_spec=SPEC)
        sample = self.project / "tones" / "林云舟.mp3"
        ledger = sample.with_name("tones.md")
        ledger.write_text(self.tones().replace("· 待试听", "· 已确认"), encoding="utf-8")
        approved = self.tones()
        with self.assertRaisesRegex(voice.VoiceError, "tone path already bound"):
            self.synthesize(no_ledger=True)
        self.assertEqual(len(self.calls), 1)
        output, _ = self.synthesize(no_ledger=True, out_name="林云舟-激动")
        self.assertIn("原绑定不变", output)
        self.assertEqual(self.tones(), approved)
        self.assertTrue(sample.with_name("林云舟-激动.mp3").is_file())

    def test_failed_synthesis_leaves_the_project_untouched(self):
        code, _, errors = self.run_voice(self.confirm(), error=film.CliFailure("arkcli exit=1; type=error; voice not entitled"))
        self.assertEqual(code, 1)
        self.assertIn("voice not entitled", errors)
        self.assertFalse((self.project / "tones" / "tones.md").exists())
        self.assertFalse((self.project / "tones" / "林云舟.mp3").exists())

    def test_complete_audio_is_kept_when_the_cli_reports_a_late_problem(self):
        code, output, errors = self.run_voice(self.confirm(), late_error=film.CliFailure("arkcli exit=1; gallery copy failed"))
        self.assertEqual(code, 0, errors)
        self.assertTrue((self.project / "tones" / "林云舟.mp3").is_file())
        self.assertIn("WARNING", errors)
        self.assertIn("gallery copy failed", output)

    def test_unreadable_audio_is_never_bound_to_a_character(self):
        code, _, errors = self.run_voice(self.confirm(), payload=b"ID3" + bytes(64))
        self.assertEqual(code, 1)
        self.assertIn("not a parsable MP3", errors)
        self.assertFalse((self.project / "tones" / "林云舟.mp3").exists())
        self.assertFalse((self.project / "tones" / "tones.md").exists())
        self.assertEqual(len(list((self.project / "back" / "tones").glob("林云舟-unverified-*.mp3"))), 1)

    def test_duration_outside_the_reference_audio_range_is_flagged(self):
        code, output, errors = self.run_voice(self.confirm(), seconds=0.72)
        self.assertEqual(code, 0)
        self.assertIn("WARNING: the sample lasts 0.72s", errors)
        self.assertFalse(json.loads(output.split("\n}\n", 1)[0] + "\n}")["duration_ok"])

    def test_no_ledger_saves_the_sample_without_touching_tones_md(self):
        code, _, _ = self.run_voice(self.confirm("--no-ledger"))
        self.assertEqual(code, 0)
        self.assertTrue((self.project / "tones" / "林云舟.mp3").is_file())
        self.assertFalse((self.project / "tones" / "tones.md").exists())

    def test_other_characters_and_manual_notes_survive_a_ledger_update(self):
        (self.project / "tones").mkdir()
        original = (voice.TONES_TEMPLATE + "| 周雨 | `zh_female_example` | 25岁女性，清亮 | `tones/周雨.mp3` | v1 · 已确认 |\n"
                    "\n人工备注：周雨的样音在 v2 换过一次。\n")
        (self.project / "tones" / "tones.md").write_text(original, encoding="utf-8")
        code, _, errors = self.run_voice(self.confirm())
        self.assertEqual(code, 0, errors)
        tones = self.tones()
        self.assertIn("| 周雨 | `zh_female_example` | 25岁女性，清亮 | `tones/周雨.mp3` | v1 · 已确认 |", tones)
        self.assertIn("人工备注：周雨的样音在 v2 换过一次。", tones)
        self.assertIn(voice.PLACEHOLDER_SPEC, tones)  # voice_spec is not invented when neither the flag nor an older row has it
        self.assertLess(tones.index("| 周雨 |"), tones.index("| 林云舟 |"))
        self.assertEqual(len(list((self.project / "back" / "tones").glob("tones-*.md"))), 1)

    def test_without_a_selected_tts_model_nothing_is_sent(self):
        code, _, errors = self.run_voice(["--character", "林云舟", "--speaker", "zh_male_example", "--text", TEXT, "--project-root",
                                          str(self.project), "--model", "doubao-seed-tts-3-0", "--confirm"])
        self.assertEqual((code, self.calls), (1, []))  # a model arkcli might take is still not the user's choice
        self.assertIn("is not among the tts models the user selected (doubao-seed-tts-2.0)", errors)
        film.model_selection_path(self.project).unlink()
        preview = ["--character", "林云舟", "--text", TEXT, "--project-root", str(self.project)]
        client = ["--character", "林云舟", "--speaker", "zh_male_example", "--text", TEXT, "--project-root", str(self.project), "--dry-run"]
        for argv in (preview, client, self.confirm()):
            code, output, errors = self.run_voice(argv)
            self.assertEqual((code, self.calls), (1, []))
            self.assertIn("no TTS model was given and the project has no selected tts model", errors)
            self.assertIn("ark_film_models.py select", errors)
            self.assertNotIn("OFFLINE PREVIEW ONLY", output)
        self.assertFalse((self.project / "tones").exists())

    def test_the_selected_tts_model_runs_on_its_own_profile(self):
        select_tts(self.project, profile="agent-plan")
        code, output, errors = self.run_voice(self.confirm())
        self.assertEqual((code, self.calls[0][:4]), (0, ["+gen", "--profile", "agent-plan", "--modality"]))  # no --profile was given
        self.assertEqual(self.calls[0][self.calls[0].index("--model") + 1], TTS_MODEL)
        self.assertIn('"profile": "agent-plan"', output)
        code, _, errors = self.run_voice(self.confirm("--profile", "platform"))
        self.assertEqual((code, self.calls[1:] and self.calls[1][:2]), (1, []))
        self.assertIn("was selected on profile 'agent-plan', not 'platform'", errors)

    def test_missing_speaker_or_empty_text_stops_before_arkcli(self):
        for argv in (["--character", "林云舟", "--text", TEXT, "--dry-run", "--project-root", str(self.project)],
                     ["--character", "林云舟", "--speaker", "zh_male_example", "--text", "  ", "--project-root", str(self.project)]):
            with redirect_stderr(io.StringIO()) as errors:
                self.assertEqual(voice.main(argv), 1)
            self.assertIn("error:", errors.getvalue())
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
