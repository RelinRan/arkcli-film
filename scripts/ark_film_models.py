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
        data = self.run(f"catalog {modality}", ["models", "search", "--modality", "audio" if modality == "tts" else modality,
                                                "--include-deprecated", "--refresh-cache", "--format", "json"])
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            if data is not None:
                self.note(f"catalog {modality}", "输出里没有 items 列表")
            return None
        return [item for item in items if isinstance(item, dict) and isinstance(item.get("name"), str)]

    def charge_items(self, profile):
        """Read a complete entitlement list on the named platform profile, never the implicit active profile."""
        step = f"charge items [{profile}]"
        states, seen, page, total = {}, 0, 1, None
        while page <= CHARGE_PAGE_LIMIT:
            params = json.dumps({"PageNumber": page, "PageSize": CHARGE_PAGE_SIZE, "Fields": ["Base", "SubServices"]})
            argv = ["api", CHARGE_ITEMS, "--params", params, "--profile", profile, "--format", "json"]
            data = self.run(step if page == 1 else f"{step} 第 {page} 页", argv)
            result = data.get("Result") if isinstance(data, dict) else None
            items = result.get("Items") if isinstance(result, dict) else None
            if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
                if data is not None:
                    self.note(step, "输出里没有有效的 Result.Items 列表")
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
            self.note(step, f"翻了 {CHARGE_PAGE_LIMIT} 页仍未读完，清单可能不完整")
            return None
        if total is not None and seen < total:
            self.note(step, f"只读到 {seen}/{total} 项权益，清单不完整")
            return None
        return {"states": states, "total": total if total is not None else seen}

    def resources(self, profile, modality):
        argv = ["resources", "list", "--profile", profile, "--modality", modality, "--format", "json"]
        step = f"resources {modality} [{profile}]"
        data = self.run(step, argv)
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list) or data.get("profile") not in (None, profile) or data.get("modality") not in (None, modality):
            if data is not None:
                self.note(step, "输出缺少 items 列表或查询范围不符")
            return None
        return [item for item in items if isinstance(item, dict)]

    def endpoint(self, endpoint_id, profile, modality, listed):
        step = f"resolve {endpoint_id} [{profile}]"
        record = {"id": endpoint_id, "profile": profile, "modality": modality, "is_default": bool(listed.get("is_default")),
                  "compatible": listed.get("invocable") is not False and not listed.get("required_overrides"), "resolved": False}
        argv = ["resources", "resolve", endpoint_id, "--profile", profile, "--format", "json"]
        self.steps += 1
        try:
            data = self.film.run_cli(self.target, argv, self.env)
        except (self.film.CliFailure, self.film.NotSubmitted) as exc:
            record["not_found"] = not listed and isinstance(exc, self.film.CliFailure) and exc.error_type == "not_found"
            if not record["not_found"]:  # absence on another profile is normal for an explicit ID lookup
                self.note(step, exc)
            return record
        if not isinstance(data, dict) or data.get("resource_id") not in (None, endpoint_id):
            if data is not None:
                self.note(step, "输出不是接入点对应的对象")
            return record
        record.update(resolved=True, status=data.get("endpoint_status"), generation_modality=data.get("generation_modality"),
                      model_id=data.get("model_id"), model_name=data.get("model_name"), model_type=data.get("endpoint_model_type"),
                      warnings=data.get("resolution_warnings"))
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


