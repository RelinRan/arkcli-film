#!/usr/bin/env python3
"""List the Ark models this identity can use for a film project and record the user's choice.

  list    read-only: the official catalog crossed with what the account has activated, per modality
          (video, image, tts), with the IDs a request may call
  select  check the user's choice against the same live evidence, then write <project>/settings/models.json
  show    print the recorded choice (offline)

`list` runs read-only arkcli queries only: the public catalog, the account's model entitlements, each
profile's resources, endpoint resolution and zero-network client previews. Nothing here generates media,
activates a model, deploys an endpoint or changes a profile; the only file written is settings/models.json,
and an earlier selection is copied to <project>/back/ first.
"""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODALITIES = ("video", "image", "tts")
GENERATION = ("video", "image")
LABELS = {"video": "视频", "image": "图片", "tts": "语音"}
PLATFORM = "platform"
PLAN_TYPES = ("agent-plan", "agent-plan-team")
# Speech synthesis families of the public catalog. Image and video models are selected by their structured
# modality metadata; the audio catalog carries no task types, so TTS is scoped by family and must also take
# text and return audio. Add a family here when Ark ships another speech synthesis line.
TTS_FAMILIES = ("doubao-seed-tts-", "ve-tts", "doubao-seed-audio-")
CHARGE_ITEMS = "model.list_model_charge_items"
CHARGE_PAGE_SIZE, CHARGE_PAGE_LIMIT = 100, 20
ENDPOINT_LIMIT = 50
DEPRECATED = re.compile(r"废弃|下线|已下架|deprecated", re.I)
ENDPOINT_ID = re.compile(r"ep-[A-Za-z0-9-]{1,80}")
CALL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}")
KIND_NAMES = {"model": "模型 ID", "endpoint": "接入点", "plan": "套餐模型"}
GROUPS = (
    ("selectable", "可选：Ark 官方支持且当前身份已开通"),
    ("manual", "已开通，但当前 arkcli 不能调用（样音需按 tts.md 手工生成）"),
    ("not_activated", "Ark 官方支持，当前身份未开通或未配置"),
    ("retiring", "下线中（不建议新接入）"),
    ("shutdown", "已下线"),
    ("unverified", "未核实（证据不足，不能当作已开通，也不能当作未开通）"),
)
SCHEMA = "arkcli-film.models.v1"


class ModelsError(RuntimeError):
    """The listing or the selection cannot be completed as asked."""


def load_runner():
    """The arkcli transport lives in the sibling runner; both keep their file names inside a project."""
    source = HERE / "ark_film_generate.py"
    spec = importlib.util.spec_from_file_location("ark_film_generate", source)
    module = importlib.util.module_from_spec(spec)
    # A read-only listing must not create __pycache__ in the project's scripts directory.
    exec(compile(spec.loader.get_source("ark_film_generate"), str(source), "exec"), module.__dict__)
    return module


def dotted(name):
    """The call name arkcli's audio branch uses for a versioned TTS family: doubao-seed-tts-2-0 -> doubao-seed-tts-2.0."""
    return re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", name)


def versioned_id(item):
    version = item.get("primary_version")
    return item["name"] + (("-" + version) if isinstance(version, str) and version else "")


def lifecycle_of(item):
    status = item.get("lifecycle_status")
    if status in ("Published", "Retiring", "Shutdown"):
        return status
    return "Shutdown" if DEPRECATED.search(str(item.get("display_name") or "")) else None


def same_model(resource_id, item):
    """Whether a plan resource ID names this catalog model; plan IDs may keep the dotted display form."""
    base = item["name"].lower().replace(".", "-")
    version = item.get("primary_version")
    candidates = {base, base + "-" + version} if isinstance(version, str) and version else {base}
    return str(resource_id).lower().replace(".", "-") in candidates


def new_groups():
    return {key: [] for key, _ in GROUPS}


def endpoint_notes(endpoints):
    return "、".join(f"{ep['id']}（{ep.get('status') or '状态未知'}）" for ep in endpoints)


