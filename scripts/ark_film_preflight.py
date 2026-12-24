#!/usr/bin/env python3
"""Read-only project/shot checks. Never calls Ark, uploads files or writes records."""
import argparse
import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ID = r"[A-Za-z][A-Za-z0-9_]*(?:-[A-Za-z0-9_]+)*"
ASSET_HEADING = re.compile(rf"^#{{1,6}}\s+({ID})(?=\s|$)", re.M)
SOURCE = re.compile(r"`([^`\n]+\.md)`\s*/\s*\[([^\]\n]+)\]")
PLACEHOLDER = re.compile(r"\[(?:当期|与上方|完整|待填|待回填)|<当期|<官方|\（待填|\(待填")
FENCE_START = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
LEDGER_HEADING = re.compile(r"^#{1,6}[ \t]+(?:Ark[ \t]+)?(?:生成记录|Generation Records)[ \t]*\r?$", re.M | re.I)  # current name first, the legacy one is still read
PROMPT_HEADINGS = ("视频提示词", "对应的全部提示词内容")  # current name first; the legacy one is still read
MEDIA_WORDS = {"image_url": "图片", "video_url": "视频", "audio_url": "音频"}
MEDIA_ROLES = ("first_frame", "last_frame", "reference_image", "reference_video", "reference_audio")
NOT_APPLICABLE = {"不适用", "无"}
KEYFRAME_SUFFIXES = ("-F", "-M", "-L")  # start, middle and end keyframes of one shot
REFERENCE_CATEGORIES = ("characters", "scenes", "weapons", "props", "animals")  # Seedream asset image dirs under reference/
SHOT_DURATION = re.compile(r"^-[ \t]*时长[：:][ \t]*([^\n]+)", re.M)
PROMPT_INTERVAL = re.compile(r"^[ \t]*(\d+)(?:\s*[sS秒])?[ \t]*[-–—~～至][ \t]*(\d+)\s*[sS秒][ \t]*[：:]", re.M)
# Exact model rules only. Durations and task-type contracts (edit/extend/first-last-frame)
# follow references/official/seedance-2-5-and-2-6.md (retrieved 2026-12-24): 2.5 and 2.6
# durations are 4-30 whole seconds, edit requires duration -1, and edit/extend require ratio adaptive.
SEEDANCE_25 = {"doubao-seedance-2-5-260628", "doubao-seedance-2-5-flash-261115"}
SEEDANCE_26 = {"doubao-seedance-2-6-261215", "doubao-seedance-2-6-flash-261215"}
SEEDANCE_20 = {"doubao-seedance-2-0-260128", "doubao-seedance-2-0-fast-260128", "doubao-seedance-2-0-mini-260615"}
VIDEO_DURATION_LIMITS = {**dict.fromkeys(SEEDANCE_25 | SEEDANCE_26, (4, 30)), **dict.fromkeys(SEEDANCE_20, (4, 15))}
UNVERSIONED_SEEDANCE = re.compile(r"doubao-seedance-\d+[.-]\d+(?:-[A-Za-z]+)*", re.I)
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,120}")
SHA256 = r"[0-9a-fA-F]{64}"
TONE_HASH_LABEL = re.compile(r"(?<![\w-])sha256=")
TONE_HASH = re.compile(rf"({SHA256})(?![\w-])")


def load_sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    # Loading project helpers must not create __pycache__ in a read-only check.
    exec(compile(spec.loader.get_source(name), str(HERE / (name + ".py")), "exec"), module.__dict__)
    return module


def read_markdown(path):
    text = Path(path).read_text(encoding="utf-8")
    if text.startswith("\ufeff") or "\ufffd" in text or "\x00" in text:
        raise ValueError("Markdown must be UTF-8 without BOM, NUL or replacement characters")
    return text


def prose(text):
    # Historical requests/responses and fenced examples are not current review decisions.
    lines, fence = [], None
    for line in text.splitlines():
        marker = FENCE_START.fullmatch(line)
        if fence is not None:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif LEDGER_HEADING.fullmatch(line):
            break
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def section(text, title):
    match = re.search(r"^##\s+" + re.escape(title) + r"[^\n]*\n(.*?)(?=^##\s|\Z)", prose(text), re.M | re.S)
    return match[1] if match else ""


def review_section(text, title):
    # Only an exact level-2 heading owns the assertion; reject duplicate review sections.
    current = prose(text)
    starts = list(re.finditer(rf"^##[ \t]+{re.escape(title)}[ \t]*$", current, re.M))
    if len(starts) != 1:
        return ""
    body = current[starts[0].end():]
    return re.split(r"^#{1,2}[ \t]+", body, maxsplit=1, flags=re.M)[0]


def fields(text, label):
    return [item.strip() for item in re.findall(rf"^-[ \t]*{re.escape(label)}[：:][ \t]*([^\n]*)$", text, re.M)]