def discover(cli, modalities=MODALITIES, profile=None):
    """Gather public catalog and profile-scoped evidence; pin every account query to its named profile."""
    version = cli.version()
    profiles = cli.profiles()
    known = dict(profiles["all"]) if profiles else {}
    active = profiles["active"] if profiles else None
    if profile is not None and known.get(profile) not in (PLATFORM, *PLAN_TYPES):
        raise ModelsError(f"--profile {profile!r} 不是已知的 platform / Agent Plan profile；无法核对该身份")
    checked = {name: kind for name, kind in known.items()
               if (profile is None or name == profile) and kind in (PLATFORM, *PLAN_TYPES)}
    catalog = {modality: cli.catalog(modality) for modality in modalities}
    charges = {name: cli.charge_items(name) for name, kind in checked.items() if kind == PLATFORM}
    resources, endpoints, skipped = {}, {}, 0
    for name, kind in checked.items():
        for modality in GENERATION:
            if modality not in modalities:
                continue
            listed = resources[name, modality] = cli.resources(name, modality)
            if kind != PLATFORM or not listed:
                continue
            for item in listed:
                endpoint_id = item.get("id")
                if item.get("resource_kind") != "endpoint" or not isinstance(endpoint_id, str) or not ENDPOINT_ID.fullmatch(endpoint_id):
                    continue
                if (name, modality, endpoint_id) in endpoints:
                    continue
                if len(endpoints) < ENDPOINT_LIMIT:
                    endpoints[name, modality, endpoint_id] = cli.endpoint(endpoint_id, name, modality, item)
                else:
                    skipped += 1
    if skipped:
        cli.note("resolve", f"接入点超过 {ENDPOINT_LIMIT} 个，其余 {skipped} 个未解析")
    results = {}
    for modality in modalities:
        if modality in GENERATION:
            results[modality] = classify_generation(modality, catalog[modality], charges, resources, checked, endpoints.values(), active)
        else:
            results[modality] = classify_tts(cli, catalog[modality], charges, checked)
    counts = {name: charge["total"] if charge is not None else None for name, charge in charges.items()}
    sole = next(iter(counts)) if len(counts) == 1 else None  # keep the existing single-profile report fields
    return {
        "meta": {"cli_version": version, "checked_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z"),
                 "active_profile": active, "profiles": [{"name": name, "type": kind} for name, kind in known.items()],
                 "plan_profiles": [name for name, kind in checked.items() if kind in PLAN_TYPES], "steps": cli.steps,
                 "failures": list(cli.failures), "entitlement_items": counts.get(sole), "entitlement_by_profile": counts,
                 "entitlement_profile": sole if counts.get(sole) is not None else None},
        "modalities": results,
        # Retain the provenance for the explicit endpoint path; do not expose raw evidence in list --json.
        "evidence": {"charges": charges, "catalog": catalog, "resources": resources, "endpoints": endpoints},
    }


def catalog_row(item):
    return {"model": item["name"], "id": versioned_id(item), "version": item.get("primary_version") or "",
            "display_name": str(item.get("display_name") or item["name"])}


def has_output(item, modality):
    outputs = item.get("output_modalities")
    return isinstance(outputs, list) and modality in outputs


def entitlement_state(charge, name):
    return charge["states"].get(name) if charge is not None else None


def entitlement_reason(charge, state):
    if charge is None:
        return "权益查询失败或未登录"
    if state is None:
        return "权益列表中没有该模型"
    if state["state"] == "Unavailable":
        return "权益 Unavailable" + (f"（{'、'.join(state['notes'])}）" if state["notes"] else "")
    return f"权益状态不一致（{state['state']}）"


def endpoint_choice(ep, items, charge):
    """Verify listed and explicit endpoints against the same version, modality and profile requirements."""
    if not ep["resolved"]:
        return None, "接入点未能解析（状态未知），未纳入可选"
    if not ep["compatible"]:
        return None, "该 profile 的资源清单标记接入点不可调用或需要覆盖配置"
    if ep.get("status") != "Running":
        return None, f"接入点状态为 {ep.get('status') or '未知'}"
    modality = ep["modality"]
    if ep.get("generation_modality") != modality:
        return None, f"接入点输出模态为 {ep.get('generation_modality') or '未知'}，不能核实为 {modality}"
    if ep.get("model_type") not in (None, "FoundationModel") or ep.get("warnings"):
        return None, "接入点未明确绑定到目录中的基础模型"
    item = next((item for item in items if item.get("primary_version") and ep.get("model_id") == versioned_id(item)
                 and ep.get("model_name") in (None, item["name"]) and has_output(item, modality)), None)
    if item is None or lifecycle_of(item) != "Published":
        return None, f"绑定的模型版本 {ep.get('model_id') or '未知'} 未核实为该模态的官方在售版本"
    state = entitlement_state(charge, item["name"])
    if state is None or state["state"] != "Available":
        return None, "该 profile 的模型权益未核实为 Available：" + entitlement_reason(charge, state)
    return dict(catalog_row(item), id=ep["id"], kind="endpoint", profile=ep["profile"], status="Running",
                resolved_model_id=ep["model_id"], note="接入点 Running" + ("（profile 默认）" if ep["is_default"] else "")), None