class Cli:
    """Read-only arkcli access. A failed step is recorded and leaves its evidence unknown instead of ending the listing."""

    def __init__(self, film):
        self.film = film
        self.target = film.resolve_cli()
        self.env = film.build_env()
        self.failures = []
        self.steps = 0

    def note(self, step, error):
        self.failures.append({"step": step, "error": str(error)[:600]})

    def run(self, step, argv):
        """Parsed JSON stdout, or None after a recorded failure."""
        self.steps += 1
        try:
            return self.film.run_cli(self.target, argv, self.env)
        except (self.film.CliFailure, self.film.NotSubmitted) as exc:
            self.note(step, exc)
            return None

    def version(self):
        self.steps += 1
        try:
            proc = subprocess.run(self.target["prefix"] + ["--version"], capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", env=self.env, check=False, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            self.note("arkcli --version", exc)
            return None
        found = re.search(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", proc.stdout or "")
        if proc.returncode or not found:
            self.note("arkcli --version", (proc.stderr or proc.stdout or "").strip()[:200] or f"exit {proc.returncode}")
            return None
        return found[0]

    def profiles(self):
        """{active, all: [(name, type)]}. Only profile names and types leave the CLI, never key material."""
        base = ["auth", "status", "--format", "json", "--transform"]
        logged = self.run("login state", base + ["logged_in"])
        if logged is False:
            self.note("auth status", "arkcli 报告未登录；请先登录")
            return None
        names = self.run("profile names", base + ["profiles_summary.#.name"])
        types = self.run("profile types", base + ["profiles_summary.#.type"])
        if names is None or types is None:
            return None
        paired = (isinstance(names, list) and isinstance(types, list) and len(names) == len(types)
                  and all(isinstance(name, str) and name and isinstance(kind, str) for name, kind in zip(names, types)))
        if not paired or not names:  # no profile at all proves nothing about any account
            self.note("auth status", "arkcli 报告没有 profile；请先登录" if not names else "profile 名称与类型未能成对返回")
            return None
        active = self.run("active profile", base + ["active_profile.name"])
        return {"active": active if isinstance(active, str) else None, "all": list(zip(names, types))}

    def catalog(self, modality):
        data = self.run(f"catalog {modality}", ["models", "search", "--modality", modality, "--include-deprecated",
                                                "--refresh-cache", "--format", "json"])
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            if data is not None:
                self.note(f"catalog {modality}", "输出里没有 items 列表")
            return None
        return [item for item in items if isinstance(item, dict) and isinstance(item.get("name"), str)]

    def charge_items(self, profile=None):
        """{states: {model name: {state, notes}}, total} from the entitlement list, or None when it was not read completely.

        `profile` names the platform profile to read on when the active profile is not a platform profile.
        """
        states, seen, page, total = {}, 0, 1, None
        while page <= CHARGE_PAGE_LIMIT:
            params = json.dumps({"PageNumber": page, "PageSize": CHARGE_PAGE_SIZE, "Fields": ["Base", "SubServices"]})
            argv = ["api", CHARGE_ITEMS, "--params", params]
            if profile:
                argv += ["--profile", profile]
            data = self.run("charge items" if page == 1 else f"charge items 第 {page} 页", argv + ["--format", "json"])
            result = data.get("Result") if isinstance(data, dict) else None
            items = result.get("Items") if isinstance(result, dict) else None
            if not isinstance(items, list):
                if data is not None:
                    self.note("charge items", "输出里没有 Result.Items")
                return None
            for item in items:
                seen += 1
                name, state = item.get("FoundationModelName"), item.get("State")
                if not isinstance(name, str) or not name:
                    continue
                if name in states and states[name]["state"] != state:
                    state = "Conflict"  # the same model reported with two states: neither is trusted
                limited = any(isinstance(service, dict) and service.get("IsLimitedActivation") for service in (item.get("SubServices") or []))
                notes = [label for flag, label in ((item.get("IsOverdue"), "欠费"), (item.get("IsRetiring") or item.get("IsDeprecated"), "下线中"),
                                                   (limited, "开通受限")) if flag]
                states[name] = {"state": state if isinstance(state, str) else None, "notes": notes}
            if isinstance(result.get("TotalCount"), int):
                total = result["TotalCount"]
            if not items or (total is None and len(items) < CHARGE_PAGE_SIZE) or (total is not None and seen >= total):
                break
            page += 1
        else:
            self.note("charge items", f"翻了 {CHARGE_PAGE_LIMIT} 页仍未读完，清单可能不完整")
            return None
        if total is not None and seen < total:
            self.note("charge items", f"只读到 {seen}/{total} 项权益，清单不完整")
            return None
        return {"states": states, "total": total if total is not None else seen}

    def resources(self, profile, active, modality):
        argv = ["resources", "list"]
        if profile is not None and profile != active:
            argv += ["--profile", profile]
        step = f"resources {modality} [{profile or '当前 profile'}]"
        data = self.run(step, argv + ["--modality", modality, "--format", "json"])
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            if data is not None:
                self.note(step, "输出里没有 items 列表")
            return None
        return [item for item in items if isinstance(item, dict)]

    def endpoint(self, endpoint_id, profile, active, modality, listed):
        record = {"id": endpoint_id, "profile": profile, "modality": modality, "is_default": bool(listed.get("is_default")),
                  "resolved": False, "status": None, "generation_modality": None, "model_id": None, "model_name": None}
        argv = ["resources", "resolve", endpoint_id]
        if profile is not None and profile != active:
            argv += ["--profile", profile]
        data = self.run("resolve " + endpoint_id, argv + ["--format", "json"])
        if not isinstance(data, dict):
            if data is not None:
                self.note("resolve " + endpoint_id, "输出不是对象")
            return record
        text = lambda key: data.get(key) if isinstance(data.get(key), str) else None  # noqa: E731
        record.update(resolved=True, status=text("endpoint_status"), generation_modality=text("generation_modality"),
                      model_id=text("model_id"), model_name=text("model_name"))
        return record

    def tts_probe(self, name):
        """The call name the installed arkcli's audio branch accepts for this TTS model: zero-network client previews."""
        last = None
        for call in dict.fromkeys([dotted(name), name]):
            argv = ["+gen", "--modality", "audio", "--model", call, "--save-to=", "--no-open", "--format", "json",
                    "--dry-run", "--", "preview"]
            try:
                data = self.film.run_cli(self.target, argv, self.env)
            except self.film.CliFailure as exc:
                self.steps += 1
                last = exc
                if not exc.not_submitted:  # a client-side validation is a verdict; a transport failure is not
                    self.note("tts preview " + call, exc)
                continue
            self.steps += 1
            if isinstance(data, dict) and data.get("dry_run") is True:
                return {"id": call, "reason": None}
            self.note("tts preview " + call, "arkcli 没有返回客户端预览")
        reason = re.sub(r"^arkcli exit=\d+; type=\S+; ", "", str(last)) if last is not None else "arkcli 未返回客户端预览"
        reason = reason.split("，不支持")[0].strip() or "arkcli 拒绝了该模型"
        return {"id": None, "reason": reason[:200]}


def discover(cli, modalities=MODALITIES):
    """Gather the evidence and classify every catalog model of the requested modalities."""
    version = cli.version()
    profiles = cli.profiles()
    known = profiles["all"] if profiles else []
    active = profiles["active"] if profiles else None
    catalog = {modality: cli.catalog(modality) for modality in modalities}
    platform = [name for name, kind in known if kind == PLATFORM]
    # Entitlements are an account fact. They are read on the active profile when that is a platform profile; when a
    # plan profile is active they are read on the one platform profile, so the account is not mistaken for the plan.
    charge_profile = active if active in platform else (platform[0] if len(platform) == 1 else None)
    charge = cli.charge_items(charge_profile if charge_profile != active else None) if profiles else None
    if charge:
        charge["profile"] = charge_profile  # a model ID is called on the profile its entitlement was read on
    resources, endpoints, skipped = {}, [], 0
    for name, kind in known:
        if kind != PLATFORM and kind not in PLAN_TYPES:
            continue  # coding-plan image/video calls use platform endpoints with a post-paid key: covered by the platform profile
        for modality in GENERATION:
            if modality not in modalities:
                continue
            listed = resources.setdefault((name, modality), cli.resources(name, active, modality))
            if kind != PLATFORM or not listed:
                continue
            candidates = [item for item in listed
                          if item.get("resource_kind") == "endpoint" and ENDPOINT_ID.fullmatch(str(item.get("id") or ""))]
            room = max(0, ENDPOINT_LIMIT - len(endpoints))
            skipped += max(0, len(candidates) - room)
            endpoints += [cli.endpoint(item["id"], name, active, modality, item) for item in candidates[:room]]
    if skipped:
        cli.note("resolve", f"接入点超过 {ENDPOINT_LIMIT} 个，其余 {skipped} 个未解析")
    report = {
        "meta": {"cli_version": version, "checked_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z"),
                 "active_profile": active, "profiles": [{"name": name, "type": kind} for name, kind in known],
                 "plan_profiles": [name for name, kind in known if kind in PLAN_TYPES], "steps": cli.steps,
                 "failures": list(cli.failures), "entitlement_items": charge["total"] if charge else None,
                 "entitlement_profile": charge_profile if charge else None},
        "modalities": {},
        # Kept for `select`, which verifies an explicit endpoint against the same evidence.
        "evidence": {"charge": charge, "catalog": catalog},
    }
    for modality in modalities:
        if modality in GENERATION:
            report["modalities"][modality] = classify_generation(modality, catalog[modality], charge, resources, known, endpoints, active)
        else:
            report["modalities"][modality] = classify_tts(cli, catalog[modality], charge, known)
    return report


def classify_generation(modality, items, charge, resources, known, endpoints, active=None):
    groups = new_groups()
    if items is None:
        return groups
    kinds = dict(known)
    plan_lists = [(profile, resources.get((profile, modality))) for profile, kind in known if kind in PLAN_TYPES]
    states = charge["states"] if charge else None
    listed_models, attached = set(), set()
    for item in items:
        if modality not in (item.get("output_modalities") or []):
            continue
        name, model_id = item["name"], versioned_id(item)
        listed_models.add(name)
        row = {"model": name, "id": model_id, "version": item.get("primary_version") or "",
               "display_name": str(item.get("display_name") or name)}
        bound = [ep for ep in endpoints if ep["modality"] == modality and ep.get("model_id") in (model_id, name)]
        attached.update(ep["id"] for ep in bound)
        status = lifecycle_of(item)
        state = states.get(name) if states else None
        plan_ids, plan_unknown = [], False
        for profile, listed in plan_lists:
            if listed is None:
                plan_unknown = True
            else:
                plan_ids += [(str(other["id"]), profile) for other in listed if same_model(other.get("id", ""), item)]
        if status != "Published":
            group = {"Retiring": "retiring", "Shutdown": "shutdown"}.get(status, "unverified")
            if group == "unverified":
                row["reason"] = "目录未标注生命周期状态"
            if bound:
                row["endpoints"] = endpoint_notes(bound)
            groups[group].append(row)
        elif state is not None and state["state"] == "Available":
            on = charge.get("profile") if charge else None
            others = [ep for ep in bound if ep.get("status") != "Running"]
            groups["selectable"].append(dict(row, kind="model", profile=on, status="Available",
                                             note="权益 Available" + (f"（在 profile {on} 上核对）" if on and on != active else "")
                                             + ("；接入点 " + endpoint_notes(others) if others else "")))
            for ep in bound:
                if ep.get("status") == "Running":
                    groups["selectable"].append(dict(row, id=ep["id"], kind="endpoint", profile=ep["profile"], status="Running",
                                                     note="接入点 Running" + ("（profile 默认）" if ep["is_default"] else "")))
        elif plan_ids:
            for resource_id, profile in plan_ids:
                groups["selectable"].append(dict(row, id=resource_id, kind="plan", profile=profile,
                                                 note=f"套餐 profile {profile}（{kinds.get(profile)}）的可用模型"))
        elif plan_unknown:
            groups["unverified"].append(dict(row, reason="套餐 profile 的资源查询失败"))
        elif state is not None and state["state"] == "Unavailable":
            row["reason"] = "权益 Unavailable" + (f"（{'、'.join(state['notes'])}）" if state["notes"] else "")
            if bound:
                row["endpoints"] = endpoint_notes(bound)
            groups["not_activated"].append(row)
        elif state is not None:
            groups["unverified"].append(dict(row, reason=f"权益状态不一致（{state['state']}）"))
        elif states is None:
            groups["unverified"].append(dict(row, reason="权益查询失败或未登录"))
        else:
            groups["unverified"].append(dict(row, reason="权益列表中没有该模型"))
    # Every endpoint must appear somewhere: one that could not be attached to a catalog row of this
    # modality is reported as unverified instead of quietly disappearing from the list.
    for ep in endpoints:
        if ep["modality"] != modality or ep["id"] in attached:
            continue
        row = {"model": ep.get("model_name") or ep.get("model_id") or ep["id"], "id": ep["id"],
               "display_name": ep.get("model_name") or ep["id"], "version": ""}
        if not ep["resolved"]:
            row["reason"] = "接入点未能解析（状态未知），未纳入可选"
        elif ep.get("model_name") in listed_models:
            row["reason"] = f"接入点绑定的模型版本 {ep.get('model_id') or '未知'} 不在公共目录当前版本里（{ep.get('status') or '状态未知'}）"
        else:
            row["reason"] = f"接入点未对应到公共目录的模型（{ep.get('status') or '状态未知'}）"
        groups["unverified"].append(row)
    return groups


def classify_tts(cli, items, charge, known):
    groups = new_groups()
    if items is None:
        return groups
    plans = [name for name, kind in known if kind in PLAN_TYPES]
    states = charge["states"] if charge else None
    for item in items:
        name = item["name"]
        if not name.startswith(TTS_FAMILIES):
            continue
        if "text" not in (item.get("input_modalities") or []) or "audio" not in (item.get("output_modalities") or []):
            continue
        row = {"model": name, "id": versioned_id(item), "display_name": str(item.get("display_name") or name)}
        # The audio catalog carries no lifecycle for most speech models, so only an explicit end of life
        # is negative evidence here; the CLI preview and the account evidence decide the rest.
        status = lifecycle_of(item)
        if status in ("Retiring", "Shutdown"):
            groups["retiring" if status == "Retiring" else "shutdown"].append(row)
            continue
        unmarked = "；目录未标注生命周期状态" if status is None else ""
        probe = cli.tts_probe(name)
        state = states.get(name) if states else None
        available = state is not None and state["state"] == "Available"
        cli_note = "arkcli 接受" if probe["id"] else f"arkcli 不接受（{probe['reason']}）"
        if probe["id"] and plans:
            row.update(id=probe["id"], kind="plan", profile=plans[0], status="可用",
                       note=f"arkcli +gen audio 接受；套餐 profile {plans[0]}（额度与音色权限未核验）")
            groups["selectable"].append(row)
        elif probe["id"] and available:
            row.update(id=probe["id"], kind="model", profile=charge.get("profile") if charge else None,
                       note="arkcli +gen audio 接受；权益 Available")
            groups["selectable"].append(row)
        elif available:
            row.update(note=cli_note)
            groups["manual"].append(row)
        elif probe["id"]:
            row["reason"] = "arkcli +gen audio 面向 Agent Plan 个人版/企业版，当前 arkcli 未配置 agent-plan / agent-plan-team profile"
            groups["not_activated"].append(row)
        elif state is not None and state["state"] == "Unavailable":
            row["reason"] = "权益 Unavailable" + (f"（{'、'.join(state['notes'])}）" if state["notes"] else "") + f"；{cli_note}"
            groups["not_activated"].append(row)
        elif states is None:
            row["reason"] = f"权益查询失败或未登录；{cli_note}{unmarked}"
            groups["unverified"].append(row)
        elif state is not None:
            row["reason"] = f"权益状态不一致（{state['state']}）；{cli_note}"
            groups["unverified"].append(row)
        else:
            row["reason"] = f"权益列表中没有该模型；{cli_note}{unmarked}"
            groups["unverified"].append(row)
    return groups


def cell(value):
    return "—" if value in (None, "") else str(value).replace("|", "\\|")


def render(report):
    meta = report["meta"]
    lines = ["# Ark 模型清单（只读查询：官方目录 × 当前身份开通状态；未生成任何媒体）",
             f"arkcli {meta['cli_version'] or '版本未知'} · 查询时间 {meta['checked_at']} · 当前 profile：{meta['active_profile'] or '未知'}",
             "已检查 profile：" + ("、".join(f"{item['name']}（{item['type']}）" for item in meta["profiles"]) or "无")]
    if meta.get("entitlement_profile") and meta["entitlement_profile"] != meta["active_profile"]:
        lines.append(f"账号权益读取自 profile {meta['entitlement_profile']}：权益 Available 的模型 ID 在该 profile 上调用")
    lines.append(f"arkcli 查询共 {meta['steps']} 步，失败 {len(meta['failures'])} 步"
                 + (f"；权益项 {meta['entitlement_items']} 条" if meta["entitlement_items"] is not None else ""))
    for failure in meta["failures"]:
        lines.append(f"- 失败 {failure['step']}：{failure['error']}")
    picks = []
    for modality, groups in report["modalities"].items():
        lines += ["", f"## {LABELS[modality]}（{modality}）"]
        if groups["selectable"]:
            lines += ["", f"{GROUPS[0][1]}，共 {len(groups['selectable'])} 项：", ""]
            if modality == "tts":
                lines += ["| 模型 | arkcli 调用名 | 说明 |", "|---|---|---|"]
                lines += [f"| `{cell(row['model'])}` | `{cell(row['id'])}` | {cell(row.get('note'))} |" for row in groups["selectable"]]
                picks.append("--tts <模型>")
            else:
                lines += ["| 调用 ID | 类型 | 模型 | 版本 | 状态与备注 |", "|---|---|---|---|---|"]
                lines += [f"| `{cell(row['id'])}` | {KIND_NAMES.get(row['kind'], row['kind'])} | {cell(row['display_name'])} | "
                          f"{cell(row['version'])} | {cell(row.get('note'))} |" for row in groups["selectable"]]
                picks.append(f"--{modality} <调用 ID>")
        else:
            lines += ["", "可选：无。当前身份没有“Ark 官方支持、已开通且可由本 skill 调用”的模型，见下方分组与失败范围。"]
        for key, title in GROUPS[1:]:
            rows = groups[key]
            if not rows:
                continue
            lines += ["", f"{title}，共 {len(rows)} 项："]
            for row in rows:
                detail = "（" + row["version"] + "）" if row.get("version") else ""
                extra = "；".join(part for part in (row.get("reason"), "接入点 " + row["endpoints"] if row.get("endpoints") else None,
                                                   row.get("note")) if part)
                lines.append(f"- `{cell(row['model'])}`{detail} {cell(row['display_name'])}" + (f"：{cell(extra)}" if extra else ""))
    if picks:
        lines += ["", "把清单交给用户选择，选定后记录到项目（每个类别可重复，第一个值为默认值，其余为允许值）：",
                  "python scripts/ark_film_models.py select " + " ".join(picks)]
    return lines


def explicit_endpoint(cli, value, modality, report):
    """An endpoint the resource list did not show: (entry, reasons). It is resolved on the same identity and verified."""
    meta, evidence, reasons = report["meta"], report["evidence"], []
    profiles = [(item["name"], item["type"]) for item in meta["profiles"] if item["type"] == PLATFORM]
    if not profiles:
        return None, ["当前 arkcli 没有 platform profile"]
    catalog = evidence["catalog"].get(modality) or []
    states = evidence["charge"]["states"] if evidence["charge"] else None
    for name, _ in profiles:
        ep = cli.endpoint(value, name, meta["active_profile"], modality, {})
        if ep["status"] is None:
            reasons.append(f"profile {name} 无法解析")
        elif ep["status"] != "Running":
            reasons.append(f"接入点状态为 {ep['status']}")
        elif ep["generation_modality"] not in (None, modality):
            reasons.append(f"接入点属于 {ep['generation_modality']}，不是 {modality}")
        else:
            item = next((entry for entry in catalog if entry["name"] == ep["model_name"]), None)
            state = states.get(ep["model_name"]) if states else None
            if item is None or lifecycle_of(item) != "Published" or state is None or state["state"] != "Available":
                reasons.append(f"绑定的模型 {ep['model_name']} 不是官方在售且权益 Available 的模型")
            else:
                return ({"id": value, "kind": "endpoint", "model": ep["model_name"],
                         "display_name": str(item.get("display_name") or ep["model_name"]), "profile": name, "status": "Running"},
                        [])
    return None, reasons


def verify_picks(cli, report, picks):
    """{modality: selection entry} for the user's choices, plus every reason a choice was refused."""
    models, problems = {}, []
    for modality in MODALITIES:
        values = list(dict.fromkeys(picks.get(modality) or []))
        if not values:
            continue
        selectable = {entry["id"]: entry for entry in report["modalities"][modality]["selectable"]}
        choices = []
        for value in values:
            if not CALL_ID.fullmatch(value):
                problems.append(f"{LABELS[modality]}：{value!r} 不是合法的模型或接入点 ID")
                continue
            entry = selectable.get(value)
            if entry is None and modality in GENERATION and ENDPOINT_ID.fullmatch(value):
                entry, reasons = explicit_endpoint(cli, value, modality, report)
                if entry is None:
                    problems.append(f"{LABELS[modality]}：接入点 {value!r} 未能核实为可用：" + "；".join(reasons))
                    continue
            if entry is None:
                offered = "、".join(f"`{item}`" for item in selectable) or "无"
                problems.append(f"{LABELS[modality]}：{value!r} 不在可选清单中。当前可选：{offered}")
                continue
            choices.append(entry)
        if choices:
            # A choice is bound to the profile its evidence came from, so the executors run it there and nowhere else.
            details = {}
            for choice in choices:
                item = {key: choice.get(key) for key in ("model", "display_name", "kind", "profile", "status")}
                item["profile"] = item["profile"] or report["meta"]["active_profile"]  # a choice without a profile of its own runs on the active one
                details[choice["id"]] = item
            models[modality] = {"default": choices[0]["id"], "allowed": [choice["id"] for choice in choices], "choices": details,
                                "verified_at": report["meta"]["checked_at"]}
    return models, problems


def select(film, cli, project, picks):
    """Verify the user's choices against live evidence, then record them; nothing is written when any is refused.

    Only the modalities given here change; categories selected earlier keep their recorded entry.
    """
    if not any(picks.get(modality) for modality in MODALITIES):
        raise ModelsError("没有可记录的选择：至少传一个 --video、--image 或 --tts")
    try:
        previous = film.load_model_selection(project)
    except film.ModelNotSelected:
        previous = None  # replaced below like any other file; the unreadable original is kept under back/
    kept = {}
    if previous is not None and previous.get("schema") == SCHEMA and isinstance(previous.get("models"), dict):
        kept = {kind: entry for kind, entry in previous["models"].items() if isinstance(entry, dict) and entry.get("allowed")}
    report = discover(cli)
    models, problems = verify_picks(cli, report, picks)
    if problems:
        raise ModelsError("\n".join(problems) + "\n以上选择未被记录，settings/models.json 未改动。")
    meta = report["meta"]
    models = dict(kept, **models)
    backup = film.save_model_selection(project, {
        "schema": SCHEMA,
        "selected_at": meta["checked_at"],
        "cli_version": meta["cli_version"],
        "profiles": meta["profiles"],
        "evidence_failures": meta["failures"],
        "models": models,
    })
    lines = [f"已记录模型选择：{film.model_selection_path(project)}" + (f"（原文件备份到 {backup}）" if backup else "")]
    for modality in MODALITIES:
        entry = models.get(modality)
        if not entry:
            continue
        lines.append(f"- {LABELS[modality]}：默认 `{entry['default']}`；允许 " + "、".join(f"`{item}`" for item in entry["allowed"])
                     + ("" if picks.get(modality) else f"（沿用 {entry.get('verified_at') or '此前'} 的记录，本次未重新核验）"))
        for choice in (entry.get("choices") or {}).values():
            if isinstance(choice, dict) and choice.get("kind") == "plan":
                lines.append(f"  - `{choice['model']}` 来自套餐 profile {choice['profile']}；执行器自动以 `--profile {choice['profile']}` 调用（不切换默认 profile）")
    lines.append("请求 JSON 的 model 填允许的调用 ID（默认用默认值），并固定在记录的 profile 上执行；离线预览、--dry-run、预检和 --confirm 都只放行它们。"
                 "换用其他模型前重新运行 list 并 select。")
    return "\n".join(lines)


def show(film, project):
    selection = film.load_model_selection(project)
    if selection is None:
        return 1, [f"尚未选择模型（{film.model_selection_path(project)} 不存在）。先运行 list，再按用户的选择运行 select。"]
    lines = [f"模型选择：{film.model_selection_path(project)}（{selection.get('selected_at')}，arkcli {selection.get('cli_version')}）"]
    for modality in MODALITIES:
        entry = (selection.get("models") or {}).get(modality)
        if isinstance(entry, dict) and entry.get("allowed"):
            lines.append(f"- {LABELS[modality]}：默认 `{entry.get('default')}`；允许 " + "、".join(f"`{item}`" for item in entry["allowed"])
                         + (f"（{entry['verified_at']} 核验）" if entry.get("verified_at") else ""))
        else:
            lines.append(f"- {LABELS[modality]}：未选择")
    return 0, lines


def main(argv=None):
    film = load_runner()
    film.configure_streams()  # UTF-8 when captured through a pipe, so Chinese labels stay readable
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="只读查询：官方目录 × 当前身份开通状态，按视频 / 图片 / 语音分组")
    listing.add_argument("--modality", action="append", choices=MODALITIES, help="只查询这一类；可重复，默认三类全部")
    listing.add_argument("--json", action="store_true", help="输出完整 JSON 报告")
    selecting = commands.add_parser("select", help="核对用户的选择并写入 settings/models.json")
    for modality in MODALITIES:
        selecting.add_argument(f"--{modality}", action="append", metavar="ID", help=f"用户选定的{LABELS[modality]}调用 ID；可重复，第一个为默认值")
    selecting.add_argument("--project-root", type=Path)
    showing = commands.add_parser("show", help="离线打印已记录的选择")
    showing.add_argument("--project-root", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            report = discover(Cli(film), tuple(dict.fromkeys(args.modality)) if args.modality else MODALITIES)
            report.pop("evidence")
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                print("\n".join(render(report)))
            return 0 if not report["meta"]["failures"] else 2
        project = film.locate_project(args.project_root, Path.cwd(), None)
        if args.command == "select":
            print(select(film, Cli(film), project, {modality: getattr(args, modality) for modality in MODALITIES}))
            return 0
        code, lines = show(film, project)
        print("\n".join(lines))
        return code
    except (ModelsError, film.NotSubmitted, film.CliFailure, OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
