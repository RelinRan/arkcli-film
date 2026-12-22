import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


models = load("ark_film_models")
film = load("ark_film_generate")
TARGET = {"prefix": ["arkcli"], "name": "arkcli", "mode": "exe"}
FLASH, PRO, SEEDREAM, TTS2, AUDIO, PLAN = ("doubao-seedance-2-5-flash", "doubao-seedance-2-6", "doubao-seedream-5-5",
                                           "doubao-seed-tts-2-0", "doubao-seed-audio-1-5", "agent-plan")


def catalog(name, version, display, lifecycle="Published", outputs=("video",), inputs=("text",)):
    return {"name": name, "primary_version": version, "display_name": display, "lifecycle_status": lifecycle,
            "output_modalities": list(outputs or ()), "input_modalities": list(inputs)}


def charge(name, state, **flags):
    item = {"FoundationModelName": name, "State": state, "SubServices": [{"SubService": "base", "Status": state}]}
    item.update(flags)
    return item


def resolved(endpoint, status, model, version, modality):
    return {"resource_id": endpoint, "endpoint_status": status, "endpoint_model_type": "FoundationModel",
            "model_id": model + "-" + version, "model_name": model, "model_version": version, "generation_modality": modality}


class FakeArk:
    """arkcli answers in the shapes recorded from 1.0.50: profiles, catalog, entitlements, resources, resolution, TTS previews."""

    total = 5

    def __init__(self):
        self.calls = []
        self.fail = {}  # predicate(argv) -> error to raise, for simulating a failed step
        self.names, self.types, self.active, self.logged_in = ["plat"], ["platform"], "plat", True
        self.catalog = {
            "video": [catalog(PRO, "261215", "Doubao-Seedance-2.6"), catalog(FLASH, "261115", "Doubao-Seedance-2.5-flash"),
                      catalog("doubao-seedance-1-0-pro-fast", "251015", "Doubao-Seedance-1.0-pro-fast", "Retiring"),
                      catalog("doubao-seedance-1-5-pro", "251215", "Doubao-Seedance-1.5-pro", "Shutdown"),
                      catalog("doubao-seedance-9-0", "270101", "Doubao-Seedance-9.0"),
                      catalog("doubao-music", None, "Doubao-音乐大模型", None, outputs=None)],
            "image": [catalog(SEEDREAM, "261028", "Doubao-Seedream-5.5", outputs=("image",)),
                      catalog("doubao-seedream-5-0-pro", "260628", "Doubao-Seedream-5.0-pro", outputs=("image",))],
            "tts": [catalog("doubao-seed-realtime-1-0", None, "Doubao-Seed-Realtime-1.0", None, inputs=("audio",)),
                    catalog(TTS2, None, "Doubao-语音合成-2.0", None, outputs=("audio",)),
                    catalog("doubao-seed-tts-3-0", None, "Doubao-Seed-TTS-3.0", None, outputs=("audio",)),
                    catalog("doubao-seed-voice-design", None, "Doubao-音色设计", None),
                    catalog(AUDIO, "261128", "Doubao-Seed-Audio-1.5", inputs=("audio", "video", "text", "image"),
                            outputs=("video", "audio"))],
        }
        self.pages = [[charge(PRO, "Unavailable", ActiveTips=["balance"]), charge(FLASH, "Available", ActiveTips=["balance"]),
                       charge(SEEDREAM, "Available"), charge("doubao-seedream-5-0-pro", "Unavailable", IsOverdue=True),
                       charge(AUDIO, "Unavailable")]]
        self.resources = {
            ("plat", "video"): [{"id": "ep-1", "resource_kind": "endpoint", "invocable": True, "is_default": True},
                                {"id": "ep-2", "resource_kind": "endpoint", "invocable": True}],
            ("plat", "image"): [{"id": "ep-3", "resource_kind": "endpoint", "invocable": True}],
        }
        self.resolved = {"ep-1": resolved("ep-1", "Running", FLASH, "261115", "video"),
                         "ep-2": resolved("ep-2", "Stopped", FLASH, "261115", "video"),
                         "ep-3": resolved("ep-3", "Running", SEEDREAM, "261028", "image")}
        self.tts_accepted = {"doubao-seed-tts-2.0"}

    def __call__(self, target, argv, env):
        argv = list(argv)
        self.calls.append(argv)
        assert "--confirm" not in argv and "activate" not in argv and "deploy" not in argv, argv
        for refuses, error in self.fail.items():
            if refuses(argv):
                raise error
        if argv[:2] == ["auth", "status"]:
            return {"logged_in": self.logged_in, "profiles_summary.#.name": self.names, "profiles_summary.#.type": self.types,
                    "active_profile.name": self.active}[argv[-1]]
        if argv[:2] == ["models", "search"]:
            return {"items": self.catalog[argv[argv.index("--modality") + 1]]}
        if argv[:2] == ["api", models.CHARGE_ITEMS]:
            page = json.loads(argv[argv.index("--params") + 1])["PageNumber"]
            items = self.pages[page - 1] if page <= len(self.pages) else []
            return {"ResponseMetadata": {}, "Result": {"Items": items, "PageNumber": page, "PageSize": 100, "TotalCount": self.total}}
        if argv[:2] == ["resources", "list"]:
            modality = argv[argv.index("--modality") + 1]
            profile = argv[argv.index("--profile") + 1] if "--profile" in argv else self.active
            return {"profile": profile, "type": dict(zip(self.names, self.types)).get(profile), "modality": modality,
                    "items": self.resources.get((profile, modality), []), "current_default": "ep-1", "item_count": 0}
        if argv[:2] == ["resources", "resolve"]:
            data = self.resolved.get(argv[2])
            if data is None:
                raise film.CliFailure(f"arkcli exit=1; type=not_found; endpoint {argv[2]} not found", error_type="not_found")
            return data
        if argv[:1] == ["+gen"]:
            call = argv[argv.index("--model") + 1]
            if call in self.tts_accepted:
                return {"schema_version": "preview.v1", "dry_run": True, "mode": "client_preview"}
            raise film.CliFailure('arkcli exit=2; type=validation; 音频当前仅支持 doubao-seed-tts-2.0（别名 seed-tts-2.0），不支持 --model "'
                                  + call + '"', error_type="validation", not_submitted=True)
        raise AssertionError("unexpected arkcli call: " + " ".join(argv))


class ModelsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "proj"
        (self.project / "assets").mkdir(parents=True)
        self.ark = FakeArk()
        version = type("Process", (), {"returncode": 0, "stdout": "arkcli version 1.0.50\n", "stderr": ""})()
        for patcher in (mock.patch.object(models, "load_runner", return_value=film),
                        mock.patch.object(models.subprocess, "run", return_value=version),
                        mock.patch.object(film, "resolve_cli", return_value=TARGET),
                        mock.patch.object(film, "run_cli", side_effect=self.ark)):
            self.addCleanup(patcher.stop)
            patcher.start()

    def run_main(self, argv):
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            code = models.main(argv)
        return code, output.getvalue(), errors.getvalue()

    def listing(self, modalities=models.MODALITIES):
        return models.discover(models.Cli(film), modalities)

    @staticmethod
    def names(rows):
        return [row["model"] for row in rows]

    def test_platform_profile_crosses_catalog_with_entitlements_and_endpoints(self):
        report = self.listing()
        video = report["modalities"]["video"]
        self.assertEqual([(row["id"], row["kind"]) for row in video["selectable"]],
                         [("doubao-seedance-2-5-flash-261115", "model"), ("ep-1", "endpoint")])
        self.assertEqual(video["selectable"][1]["note"], "接入点 Running（profile 默认）")
        self.assertIn("ep-2（Stopped）", video["selectable"][0]["note"])  # a stopped endpoint is reported, never offered
        self.assertEqual(self.names(video["not_activated"]), [PRO])
        self.assertEqual(video["not_activated"][0]["reason"], "权益 Unavailable")  # ActiveTips also appear on activated models
        self.assertEqual(self.names(video["retiring"]), ["doubao-seedance-1-0-pro-fast"])
        self.assertEqual(self.names(video["shutdown"]), ["doubao-seedance-1-5-pro"])
        self.assertEqual(self.names(video["unverified"]), ["doubao-seedance-9-0"])  # absent from the entitlement list
        self.assertNotIn("doubao-music", sum((self.names(rows) for rows in video.values()), []))  # no video output
        image = report["modalities"]["image"]
        self.assertEqual([row["id"] for row in image["selectable"]], ["doubao-seedream-5-5-261028", "ep-3"])
        self.assertEqual(image["not_activated"][0]["reason"], "权益 Unavailable（欠费）")
        self.assertEqual(report["meta"]["cli_version"], "1.0.50")
        self.assertEqual(report["meta"]["profiles"], [{"name": "plat", "type": "platform"}])
        self.assertEqual(report["meta"]["failures"], [])
        self.assertEqual(report["meta"]["entitlement_items"], 5)

    def test_queries_are_read_only_and_force_a_fresh_catalog(self):
        self.listing()
        searches = [call for call in self.ark.calls if call[:2] == ["models", "search"]]
        self.assertEqual([call[call.index("--modality") + 1] for call in searches], ["video", "image", "tts"])
        for call in searches:
            self.assertIn("--refresh-cache", call)
            self.assertIn("--include-deprecated", call)  # retired models are listed in their own groups
        params = [json.loads(call[call.index("--params") + 1]) for call in self.ark.calls if call[:2] == ["api", models.CHARGE_ITEMS]]
        self.assertEqual(params, [{"PageNumber": 1, "PageSize": 100, "Fields": ["Base", "SubServices"]}])
        self.assertNotIn("--profile", next(call for call in self.ark.calls if call[:2] == ["resources", "list"]))
        self.assertTrue(all("--profile" not in call for call in self.ark.calls))  # the active profile is used as is
        for call in self.ark.calls:
            if call[:1] == ["+gen"]:  # the TTS probe is a zero-network client preview
                self.assertIn("--dry-run", call)
                self.assertEqual(call[call.index("--modality") + 1], "audio")
                self.assertIn("--save-to=", call)  # nothing is saved by the preview

    def test_tts_needs_both_an_accepted_call_name_and_account_evidence(self):
        tts = self.listing(("tts",))["modalities"]["tts"]
        self.assertEqual(tts["selectable"], [])
        self.assertEqual(self.names(tts["not_activated"]), [TTS2, AUDIO])
        self.assertIn("未配置 agent-plan / agent-plan-team profile", tts["not_activated"][0]["reason"])
        self.assertIn("arkcli 不接受", tts["not_activated"][1]["reason"])
        self.assertEqual(self.names(tts["unverified"]), ["doubao-seed-tts-3-0"])
        self.assertIn("权益列表中没有该模型", tts["unverified"][0]["reason"])
        listed = sum((self.names(rows) for rows in tts.values()), [])
        self.assertNotIn("doubao-seed-voice-design", listed)  # not a synthesis family
        self.assertNotIn("doubao-seed-realtime-1-0", listed)  # not text to speech
        probes = [call[call.index("--model") + 1] for call in self.ark.calls if call[:1] == ["+gen"]]
        self.assertEqual(probes[0], "doubao-seed-tts-2.0")  # the catalog name doubao-seed-tts-2-0 is not what arkcli accepts
        self.assertEqual(probes[1:], ["doubao-seed-tts-3.0", "doubao-seed-tts-3-0", "doubao-seed-audio-1.5", AUDIO])

    def test_an_activated_audio_model_the_cli_cannot_call_is_listed_as_manual(self):
        self.ark.pages[0][-1] = charge(AUDIO, "Available")
        tts = self.listing(("tts",))["modalities"]["tts"]
        self.assertEqual(self.names(tts["manual"]), [AUDIO])
        self.assertEqual((tts["selectable"], tts["not_activated"] and self.names(tts["not_activated"])), ([], [TTS2]))

    def test_plan_profiles_contribute_plan_models_and_make_tts_selectable(self):
        self.ark.names, self.ark.types, self.ark.active = ["plat", PLAN], ["platform", "agent-plan"], PLAN
        self.ark.resources[(PLAN, "video")] = [{"id": "doubao-seedance-2.6", "resource_kind": "model", "invocable": True}]
        self.ark.pages[0][0]["State"] = "Unavailable"
        report = self.listing()
        video = report["modalities"]["video"]["selectable"]
        self.assertEqual([(row["id"], row["kind"], row.get("profile")) for row in video],
                         [("doubao-seedance-2.6", "plan", PLAN), ("doubao-seedance-2-5-flash-261115", "model", "plat"), ("ep-1", "endpoint", "plat")])
        tts = report["modalities"]["tts"]["selectable"]
        self.assertEqual([(row["id"], row["kind"], row.get("profile")) for row in tts], [("doubao-seed-tts-2.0", "plan", PLAN)])
        switched = [call for call in self.ark.calls if "--profile" in call]
        self.assertEqual([call[call.index("--profile") + 1] for call in switched], ["plat"] * 6)  # 2 resource lists + 3 resolves + entitlements; the active plan profile is never named
        self.assertEqual(report["meta"]["plan_profiles"], [PLAN])
        self.assertEqual(report["meta"]["entitlement_profile"], "plat")  # the account's entitlements, not the plan's
        code, output, errors = self.run_main(["list"])
        self.assertEqual((code, errors), (0, ""))
        self.assertIn("账号权益读取自 profile plat", output)
        self.assertIn("权益 Available（在 profile plat 上核对）", output)
        code, output, errors = self.run_main(["select", "--project-root", str(self.project), "--tts", "doubao-seed-tts-2.0",
                                              "--video", "doubao-seedance-2.6", "--video", "ep-1", "--video", "doubao-seedance-2-5-flash-261115"])
        self.assertEqual((code, errors), (0, ""))
        self.assertIn(f"执行器自动以 `--profile {PLAN}` 调用", output)
        chosen = {kind: {model_id: item["profile"] for model_id, item in entry["choices"].items()}
                  for kind, entry in film.load_model_selection(self.project)["models"].items()}
        self.assertEqual(chosen, {"video": {"doubao-seedance-2.6": PLAN, "ep-1": "plat", "doubao-seedance-2-5-flash-261115": "plat"},
                                  "tts": {"doubao-seed-tts-2.0": PLAN}})
        self.assertEqual(film.check_model_selection(self.project, "tts", "doubao-seed-tts-2.0"), PLAN)
        self.assertEqual(film.check_model_selection(self.project, "video", "ep-1"), "plat")  # the platform endpoint stays on its own profile
        self.assertEqual(film.check_model_selection(self.project, "video", "doubao-seedance-2-5-flash-261115"), "plat")  # a model ID runs where its entitlement was read

    def test_without_a_platform_profile_the_plan_lists_only_what_it_offers(self):
        self.ark.names, self.ark.types, self.ark.active = [PLAN], ["agent-plan"], PLAN
        self.ark.resources[(PLAN, "video")] = [{"id": "doubao-seedance-2.6", "resource_kind": "model", "invocable": True}]
        self.ark.fail = {lambda argv: argv[:2] == ["api", models.CHARGE_ITEMS]: film.CliFailure("arkcli exit=1; type=auth; plan keys cannot read entitlements")}
        report = self.listing(("video",))
        video = report["modalities"]["video"]
        self.assertEqual([(row["id"], row["kind"], row["profile"]) for row in video["selectable"]], [("doubao-seedance-2.6", "plan", PLAN)])
        self.assertEqual([(row["model"], row["reason"]) for row in video["unverified"]],
                         [(FLASH, "权益查询失败或未登录"), ("doubao-seedance-9-0", "权益查询失败或未登录")])  # the plan lists neither and the account could not be asked
        self.assertTrue(all("--profile" not in call for call in self.ark.calls))  # there is no other profile to name
        self.assertEqual((report["meta"]["entitlement_profile"], report["meta"]["failures"][0]["step"]), (None, "charge items"))

    def test_a_model_listed_by_a_plan_whose_resource_query_failed_stays_unverified(self):
        self.ark.names, self.ark.types = ["plat", PLAN], ["platform", "agent-plan"]
        self.ark.pages[0][1]["State"] = "Unavailable"
        self.ark.fail = {lambda argv: argv[:2] == ["resources", "list"] and "--profile" in argv: film.CliFailure("exit=1; plan tier missing")}
        video = self.listing(("video",))["modalities"]["video"]
        reasons = {row["model"]: row["reason"] for row in video["unverified"]}
        self.assertEqual(reasons[FLASH], "套餐 profile 的资源查询失败")
        self.assertEqual(reasons[PRO], "套餐 profile 的资源查询失败")  # the plan that failed might be what offers it
        self.assertEqual((video["selectable"], self.names(video["not_activated"])), ([], []))

    def test_a_failed_step_leaves_its_evidence_unknown(self):
        self.ark.fail = {lambda argv: argv[:2] == ["api", models.CHARGE_ITEMS]: film.CliFailure("arkcli exit=1; type=error; expired")}
        report = self.listing(("video",))
        video = report["modalities"]["video"]
        self.assertEqual((video["selectable"], video["not_activated"]), ([], []))
        self.assertEqual(self.names(video["unverified"]), [PRO, FLASH, "doubao-seedance-9-0"])
        self.assertTrue(all(row["reason"] == "权益查询失败或未登录" for row in video["unverified"]))
        self.assertEqual(report["meta"]["failures"], [{"step": "charge items", "error": "arkcli exit=1; type=error; expired"}])
        code, output, _ = self.run_main(["list", "--modality", "video"])
        self.assertEqual((code, "失败 charge items" in output), (2, True))

    def test_a_failed_catalog_is_reported_as_missing_not_as_no_models(self):
        self.ark.fail = {lambda argv: argv[:2] == ["models", "search"]: film.CliFailure("arkcli exit=1; type=error; offline")}
        report = self.listing(("video",))
        self.assertEqual(report["modalities"]["video"], models.new_groups())
        self.assertEqual(report["meta"]["failures"][0]["step"], "catalog video")

    def test_a_failed_endpoint_resolution_does_not_offer_that_endpoint(self):
        self.ark.fail = {lambda argv: argv[:2] == ["resources", "resolve"] and argv[2] == "ep-1": film.CliFailure("exit=1; forbidden")}
        video = self.listing(("video",))["modalities"]["video"]
        self.assertEqual([row["id"] for row in video["selectable"]], ["doubao-seedance-2-5-flash-261115"])
        self.assertEqual([(row["id"], row["reason"]) for row in video["unverified"] if row["id"] == "ep-1"],
                         [("ep-1", "接入点未能解析（状态未知），未纳入可选")])  # listed, never dropped silently
        self.assertEqual([(row["id"], row["note"]) for row in video["selectable"]], [("doubao-seedance-2-5-flash-261115", "权益 Available；接入点 ep-2（Stopped）")])

    def test_without_a_login_nothing_is_claimed_about_the_account(self):
        for names, types, logged, error in (([], [], True, "arkcli 报告没有 profile；请先登录"),
                                            (["plat"], ["platform"], False, "arkcli 报告未登录；请先登录")):
            self.ark.names, self.ark.types, self.ark.logged_in = names, types, logged
            self.ark.calls.clear()
            report = self.listing(("video",))
            self.assertFalse(any(call[:2] == ["api", models.CHARGE_ITEMS] for call in self.ark.calls))
            self.assertTrue(all(row["reason"] == "权益查询失败或未登录" for row in report["modalities"]["video"]["unverified"]))
            self.assertEqual((report["meta"]["profiles"], report["meta"]["failures"][0]), ([], {"step": "auth status", "error": error}))

    def test_entitlement_pages_are_read_until_the_recorded_total(self):
        self.ark.pages = [self.ark.pages[0][:2], self.ark.pages[0][2:]]
        states = models.Cli(film).charge_items()["states"]
        self.assertEqual(len(states), 5)
        self.assertEqual([json.loads(call[call.index("--params") + 1])["PageNumber"]
                          for call in self.ark.calls if call[:2] == ["api", models.CHARGE_ITEMS]], [1, 2])
        self.ark.calls.clear()
        self.ark.total = 7  # the pages stop short of the recorded total
        cli = models.Cli(film)
        self.assertIsNone(cli.charge_items())
        self.assertIn("不完整", cli.failures[0]["error"])
        self.ark.total, self.ark.pages = 2, [[charge(PRO, "Available")], [charge(PRO, "Unavailable")]]
        self.assertEqual(models.Cli(film).charge_items()["states"][PRO]["state"], "Conflict")

    def test_list_json_omits_internal_evidence_and_exits_zero_when_complete(self):
        code, output, errors = self.run_main(["list", "--json"])
        self.assertEqual((code, errors), (0, ""))
        report = json.loads(output)
        self.assertEqual(sorted(report), ["meta", "modalities"])
        self.assertEqual(sorted(report["modalities"]), ["image", "tts", "video"])
        code, output, _ = self.run_main(["list", "--modality", "video"])
        self.assertEqual(code, 0)
        self.assertIn("## 视频（video）", output)
        self.assertNotIn("## 图片", output)
        self.assertIn("python scripts/ark_film_models.py select --video <调用 ID>", output)
        self.assertNotIn("--tts", output)

    def test_select_refuses_models_outside_the_selectable_set_and_writes_nothing(self):
        root = ["--project-root", str(self.project)]
        code, _, errors = self.run_main(["select"] + root + ["--video", "doubao-seedance-2-6-261215", "--video", "../x"])
        self.assertEqual(code, 1)
        self.assertIn("不在可选清单中", errors)
        self.assertIn("`ep-1`", errors)
        self.assertIn("不是合法的模型或接入点 ID", errors)
        self.assertIn("未改动", errors)
        code, _, errors = self.run_main(["select"] + root + ["--tts", "doubao-seed-tts-2.0"])
        self.assertEqual(code, 1)  # arkcli would take it, but this identity has no Agent Plan profile
        self.assertIn("语音", errors)
        code, _, errors = self.run_main(["select"] + root)
        self.assertEqual((code, "至少传一个" in errors), (1, True))
        self.assertFalse(film.model_selection_path(self.project).exists())

    def test_select_records_the_users_choice_and_the_executor_only_passes_those_models(self):
        code, output, errors = self.run_main([
            "select", "--project-root", str(self.project), "--video", "ep-1", "--video", "doubao-seedance-2-5-flash-261115",
            "--video", "ep-1", "--image", "doubao-seedream-5-5-261028"])
        self.assertEqual((code, errors), (0, ""))
        self.assertIn("默认 `ep-1`", output)
        selection = film.load_model_selection(self.project)
        self.assertEqual(selection["schema"], "arkcli-film.models.v1")
        name = {"model": FLASH, "display_name": "Doubao-Seedance-2.5-flash"}
        video = dict(selection["models"]["video"], verified_at="<time>")
        self.assertEqual(video, {
            "default": "ep-1", "allowed": ["ep-1", "doubao-seedance-2-5-flash-261115"], "verified_at": "<time>",
            "choices": {"ep-1": dict(name, kind="endpoint", profile="plat", status="Running"),
                        "doubao-seedance-2-5-flash-261115": dict(name, kind="model", profile="plat", status="Available")}})
        self.assertRegex(selection["models"]["video"]["verified_at"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2} [+-]\d{4}$")
        self.assertNotIn("tts", selection["models"])
        for given, expected in ((None, "plat"), ("plat", "plat")):  # a choice runs on the profile it was verified on
            self.assertEqual(film.check_model_selection(self.project, "video", "ep-1", given), expected)
        with self.assertRaisesRegex(film.ModelNotSelected, "was selected on profile 'plat', not 'other'"):
            film.check_model_selection(self.project, "video", "ep-1", "other")
        plan = film.plan_request({"model": "doubao-seedream-5-5-261028", "prompt": "x"}, "image", self.project)
        self.assertEqual((plan["route"], plan["profile"], plan["argv"][:2]), ("api", "plat", ["--profile", "plat"]))
        for kind, model in (("video", "ep-2"), ("video", "doubao-seedance-2-6-261115"), ("image", "ep-1"), ("tts", "doubao-seed-tts-2.0")):
            with self.subTest(kind=kind, model=model), self.assertRaises(film.ModelNotSelected):
                film.check_model_selection(self.project, kind, model)
        code, output, _ = self.run_main(["show"] + ["--project-root", str(self.project)])
        self.assertEqual(code, 0)
        self.assertIn("允许 `ep-1`、`doubao-seedance-2-5-flash-261115`", output)
        self.assertIn("语音：未选择", output)
        image = dict(selection["models"]["image"])
        code, output, _ = self.run_main(["select", "--project-root", str(self.project), "--video", "doubao-seedance-2-5-flash-261115"])
        self.assertEqual(code, 0)
        self.assertIn("原文件备份到", output)  # a replaced selection is backed up like any other project file
        self.assertIn("沿用", output)  # a category not chosen this time keeps its earlier entry
        backups = list((self.project / "back" / "settings").glob("models-*.json"))
        self.assertEqual(json.loads(backups[0].read_text(encoding="utf-8"))["models"]["video"]["default"], "ep-1")
        current = film.load_model_selection(self.project)["models"]
        self.assertEqual((list(current), current["video"]["allowed"]), (["video", "image"], ["doubao-seedance-2-5-flash-261115"]))
        self.assertEqual(current["image"], image)
        film.model_selection_path(self.project).write_bytes(b"{corrupt")
        code, output, _ = self.run_main(["select", "--project-root", str(self.project), "--video", "ep-1"])
        self.assertEqual((code, film.load_model_selection(self.project)["models"]["video"]["default"]), (0, "ep-1"))
        self.assertEqual([path.read_bytes() for path in (self.project / "back" / "settings").glob("models-*.json") if b"corrupt" in path.read_bytes()],
                         [b"{corrupt"])  # the unreadable original is kept too
        self.assertFalse(list((self.project / "settings").glob("*.lock")))

    def test_an_explicit_endpoint_is_selected_only_after_it_is_resolved_and_verified(self):
        path = film.model_selection_path(self.project)

        def attempt(resolve, accepted):
            self.ark.resolved["ep-9"] = resolve
            self.ark.calls.clear()
            code, _, errors = self.run_main(["select", "--project-root", str(self.project), "--video", "ep-9"])
            self.assertEqual(code, 0 if accepted else 1, errors)
            self.assertEqual([call[2] for call in self.ark.calls if call[:2] == ["resources", "resolve"]],
                             ["ep-1", "ep-2", "ep-3", "ep-9"])
            return errors

        attempt(resolved("ep-9", "Running", FLASH, "261115", "video"), True)
        self.assertEqual(film.load_model_selection(self.project)["models"]["video"]["default"], "ep-9")
        errors = attempt(resolved("ep-9", "Stopped", FLASH, "261115", "video"), False)
        self.assertIn("接入点状态为 Stopped", errors)
        errors = attempt(resolved("ep-9", "Running", PRO, "261215", "video"), False)  # official, but not activated
        self.assertIn("不是官方在售且权益 Available 的模型", errors)
        attempt(resolved("ep-9", "Running", SEEDREAM, "261028", "image"), False)  # another modality
        errors = attempt(None, False)  # not resolvable on this identity
        self.assertIn("无法解析", errors)
        self.assertEqual(film.load_model_selection(self.project)["models"]["video"]["default"], "ep-9")  # refusals never write

    def test_an_unreadable_selection_blocks_instead_of_falling_back_to_any_model(self):
        path = film.model_selection_path(self.project)
        path.parent.mkdir(parents=True)
        for content, expected in ((b"{not json", "is not valid UTF-8 JSON"), (b'{"models": []}', "has no models object"),
                                  (b"\xff\xfe", "is not valid UTF-8 JSON")):
            path.write_bytes(content)
            with self.subTest(content=content), self.assertRaisesRegex(film.ModelNotSelected, expected):
                film.check_model_selection(self.project, "video", "ep-1")
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaisesRegex(film.ModelNotSelected, "no video model has been selected"):
                film.check_model_selection(empty, "video", "ep-1")
        path.unlink()
        code, output, _ = self.run_main(["show", "--project-root", str(self.project)])
        self.assertEqual((code, "尚未选择模型" in output), (1, True))
        path.write_text('{"models": {"video": {"allowed": []}}}', encoding="utf-8")
        with self.assertRaisesRegex(film.ModelNotSelected, "no video model has been selected"):
            film.check_model_selection(self.project, "video", "ep-1")

    def test_helpers(self):
        self.assertEqual(models.dotted("doubao-seed-tts-2-0"), "doubao-seed-tts-2.0")
        self.assertEqual(models.dotted("ve-tts"), "ve-tts")
        self.assertEqual(models.versioned_id({"name": "ve-tts", "primary_version": None}), "ve-tts")
        self.assertTrue(models.same_model("doubao-seedance-2.6", catalog(PRO, "261215", "x")))
        self.assertTrue(models.same_model(PRO + "-261215", catalog(PRO, "261215", "x")))
        self.assertFalse(models.same_model("doubao-seedance-2-5-flash", catalog(PRO, "261215", "x")))
        self.assertEqual(models.lifecycle_of(catalog("a", None, "旧模型（已下线）", None)), "Shutdown")
        self.assertIsNone(models.lifecycle_of(catalog("a", None, "模型", None)))


if __name__ == "__main__":
    unittest.main()