def classify_generation(modality, items, charges, resources, checked, endpoints, active):
    groups = new_groups()
    if items is None:
        return groups
    items = [item for item in items if has_output(item, modality)]
    endpoints = [ep for ep in endpoints if ep["modality"] == modality]
    reported = set()
    for item in items:
        row = catalog_row(item)
        status = lifecycle_of(item)
        if status != "Published":
            if status in ("Retiring", "Shutdown"):
                groups["retiring" if status == "Retiring" else "shutdown"].append(row)
            else:
                groups["unverified"].append(dict(row, reason="目录未标注生命周期状态"))
            continue
        matched_plan = False
        for profile, kind in checked.items():
            if kind not in PLAN_TYPES:
                continue
            listed = resources[profile, modality]
            if listed is None:
                groups["unverified"].append(dict(row, profile=profile, reason="套餐 profile 的资源查询失败"))
                matched_plan = True
                continue
            plan_ids = dict.fromkeys(resource["id"] for resource in listed
                                     if resource.get("resource_kind") == "model" and resource.get("invocable") is True
                                     and not resource.get("required_overrides") and isinstance(resource.get("id"), str)
                                     and CALL_ID.fullmatch(resource["id"]) and same_model(resource["id"], item))
            for resource_id in plan_ids:
                exact = resource_id == row["id"] and bool(row["version"])
                choice = dict(row, id=resource_id, kind="plan", profile=profile, version=row["version"] if exact else "",
                              note=f"套餐 profile {profile}（{kind}）列为可调用" + ("；别名未核实底层版本" if not exact else ""))
                if exact:
                    choice["resolved_model_id"] = resource_id
                groups["selectable"].append(choice)
                matched_plan = True
        for profile, charge in charges.items():
            state = entitlement_state(charge, row["model"])
            if state is None or state["state"] != "Available":
                group = "not_activated" if state is not None and state["state"] == "Unavailable" else "unverified"
                groups[group].append(dict(row, profile=profile, reason=entitlement_reason(charge, state)))
                continue
            stopped = [ep for ep in endpoints if ep["profile"] == profile and ep.get("status") == "Stopped"
                       and ep.get("model_id") == row["id"] and ep.get("generation_modality") == modality]
            reported.update((ep["profile"], ep["id"]) for ep in stopped)
            choice = dict(row, kind="model", profile=profile, status="Available",
                          note="权益 Available" + (f"（在 profile {profile} 上核对）" if profile != active else "")
                          + ("；接入点 " + endpoint_notes(stopped) if stopped else ""))
            if row["version"]:
                choice["resolved_model_id"] = row["id"]
            groups["selectable"].append(choice)
            for ep in endpoints:
                if ep["profile"] == profile and ep.get("model_id") == row["id"] and (profile, ep["id"]) not in reported:
                    entry, _ = endpoint_choice(ep, (item,), charge)
                    if entry:
                        groups["selectable"].append(entry)
                        reported.add((profile, ep["id"]))
        if not charges and not matched_plan:
            groups["unverified"].append(dict(row, reason="没有可核对权益的 platform profile，套餐资源未列出该模型"
                                             if checked else "权益查询失败或未登录"))
    for ep in endpoints:
        if (ep["profile"], ep["id"]) in reported:
            continue
        _, reason = endpoint_choice(ep, items, charges.get(ep["profile"]))
        model = ep.get("model_name") or ep.get("model_id") or ep["id"]
        groups["unverified"].append({"model": model, "id": ep["id"], "display_name": model, "profile": ep["profile"], "reason": reason})
    return groups