def official_duration_doc(source):
    if re.search(r"[\s\\]", source):
        return False
    try:
        url = urlsplit(source)
        if url.scheme != "https" or url.port not in (None, 443) or url.username is not None or url.password is not None:
            return False
    except ValueError:
        return False
    if url.hostname == "ark.volcengine.com":
        return bool(re.fullmatch(r"/(?:region:[\w-]+/)?docs/[^/]+/?", url.path))
    if url.hostname == "docs.volcengine.com":
        return bool(re.fullmatch(r"/docs/(?:ark|82379)/[^/]+/?", url.path))
    return False


def exact_model_id(value):
    return (isinstance(value, str) and MODEL_ID.fullmatch(value) and not value.lower().startswith("ep-")
            and not UNVERSIONED_SEEDANCE.fullmatch(value))


def cells(line):
    return [part.strip().strip("`") for part in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def table(text):
    # Data rows of a Markdown table; the header row and alignment rows are dropped.
    rows = [cells(line) for line in text.splitlines() if line.startswith("|")]
    return [row for row in rows if not all(re.fullmatch(r":?-+:?", cell or " ") for cell in row)][1:]


def binding_rows(text, title):
    # (data rows, declared_empty): rows saying 不适用/无 are dropped; declared_empty means the table
    # exists and claims that there is nothing to bind.
    rows = table(section(text, title))
    return ([row for row in rows if row[0] not in NOT_APPLICABLE],
            bool(rows) and all(row[0] in NOT_APPLICABLE for row in rows))


def local_path(value, root):
    value = value.strip().strip("`")
    return (root / value.lstrip("@")).resolve()


def own_keyframe(shot, value):
    """True for a shot's own keyframe under reference/frames/: <shot>-F, <shot>-M or <shot>-L."""
    return (value.parent.name == "frames" and value.stem.startswith(shot.stem)
            and value.stem[len(shot.stem):] in KEYFRAME_SUFFIXES)


class Checker:
    def __init__(self, root, film=None, assets_dir=None, tones_md=None):
        self.root = Path(root).resolve()
        self.film = film or load_sibling("ark_film_generate")
        self.assets_dir = local_path(str(assets_dir or "assets"), self.root)
        self.tones_md = local_path(str(tones_md or "tones/tones.md"), self.root)
        self.issues = []
        self.assets = {}
        self.asset_files = {}
        self.tones = None
        self.checked_tones = set()
        self.checked_reference_images = set()

    def add(self, code, path, message, level="error"):
        try:
            path = str(Path(path).resolve().relative_to(self.root)).replace("\\", "/")
        except ValueError:
            path = str(path)
        self.issues.append(dict(level=level, code=code, file=path, message=message))

    def read(self, path):
        try:
            return read_markdown(path)
        except (OSError, ValueError) as exc:
            self.add("markdown", path, str(exc))
            return None

    def index_assets(self):
        paths = sorted(self.assets_dir.rglob("*.md")) if self.assets_dir.is_dir() else []
        if not paths:
            self.add("assets_missing", self.assets_dir, "No asset Markdown found")
        for path in paths:
            text = self.read(path)
            if text is None:
                continue
            ids = set()
            for match in ASSET_HEADING.finditer(prose(text)):
                key = match[1]
                if not any(char.isdigit() for char in key):
                    continue
                if key in self.assets:
                    self.add("asset_duplicate", path, f"Duplicate asset ID {key} (also in {self.assets[key]})")
                else:
                    self.assets[key] = path.resolve()
                ids.add(key)
            self.asset_files[path.resolve()] = ids

    def reference_image_paths(self):
        # Every Seedream reference image with a same-named Markdown sidecar, whether or not any shot references it.
        for category in REFERENCE_CATEGORIES:
            directory = self.root / "reference" / category
            if not directory.is_dir():
                continue
            for value in sorted(directory.iterdir()):
                if value.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                    continue
                if not value.with_suffix(".md").is_file():
                    continue
                yield value.resolve()

    def check_reference_images(self):
        # Project-wide scan so a reference image whose reviewed fingerprint went stale is still caught
        # even when no shot currently references it.
        for value in self.reference_image_paths():
            self.check_reference(value, value)

    def check_sources(self, path, text):
        sources = list(SOURCE.finditer(prose(text)))
        if not sources:
            self.add("asset_sources", path, "Missing explicit asset source, e.g. `assets/character.md` / [C01]")
        for match in sources:
            source, key = local_path(match[1], self.root), match[2].strip()
            if key not in self.asset_files.get(source, set()):
                self.add("asset_source", path, f"Asset {key} not found in {match[1]}")
        for line in prose(text).splitlines():
            if re.match(r"^-\s*资产[：:]", line):
                for key in re.findall(r"\[([A-Za-z][A-Za-z0-9_-]*)(?=\s|\])", line):
                    if key not in self.assets:
                        self.add("asset_unknown", path, f"Unknown asset ID {key}")

    def check_screenplay(self, path, text):
        match = re.search(r"^-\s*剧本[：:]\s*`([^`]+)`\s*/\s*([^\s]+)", prose(text), re.M)
        if not match:
            self.add("screenplay_source", path, "Missing screenplay path and scene ID")
            return
        screenplay = local_path(match[1], self.root)
        script = self.read(screenplay)
        if script is not None and not re.search(r"^#{1,6}\s+" + re.escape(match[2]) + r"(?=\s|$)", script, re.M):
            self.add("screenplay_scene", path, f"Scene {match[2]} not found in {match[1]}")

    def check_gate(self, path, text):
        gate = section(text, "汇合门")
        if not gate:
            self.add("gate_missing", path, "Missing convergence checklist (汇合门)")
            return
        seen = set()
        for line in gate.splitlines():
            if not line.startswith("|"):
                continue
            parts = cells(line)
            if len(parts) < 2:
                continue
            label, value = parts[:2]
            # Live authorization and CLI preview are checked separately, not inferred from prose.
            category = next((key for key, pattern in (
                ("image", r"参考图"), ("voice", r"样音|音色|音频参考"),
                ("prompt", r"提示词|请求 JSON"), ("relay_out", r"^出接[：:]"), ("relay", r"接力帧|接力|^入接[：:]")
            ) if re.search(pattern, label)), None)
            if category:
                seen.add(category)
                allowed = {"通过"} if category == "prompt" else {"通过", "不适用"}
                if value not in allowed:
                    self.add("gate_pending", path, f"{label} = {value}")
        for category in sorted({"image", "voice", "prompt", "relay"} - seen):
            self.add("gate_missing", path, f"Missing {category} review row")

    def load_tones(self):
        if self.tones is not None:
            return
        self.tones = {}
        text = self.read(self.tones_md)
        if text is None:
            return
        found = False
        for line in prose(text).splitlines():
            if not line.startswith("|"):
                if found:
                    break
                continue
            row = cells(line)
            if row[:2] == ["character", "speaker_id"]:
                found = True
                continue
            if not found or all(re.fullmatch(r":?-+:?", item or " ") for item in row):
                continue
            if len(row) != 5:
                self.add("tone_row", self.tones_md, "Expected five tone ledger columns")
                continue
            key = local_path(row[3], self.root)
            if key in self.tones:
                self.add("tone_duplicate", self.tones_md, f"Multiple rows bind {row[3]}")
            self.tones.setdefault(key, []).append(row)
        if not found:
            self.add("tone_header", self.tones_md, "Missing character/speaker_id table header")

    def check_fingerprint(self, path, value, recorded, code):
        if len(recorded) != 1 or not re.fullmatch(SHA256, recorded[0]):
            self.add(code, path, f"{value.name} needs exactly one complete SHA-256 from actual review")
        elif self.film.file_sha256(value).lower() != recorded[0].lower():
            self.add(code, path, f"{value.name} changed since review. Review the current file before updating its SHA-256")

    def generation_maps(self, path, text, kind):
        # Canonical generation identity maps (file -> saved SHA-256), most recent first.
        # Do not enter MarkdownLedger's context: it takes a write lock and migrates old records.
        ledger = self.film.MarkdownLedger(path)
        ledger.text = text
        try:
            ledger._parse()
        except RuntimeError as exc:
            self.add("media_generation_record", path, str(exc))
            return None
        maps = []
        for row in sorted(ledger.entries.values(), key=lambda row: row["start"], reverse=True):
            entry = row["entry"]
            if (entry.get("kind") != kind or entry.get("status") not in ("completed", "partial")
                    or entry.get("recovery_dir")):
                continue
            fingerprints = entry.get("saved_file_sha256")
            if fingerprints is None:
                continue  # Older or manually adopted outputs rely on actual review and the current byte hash.
            if not isinstance(fingerprints, dict):
                self.add("media_generation_record", path, "Invalid file identity map in a successful generation")
                return None
            maps.append({Path(name): fingerprints.get(name) for name in entry.get("saved_files", [])})
        return maps

    def check_generated_file(self, path, value, recorded, maps):
        # Block only when the reviewed file matches an earlier generation while a later one delivered a
        # different file (the review still points at the old output). A file replaced by hand - one whose
        # bytes match no generation record - may simply be re-reviewed, so it is not flagged here.
        if not maps or len(recorded) != 1 or not re.fullmatch(SHA256, recorded[0]):
            return
        reviewed = recorded[0].lower()
        latest = maps[0].get(value)
        if isinstance(latest, str) and re.fullmatch(SHA256, latest) and latest.lower() == reviewed:
            return  # matches the latest canonical generation
        for older in maps[1:]:
            previous = older.get(value)
            if isinstance(previous, str) and re.fullmatch(SHA256, previous) and previous.lower() == reviewed:
                self.add("media_generation_revision", path,
                         f"{value.name} matches an earlier generation, not the latest canonical output; "
                         f"review the latest output or regenerate")
                return

    def check_tone(self, path, value, prompt):
        self.load_tones()
        rows = self.tones.get(value.resolve(), [])
        if len(rows) != 1:
            self.add("tone_binding", path, f"Reference audio needs exactly one ledger binding for {value.name}")
            return
        character, _, spec, _, note = rows[0]
        if "已确认" not in note or re.search(r"待试听|待确认|未确认|未通过|已撤销", note):
            self.add("tone_unconfirmed", path, f"Sample for {character} has not been confirmed")
        if not spec or "待填" in spec or character not in prompt or spec not in prompt:
            self.add("tone_prompt", path, f"Prompt must include {character} and their exact voice_spec")
        if value.resolve() not in self.checked_tones:
            self.checked_tones.add(value.resolve())
            recorded = [match[1] if match else "" for label in TONE_HASH_LABEL.finditer(note)
                        for match in [TONE_HASH.match(note, label.end())]]
            self.check_fingerprint(path, value, recorded, "tone_fingerprint")
            if value.suffix.lower() == ".mp3":
                voice = load_sibling("ark_film_voice")
                if voice.mp3_duration_seconds(value) is None:
                    self.add("tone_mp3", path, f"Cannot parse MP3 {value.name}")
            else:
                self.add("tone_format_review", path, "Non-MP3 audio requires manual format/duration review", "warning")

    def check_reference(self, path, value, keyframe=False):
        # Sidecar status is a human review assertion, not a computer-vision assessment.
        if not keyframe:
            resolved = value.resolve()
            if resolved in self.checked_reference_images:
                return  # already checked in the project-wide scan; do not duplicate issues
            self.checked_reference_images.add(resolved)
        sidecar = value.with_suffix(".md")
        text = self.read(sidecar)
        if text is None:
            return
        review = review_section(text, "验收")
        if fields(review, "状态") != ["已验收"]:
            self.add("image_unreviewed", path, f"Missing unambiguous 已验收 status in {sidecar.name}")
        recorded = fields(review, "文件指纹")
        self.check_fingerprint(path, value, recorded, "image_fingerprint")
        self.check_generated_file(path, value, recorded, self.generation_maps(sidecar, text, "image"))
        self.check_sources(sidecar, text)
        if keyframe:
            return  # a keyframe belongs to its shot; no asset ID is inferred from its file name
        matching = [key for key in self.assets if value.stem == key or value.stem.startswith(key + "-")]
        if matching:
            key = max(matching, key=len)
            declared = {match[2].strip() for match in SOURCE.finditer(prose(text))}
            if key not in declared:
                self.add("image_asset_mismatch", path, f"Image {value.name} does not declare its asset {key}")
        else:
            self.add("image_asset_review", path, f"Cannot infer an asset ID from {value.name}. Verify its source manually", "warning")

    def check_relay(self, path, value):
        # Only a previous shot's tail is a relay input. The shot's own keyframes never reach this check.
        if value.suffix.lower() != ".png" or not value.stem.endswith("-L"):
            self.add("relay_name", path, "A relay frame is the previous shot's tail <previous-shot>-L.png (a real PNG); "
                                         "a shot's own keyframes under reference/frames/ are <shot>-F, <shot>-M and <shot>-L")
            return
        previous = value.stem[:-2]
        candidates = list(path.parent.rglob(previous + ".md"))
        if len(candidates) != 1:
            self.add("relay_source", path, f"Cannot identify previous shot {previous}")
            return
        prior = self.read(candidates[0])
        review = review_section(prior, "媒体验收") if prior is not None else ""
        current = self.generation_maps(candidates[0], prior, "video") if prior is not None else None
        if prior is not None:
            if fields(review, "状态") != ["已验收"]:
                self.add("relay_unreviewed", path, f"Previous shot {previous} lacks unambiguous 已验收 media status")
            recorded = fields(review, "尾帧指纹")
            self.check_fingerprint(path, value, recorded, "relay_frame_fingerprint")
            self.check_generated_file(path, value, recorded, current)
        videos = [self.root / "video" / (previous + suffix) for suffix in (".mp4", ".mov")]
        videos = [video.resolve() for video in videos if video.is_file()]
        if len(videos) != 1 or not videos[0].is_relative_to(self.root) or not videos[0].stat().st_size:
            self.add("relay_video", path, f"Need one nonempty previous video {previous} (.mp4 or .mov) under project video/")
        elif prior is not None:
            recorded = fields(review, "文件指纹")
            self.check_fingerprint(path, videos[0], recorded, "relay_video_fingerprint")
            self.check_generated_file(path, videos[0], recorded, current)

    def check_output_relay(self, path, text, body):
        labels = fields(prose(text), "输出接力")
        if not labels:
            return  # Old shots may not declare an outgoing relay.
        label = labels[0].strip() if len(labels) == 1 else ""
        if label == "不适用":
            if "return_last_frame" in body and body["return_last_frame"] is not False:
                self.add("output_relay", path, "输出接力：不适用 requires return_last_frame to be false or omitted")
        else:
            target = re.fullmatch(rf"供[ \t]+({ID})[ \t]+使用本镜尾帧", label)
            if label != "用户明确要求尾帧" and (target is None or target[1] == path.stem):
                self.add("output_relay", path, "Set one 输出接力：不适用, 供 <later-shot-ID> 使用本镜尾帧 or 用户明确要求尾帧")
            elif body.get("return_last_frame") is not True:
                self.add("output_relay", path, "An outgoing relay requires return_last_frame=true")

    def check_binding(self, path, text, refs, roles, new_format):
        # The 资产绑定 table is what the prompt's 图片N/音频N references are written from.
        rows, declared_empty = binding_rows(text, "资产绑定")
        counts, expected = {}, []
        for (item_type, _, url), role in zip(refs, roles):
            counts[item_type] = counts.get(item_type, 0) + 1
            expected.append((MEDIA_WORDS[item_type] + str(counts[item_type]), url.strip().lstrip("@"), role))
        if not rows:
            if expected and declared_empty:
                self.add("binding_mismatch", path, "## 资产绑定 says 不适用 but the request contains media")
            elif expected and new_format:
                self.add("binding_missing", path, "Add a ## 资产绑定 table with one row per media item in the request")
            return
        actual = [(row[0], row[3].lstrip("@"), row[4] if row[4] in MEDIA_ROLES else "")
                  if len(row) >= 5 else (row[0], "", "") for row in rows]
        if expected == actual:
            return
        if sorted(expected) == sorted(actual):
            self.add("binding_order", path, "## 资产绑定 row order must match the request content order")
        else:
            missing = [item for item in expected if item not in actual]
            extra = [item for item in actual if item not in expected]
            self.add("binding_mismatch", path, f"## 资产绑定 differs from the request media (number, path, role): "
                       f"missing {missing}, unexpected {extra}")

    def check_voice_table(self, path, text, audio_items, new_format):
        # audio_items: (音频 number, url as written, local file or None) in content order.
        expected = {number: (url, value) for number, url, value in audio_items}
        rows, declared_empty = binding_rows(text, "音色绑定")
        if not rows:
            if expected and declared_empty:
                self.add("voice_table", path, "## 音色绑定 says 不适用 but the request contains reference audio")
            elif expected and new_format:
                self.add("voice_table_missing", path, "Add a ## 音色绑定 table with one row per reference audio")
            return
        if not expected:
            self.add("voice_table", path, "## 音色绑定 lists audio that the request does not contain")
            return
        self.load_tones()
        seen = set()
        for row in rows:
            number = re.fullmatch(r"音频\s*(\d+)", row[0])
            if not number or int(number[1]) not in expected:
                self.add("voice_table", path, f"## 音色绑定 row '{row[0]}' has no matching reference audio")
                continue
            index = int(number[1])
            url, value = expected[index]
            ledger = self.tones.get(value.resolve(), []) if value else []
            if index in seen or len(row) < 4 or row[2].lstrip("@") != url.strip().lstrip("@"):
                self.add("voice_table", path, f"## 音色绑定 row 音频{index} is duplicated, incomplete or names another sample")
            elif len(ledger) == 1 and (row[1], row[3]) != (ledger[0][0], ledger[0][2]):
                self.add("voice_table", path, f"## 音色绑定 row 音频{index} must copy the character and voice_spec of tones.md")
            seen.add(index)
        if seen != set(expected):
            self.add("voice_table", path, "Every reference audio needs its own ## 音色绑定 row")

    def resolved_video_model(self, path, call_id):
        selection = self.film.load_model_selection(self.root) or {}
        choices = selection.get("models", {}).get("video", {}).get("choices")
        choice = choices.get(call_id) if isinstance(choices, dict) else None
        choice = choice if isinstance(choice, dict) else {}
        resolved = choice.get("resolved_model_id")
        endpoint = call_id.lower().startswith("ep-") or choice.get("kind") == "endpoint"
        model = call_id if resolved is None and not endpoint else resolved
        if not exact_model_id(model):
            self.add("duration_model", path, f"No exact model for {call_id}. Re-select with ark_film_models.py select to record its exact version")
            return None
        return model

    def duration_attestation(self, path, labels, model, mode):
        if not labels:
            return None
        parts = [part.strip() for part in labels[0].split("|")] if len(labels) == 1 else []
        if len(parts) == 6:
            status, stated_model, stated_mode, span, source, verified_on = parts
            if (status == "已核验" and stated_model == model and stated_mode == mode and official_duration_doc(source)
                    and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", verified_on)):
                try:
                    date.fromisoformat(verified_on)
                except ValueError:
                    pass
                else:
                    if mode == "edit" and span == "-1":
                        return (-1, -1)
                    match = re.fullmatch(r"([1-9][0-9]*)-([1-9][0-9]*)[ \t]+秒", span) if mode != "edit" else None
                    if match:
                        low, high = map(int, match.groups())
                        if low <= high:
                            return low, high
        self.add("duration_unverified", path, "时长核验 is pending, ambiguous or invalid; record 已核验 with the exact model, "
                 f"{mode} mode, matching duration format, an official Ark HTTPS document and a valid YYYY-MM-DD date")
        return None

    def check_duration(self, path, text, body, prompt, roles):
        model = self.resolved_video_model(path, body["model"])
        task = body.get("omni_reference_task_type", "auto")
        if task not in ("auto", "reference", "edit", "extend"):
            self.add("video_task", path, "omni_reference_task_type must be auto, reference, edit or extend when specified")
        strict = any(role in roles for role in ("first_frame", "last_frame"))
        reference = any(role in roles for role in ("reference_image", "reference_video", "reference_audio"))
        mode = task if task in ("edit", "extend", "reference") else "strict" if strict else "reference" if reference else "normal"
        if task == "reference" and not reference:
            self.add("video_task", path, "An explicit reference task needs a general reference image, video or audio")
        if "omni_reference_task_type" in body and task in ("auto", "reference", "extend") and model in SEEDANCE_20:
            self.add("video_task_model", path, "This exact Seedance 2.0 model does not support omni_reference_task_type")
        current = prose(text)
        duration_labels = fields(current, "时长核验")
        attested = self.duration_attestation(path, duration_labels, model, mode)
        if strict and model in SEEDANCE_25 and body.get("ratio", "adaptive") != "adaptive":
            self.add("video_ratio", path, "Seedance 2.5 strict first/last-frame mode needs ratio adaptive or omitted")
        if task in ("edit", "extend"):
            if "reference_video" not in roles:
                self.add("video_task_source", path, f"An explicit {task} needs at least one reference_video")
            if model in SEEDANCE_25 | SEEDANCE_26 and body.get("ratio") != "adaptive":
                self.add("video_ratio", path, f"An explicit {task} needs ratio adaptive for this model")
        duration = body.get("duration")
        if task == "edit":
            if model not in SEEDANCE_25 | SEEDANCE_26:
                self.add("video_task_model", path, "Explicit edit requires a supported exact Seedance 2.5 or 2.6 model")
            if type(duration) is not int or duration != -1:
                self.add("video_duration", path, "An explicit video edit needs integer duration -1")
            else:
                self.add("duration_review", path, "Video edit inherits the source length; verify model support, the selected source length and timeline separately", "warning")
            return
        if type(duration) is not int or duration <= 0:
            self.add("video_duration", path, "Set duration to an explicit positive integer in seconds for a planned shot; do not use the model default or -1")
            return
        limits = VIDEO_DURATION_LIMITS.get(model)
        if model is not None and limits is None and attested is None:
            if not duration_labels:
                self.add("duration_unverified", path, f"No built-in {mode} duration rule for {model}; add a current Ark duration attestation (时长核验)")
        elif limits and not limits[0] <= duration <= limits[1]:
            self.add("video_duration", path, f"Selected model {model} supports {limits[0]}–{limits[1]} whole seconds; duration is {duration}")
        elif attested and not attested[0] <= duration <= attested[1]:
            self.add("video_duration", path, f"Recorded {mode} duration range for {model} is {attested[0]}–{attested[1]} whole seconds; duration is {duration}")
        header = re.split(r"^##[ \t]+", current, maxsplit=1, flags=re.M)[0]
        labels = SHOT_DURATION.findall(header)
        value = re.match(r"([0-9]+)[ \t]*秒(?=$|\s|[，,；;])", labels[0]) if len(labels) == 1 else None
        if value is None or int(value[1]) != duration:
            self.add("shot_duration", path, "Set one '- 时长：N 秒' in the shot header matching request duration")
        ranges = [(int(start), int(end)) for start, end in PROMPT_INTERVAL.findall(prompt)]
        if not ranges:
            self.add("prompt_duration_review", path, "No standard time ranges found; verify the prompt covers the planned shot length", "warning")
        elif (ranges[0][0] != 0 or ranges[-1][1] != duration or any(start >= end for start, end in ranges)
              or any(left[1] != right[0] for left, right in zip(ranges, ranges[1:]))):
            self.add("prompt_duration", path, "Prompt time ranges must run continuously from 0 to request duration")

    def check_shot(self, path, expected_request=None):
        path = Path(path).resolve()
        text = self.read(path)
        if text is None:
            return
        self.check_screenplay(path, text)
        self.check_sources(path, text)
        self.check_gate(path, text)
        try:
            body = self.film.request_from_markdown(path, "video", text=text)
            if expected_request is not None and self.film.json_hash(body) != self.film.json_hash(expected_request):
                raise ValueError("the request changed before preflight; review the updated shot and start again")
            self.check_output_relay(path, text, body)
            content = body["content"]
            texts = [item.get("text") for item in content if isinstance(item, dict) and item.get("type") == "text"]
            if len(texts) != 1 or not isinstance(texts[0], str) or not texts[0].strip():
                raise ValueError("Expected exactly one non-empty text item")
            prompt = texts[0]
            if PLACEHOLDER.search(json.dumps(body, ensure_ascii=False)) or not body["model"].strip():
                self.add("request_placeholder", path, "Replace request placeholders")
            prompt_section = section(text, PROMPT_HEADINGS[0])
            new_format = bool(prompt_section)
            legacy_prompt = re.search(r"^##\s+" + PROMPT_HEADINGS[1] + r"(?=[\s]|$)", prose(text), re.M)
            if not new_format and legacy_prompt:
                prompt_section = section(text, PROMPT_HEADINGS[1])
            elif legacy_prompt and re.search(r"^\[SEEDANCE\]提示词[：:]", section(text, PROMPT_HEADINGS[1]), re.M):
                self.add("prompt_duplicate", path, "Keep one prompt section: remove the legacy ## 对应的全部提示词内容")
            written = re.search(r"^\[SEEDANCE\]提示词[：:]\s*(.*)", prompt_section, re.M | re.S)
            if written is None or written[1].strip() != prompt:
                self.add("prompt_mismatch", path, "Seedance prompt and request text differ")
            if body.get("watermark") is not False:
                self.add("watermark_review", path, "Watermark is not false. Confirm an explicit user exception", "warning")
            roles = []
            refs = list(self.film.media_refs(body, "video"))
            if len(content) != len(refs) + 1:
                self.add("content_shape", path, "Unknown or malformed content items")
            implicit_first = len(refs) == 1 and refs[0][:2] == ("image_url", None)
            local_images, local_audio, local_relays = [], [], []
            media_counts = {"image_url": 0, "video_url": 0, "audio_url": 0}
            audio_bindings, audio_items = [], []
            for item_type, role, url in refs:
                media_counts[item_type] += 1
                allowed = {"image_url": {"first_frame", "last_frame", "reference_image"},
                           "video_url": {"reference_video"}, "audio_url": {"reference_audio"}}
                if role not in allowed[item_type] and not implicit_first:
                    self.add("media_role", path, f"Invalid {item_type} role {role}")
                roles.append(role or ("first_frame" if implicit_first else ""))
                kind, value = self.film.classify_media_ref(url, self.root)
                if item_type == "audio_url":
                    audio_items.append((media_counts[item_type], url, value if kind == "local" else None))
                if kind != "local":
                    self.add("remote_review", path, f"{item_type} requires manual provenance/review verification", "warning")
                    continue
                if not value.stat().st_size:
                    self.add("media_empty", path, f"Empty media file {value.name}")
                self.film._check_local_extension(item_type, value)
                if item_type == "audio_url":
                    local_audio.append(value)
                    self.check_tone(path, value, prompt)
                    rows = self.tones.get(value.resolve(), [])
                    if len(rows) == 1:
                        audio_bindings.append((rows[0][0], media_counts[item_type]))
                elif item_type == "image_url":
                    # Under reference/frames/, the shot's own keyframes are reviewed images; anything else is a relay tail.
                    keyframe = own_keyframe(path, value)
                    if value.parent.name == "frames" and not keyframe:
                        local_relays.append(value)
                        self.check_relay(path, value)
                    else:
                        local_images.append(value)
                        self.check_reference(path, value, keyframe=keyframe)
                        if keyframe and value.stem.endswith("-L") and body.get("return_last_frame") is True:
                            self.add("tail_frame_overwrite", path,
                                     f"return_last_frame=true would overwrite this shot's own end keyframe {value.name}, "
                                     f"which it also uses as input; drop the {value.name} reference or set return_last_frame=false")
            for word, item_type in (("图片", "image_url"), ("视频", "video_url"), ("音频", "audio_url")):
                for number in re.findall(word + r"\s*(\d+)", prompt):
                    if not 1 <= int(number) <= media_counts[item_type]:
                        self.add("media_index", path, f"{word}{number} is outside the supplied media list")
            for character, number in audio_bindings:
                if not re.search(re.escape(character) + r"[^。！？\n]{0,100}音频\s*" + str(number) + r"(?!\d)", prompt):
                    self.add("audio_index_binding", path, f"Bind {character} explicitly to 音频{number}")
            self.check_binding(path, text, refs, roles, new_format)
            self.check_voice_table(path, text, audio_items, new_format)
            gate = section(text, "汇合门")
            for label, used in ((r"参考图", local_images), (r"样音|音色|音频参考", local_audio),
                                (r"接力帧|接力|^入接[：:]", local_relays)):
                if used:
                    rows = [cells(line) for line in gate.splitlines() if line.startswith("|")]
                    if not any(len(row) >= 2 and re.search(label, row[0]) and row[1] == "通过" for row in rows):
                        self.add("gate_required", path, "Referenced media must have a passed review row")
            if re.search(r"^-\s*接力[：:]", prose(text), re.M) and not local_relays:
                relay_line = re.search(r"^-\s*接力[：:]\s*(.+)$", prose(text), re.M)
                if relay_line and relay_line[1].strip() != "不适用":
                    self.add("relay_unbound", path, "Relay is declared but no local relay image is in the request")
            if "last_frame" in roles and "first_frame" not in roles:
                self.add("frame_mode", path, "A last frame requires a first frame")
            if any(role in roles for role in ("first_frame", "last_frame")) and any(
                    role in roles for role in ("reference_image", "reference_video")):
                self.add("frame_mode", path, "Strict frame roles cannot be mixed with general reference roles")
            if roles.count("first_frame") > 1 or roles.count("last_frame") > 1:
                self.add("frame_mode", path, "Strict frame roles must be unique")
            if "reference_audio" in roles and any(role in roles for role in ("first_frame", "last_frame")):
                self.add("audio_frame_conflict", path, "Reference audio conflicts with strict first/last-frame mode")
            if self.check_model(body, path):
                self.check_duration(path, text, body, prompt, roles)
                self.film.plan_request(body, "video", self.root)
        except (OSError, ValueError, KeyError, TypeError, self.film.NotSubmitted) as exc:
            self.add("request_invalid", path, str(exc))

    def check_model(self, body, path):
        """False when the video model is not one the user selected: the request is then not planned any further."""
        check = getattr(self.film, "check_model_selection", None)
        if check is None:
            self.add("script_version", path, "ark_film_generate.py beside this checker is older and cannot verify the model selection; copy the current version")
            return False
        try:
            check(self.root, "video", body["model"])
        except self.film.ModelNotSelected as exc:
            self.add("model_selection", path, str(exc))
            return False
        return True

    def run(self, shots, expected_request=None):
        self.index_assets()
        self.check_reference_images()
        shots = list(shots)
        if not shots:
            self.add("storyboard_missing", self.root, "No storyboard Markdown selected")
        if expected_request is not None and len(shots) != 1:
            raise ValueError("an expected request belongs to exactly one shot")
        for shot in shots:
            self.check_shot(shot, expected_request=expected_request)
        return {"ok": not any(item["level"] == "error" for item in self.issues),
                "shots_checked": len(shots), "issues": self.issues,
                "manual_checks": ["Current model/schema and account access", "Actual media quality and audition",
                                  "Sample duration limits for the selected model", "Authorization for this specific generation"]}


def check_project(root, shots=None, film=None, assets_dir=None, tones_md=None, storyboard_dir=None, *, expected_request=None):
    root = Path(root).resolve()
    selected = [local_path(str(path), root) for path in shots] if shots is not None else sorted(
        local_path(str(storyboard_dir or "storyboard"), root).rglob("*.md"))
    return Checker(root, film, assets_dir, tones_md).run(selected, expected_request=expected_request)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--shot", action="append", help="Project-relative shot path. Repeat to select several")
    parser.add_argument("--storyboard-dir", help="Override storyboard directory")
    parser.add_argument("--assets-dir", help="Override asset directory")
    parser.add_argument("--tones-md", help="Override voice ledger path")
    parser.add_argument("--json", action="store_true", help="Print structured results without prompts or API bodies")
    args = parser.parse_args(argv)
    report = check_project(args.project, args.shot, assets_dir=args.assets_dir, tones_md=args.tones_md,
                           storyboard_dir=args.storyboard_dir)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"PREFLIGHT {'PASS' if report['ok'] else 'BLOCKED'} ({report['shots_checked']} shots)")
        for item in report["issues"]:
            print(f"{item['level'].upper()} [{item['code']}] {item['file']} - {item['message']}")
        print("Manual checks remain. This read-only check does not call Ark or authorize generation.")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None
    raise SystemExit(main())