def classify_tts(cli, items, charges, checked):
    groups = new_groups()
    if items is None:
        return groups
    plans = [name for name, kind in checked.items() if kind in PLAN_TYPES]
    for item in items:
        name = item["name"]
        if not name.startswith(TTS_FAMILIES) or "text" not in (item.get("input_modalities") or []) or not has_output(item, "audio"):
            continue
        row = catalog_row(item)
        status = lifecycle_of(item)
        if status in ("Retiring", "Shutdown"):
            groups["retiring" if status == "Retiring" else "shutdown"].append(row)
            continue
        probe = cli.tts_probe(name)
        if probe["id"]:
            row["preview_call_id"] = probe["id"]
        cli_note = f"本机预览接受 `{probe['id']}`" if probe["id"] else f"本机预览未确认可调用名（{probe['reason']}）"
        if probe["id"] and not plans:
            group = "not_activated" if checked else "unverified"
            groups[group].append(dict(row, reason="没有可核对的 agent-plan / agent-plan-team profile；" + cli_note))
        for profile in plans:
            # Plan status can show a subscription/seat, but the documented read-only commands do not
            # establish access to the TTS resource on this profile. Do not use platform charges as a proxy.
            groups["unverified"].append(dict(row, profile=profile, reason="套餐语音权益未核实；" + cli_note))
        for profile, charge in charges.items():
            state = entitlement_state(charge, name)
            if state is not None and state["state"] == "Available":
                groups["manual"].append(dict(row, profile=profile, note="平台权益 Available；+gen audio 不支持 platform；" + cli_note))
            elif not probe["id"] or state is not None:
                group = "not_activated" if state is not None and state["state"] == "Unavailable" else "unverified"
                groups[group].append(dict(row, profile=profile, reason=entitlement_reason(charge, state) + "；" + cli_note))
        if not plans and not charges and not probe["id"]:
            groups["unverified"].append(dict(row, reason="权益查询失败或未登录；" + cli_note))
    return groups


def cell(value):
    return "—" if value in (None, "") else str(value).replace("|", "\\|")


def render(report):
    meta = report["meta"]
    lines = ["# Ark 模型清单（只读查询：官方目录 × 当前身份开通状态；未生成任何媒体）",
             f"arkcli {meta['cli_version'] or '版本未知'} · 查询时间 {meta['checked_at']} · 当前 profile：{meta['active_profile'] or '未知'}",
             "已检查 profile：" + ("、".join(f"{item['name']}（{item['type']}）" for item in meta["profiles"]) or "无")]
    counts = meta["entitlement_by_profile"]
    if counts:
        lines.append("平台账号权益（逐 profile 核对，仅在该 profile 生效）：" + "、".join(
            f"{name}（{f'{count} 条' if count is not None else '未核实'}）" for name, count in counts.items()))
    lines.append(f"arkcli 查询共 {meta['steps']} 步，失败 {len(meta['failures'])} 步")
    for failure in meta["failures"]:
        lines.append(f"- 失败 {failure['step']}：{failure['error']}")
    picks = []
    for modality, groups in report["modalities"].items():
        lines += ["", f"## {LABELS[modality]}（{modality}）"]
        if groups["selectable"]:
            lines += ["", f"{GROUPS[0][1]}，共 {len(groups['selectable'])} 项：", ""]
            lines += ["| 调用 ID | Profile | 类型 | 模型 | 版本 | 状态与备注 |", "|---|---|---|---|---|---|"]
            lines += [f"| `{cell(row['id'])}` | `{cell(row['profile'])}` | {KIND_NAMES.get(row['kind'], row['kind'])} | "
                      f"{cell(row['display_name'])} | {cell(row['version'])} | {cell(row.get('note'))} |" for row in groups["selectable"]]
            picks.append(f"--{modality} <调用 ID>")
        else:
            lines += ["", "可选：无。本次未核实到符合可选条件的模型，见下方分组与失败范围。"]
        for key, title in GROUPS[1:]:
            rows = groups[key]
            if not rows:
                continue
            lines += ["", f"{title}，共 {len(rows)} 项："]
            for row in rows:
                detail = "（" + row["version"] + "）" if row.get("version") else ""
                extra = "；".join(part for part in (row.get("reason"), "接入点 " + row["endpoints"] if row.get("endpoints") else None,
                                                   row.get("note")) if part)
                scope = f" [profile `{cell(row['profile'])}`]" if row.get("profile") else ""
                identity = row["id"] if ENDPOINT_ID.fullmatch(row["id"]) else row["model"]
                lines.append(f"- `{cell(identity)}`{detail} {cell(row['display_name'])}{scope}" + (f"：{cell(extra)}" if extra else ""))
    if picks:
        lines += ["", "把清单交给用户选择，选定后记录到项目（每个类别可重复，第一个值为默认值，其余为允许值）：",
                  "python scripts/ark_film_models.py select " + " ".join(picks),
                  "若同一调用 ID 涉及多个 profile，必须由用户指明并加 --profile <名称>。"]
    return lines


def profile_conflict(profiles):
    return "调用 ID 涉及多个或未能排除的 profile（" + "、".join(profiles) + "）；请用 --profile <名称> 明确选择"


def explicit_endpoint(cli, value, modality, report):
    """Verify an exact endpoint ID, including profiles where the resource list may have omitted it."""
    evidence = report["evidence"]
    if not evidence["charges"]:
        return None, ["没有可核对的 platform profile"]
    catalog = evidence["catalog"].get(modality) or []
    reasons, possible, choices = [], [], []
    for profile, charge in evidence["charges"].items():
        ep = evidence["endpoints"].get((profile, modality, value))
        if ep is None:
            listed = next((item for item in evidence["resources"].get((profile, modality)) or ()
                           if item.get("id") == value and item.get("resource_kind") == "endpoint"), {})
            ep = cli.endpoint(value, profile, modality, listed)
        if ep["resolved"] or not ep.get("not_found"):
            possible.append(profile)
        entry, reason = endpoint_choice(ep, catalog, charge)
        if entry:
            choices.append(entry)
        else:
            reasons.append(f"profile {profile}：{reason}")
    if choices and len(possible) > 1:
        return None, [profile_conflict(possible)]
    return (choices[0], []) if choices else (None, reasons)


def possible_model_profiles(value, modality, candidates, evidence):
    """A known call ID must not implicitly fall through to another account when evidence is missing or negative."""
    names = dict.fromkeys(candidates)
    if any(has_output(item, modality) and versioned_id(item) == value for item in evidence["catalog"].get(modality) or ()):
        names.update(dict.fromkeys(evidence["charges"]))  # every platform profile has the same public naming scheme
    for (profile, kind), resources in evidence["resources"].items():
        if kind != modality or profile in evidence["charges"]:
            continue
        if resources is None or any(item.get("id") == value for item in resources):
            names[profile] = None
    return names


def verify_picks(cli, report, picks, previous=None, profile=None):
    """{modality: selection entry} for the user's choices, plus every reason a choice was refused."""
    models, problems = {}, []
    for modality in MODALITIES:
        values = list(dict.fromkeys(picks.get(modality) or []))
        if not values:
            continue
        selectable = {}
        for entry in report["modalities"][modality]["selectable"]:
            selectable.setdefault(entry["id"], {})[entry["profile"]] = entry
        old_choices = (previous or {}).get(modality, {}).get("choices")
        choices = []
        for value in values:
            target = f"{LABELS[modality]}：{value!r}"
            if not CALL_ID.fullmatch(value):
                problems.append(target + " 不是合法的模型或接入点 ID")
                continue
            if modality in GENERATION and ENDPOINT_ID.fullmatch(value):
                entry, reasons = explicit_endpoint(cli, value, modality, report)
                if entry is None:
                    problems.append(target + " 接入点未能核实为可用：" + "；".join(reasons))
                    continue
            else:
                candidates = selectable.get(value, {})
                if not candidates:
                    offered = "、".join(f"`{item}`" for item in selectable) or "无"
                    detail = next((row.get("reason") for row in report["modalities"][modality]["unverified"]
                                   if value in (row["id"], row.get("preview_call_id"))), None)
                    problems.append(target + f" 不在可选清单中。当前可选：{offered}" + (f"；{detail}" if detail else ""))
                    continue
                possible = possible_model_profiles(value, modality, candidates, report["evidence"])
                if len(possible) > 1:
                    problems.append(target + "：" + profile_conflict(possible))
                    continue
                entry = next(iter(candidates.values()))
            old = old_choices.get(value) if isinstance(old_choices, dict) else None
            old_profile = old.get("profile") if isinstance(old, dict) else None
            if profile is None and old_profile and old_profile != entry["profile"]:
                problems.append(target + f" 原先绑定在 profile {old_profile}，现在可选于 {entry['profile']}；请用 --profile <名称> 明确选择")
                continue
            choices.append(entry)
        if choices:
            details = {choice["id"]: {key: choice.get(key) for key in ("model", "display_name", "kind", "profile", "status")}
                       for choice in choices}
            for choice in choices:
                if "resolved_model_id" in choice:
                    details[choice["id"]]["resolved_model_id"] = choice["resolved_model_id"]
            models[modality] = {"default": choices[0]["id"], "allowed": [choice["id"] for choice in choices], "choices": details,
                                "verified_at": report["meta"]["checked_at"]}
    return models, problems


def select(film, cli, project, picks, profile=None):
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
    report = discover(cli, profile=profile)
    models, problems = verify_picks(cli, report, picks, previous=kept, profile=profile)
    if problems:
        raise ModelsError("\n".join(problems) + "\n以上选择未被记录，settings/models.json 未改动。")
    meta = report["meta"]
    models = dict(kept, **models)
    backup = film.save_model_selection(project, {
        "schema": SCHEMA,
        "selected_at": meta["checked_at"],
        "cli_version": meta["cli_version"],
        "profiles": meta["profiles"],
        "evidence_failures": list(cli.failures),
        "models": models,
    })
    lines = [f"已记录模型选择：{film.model_selection_path(project)}" + (f"（原文件备份到 {backup}）" if backup else "")]
    for modality in MODALITIES:
        entry = models.get(modality)
        if not entry:
            continue
        lines.append(f"- {LABELS[modality]}：默认 `{entry['default']}`；允许 " + "、".join(f"`{item}`" for item in entry["allowed"])
                     + ("" if picks.get(modality) else f"（沿用 {entry.get('verified_at') or '此前'} 的记录，本次未重新核验）"))
        for call_id, choice in (entry.get("choices") or {}).items():
            if isinstance(choice, dict) and choice.get("profile"):
                binding = f"；底层模型 `{choice['resolved_model_id']}`" if choice.get("resolved_model_id") else ""
                lines.append(f"  - `{call_id}`：执行器自动以 `--profile {choice['profile']}` 调用（不切换默认 profile）{binding}")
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
    selecting.add_argument("--profile", metavar="NAME", help="仅在指定 profile 下核对本次选择；同一 ID 涉及多个 profile 时必填")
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
            print(select(film, Cli(film), project, {modality: getattr(args, modality) for modality in MODALITIES}, args.profile))
            return 0
        code, lines = show(film, project)
        print("\n".join(lines))
        return code
    except (ModelsError, film.NotSubmitted, film.CliFailure, OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
