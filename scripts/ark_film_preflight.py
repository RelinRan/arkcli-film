#!/usr/bin/env python3
"""Read-only project/shot checks. Never calls Ark, uploads files or writes records."""
import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ID = r"[A-Za-z][A-Za-z0-9_]*(?:-[A-Za-z0-9_]+)*"
ASSET_HEADING = re.compile(rf"^#{{1,6}}\s+({ID})(?=\s|$)", re.M)
SOURCE = re.compile(r"`([^`\n]+\.md)`\s*/\s*\[([^\]\n]+)\]")
PLACEHOLDER = re.compile(r"\[(?:当期|与上方|完整|待填|待回填)|<当期|<官方|\（待填|\(待填")
FENCES = re.compile(r"^[ \t]*```[^\n]*\n.*?^[ \t]*```[^\n]*$", re.M | re.S)
LEDGER_HEADING = re.compile(r"^#{1,6}[ \t]+(?:Ark[ \t]+)?(?:生成记录|Generation Records)[ \t]*\r?$", re.M | re.I)  # current name first, the legacy one is still read
PROMPT_HEADINGS = ("视频提示词", "对应的全部提示词内容")  # current name first; the legacy one is still read
MEDIA_WORDS = {"image_url": "图片", "video_url": "视频", "audio_url": "音频"}
MEDIA_ROLES = ("first_frame", "last_frame", "reference_image", "reference_video", "reference_audio")
NOT_APPLICABLE = {"不适用", "无"}
SHOT_DURATION = re.compile(r"^-[ \t]*时长[：:][ \t]*([^\n]+)", re.M)
PROMPT_INTERVAL = re.compile(r"^[ \t]*(\d+)(?:\s*[sS秒])?[ \t]*[-–—~～至][ \t]*(\d+)\s*[sS秒][ \t]*[：:]", re.M)
# Published family rules, verified 2026-12-23 against Ark's Create Video Generation Task API.
# Full IDs are listed explicitly; endpoint IDs use the catalog name recorded by `models select`.
SEEDANCE_DURATIONS = {
    "doubao-seedance-2-6": ("261215", 30), "doubao-seedance-2-6-flash": ("261215", 30),
    "doubao-seedance-2-5": ("260628", 30), "doubao-seedance-2-5-flash": ("261115", 30),
    "doubao-seedance-2-0": ("260128", 15), "doubao-seedance-2-0-fast": ("260128", 15),
    "doubao-seedance-2-0-mini": ("260615", 15),
}
VIDEO_DURATION_LIMITS = {name + suffix: (4, max_seconds)
                         for name, (version, max_seconds) in SEEDANCE_DURATIONS.items()
                         for suffix in ("", "-" + version)}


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
    # Historical requests/responses are not current asset references or review decisions.
    text = LEDGER_HEADING.split(text, maxsplit=1)[0]
    return FENCES.sub("", text)


def section(text, title):
    match = re.search(r"^##\s+" + re.escape(title) + r"[^\n]*\n(.*?)(?=^##\s|\Z)", prose(text), re.M | re.S)
    return match[1] if match else ""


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
                ("prompt", r"提示词|请求 JSON"), ("relay", r"接力帧|接力")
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
            if value.suffix.lower() == ".mp3":
                voice = load_sibling("ark_film_voice")
                if voice.mp3_duration_seconds(value) is None:
                    self.add("tone_mp3", path, f"Cannot parse MP3 {value.name}")
            else:
                self.add("tone_format_review", path, "Non-MP3 audio requires manual format/duration review", "warning")

    def check_reference(self, path, value):
        # Sidecar status is a human review assertion, not a computer-vision assessment.
        sidecar = value.with_suffix(".md")
        text = self.read(sidecar)
        if text is None:
            return
        review = section(text, "验收")
        if not re.search(r"^-\s*状态[：:]\s*已验收\s*$", review, re.M):
            self.add("image_unreviewed", path, f"Missing 已验收 status in {sidecar.name}")
        self.check_sources(sidecar, text)
        matching = [key for key in self.assets if value.stem == key or value.stem.startswith(key + "-")]
        if matching:
            key = max(matching, key=len)
            declared = {match[2].strip() for match in SOURCE.finditer(prose(text))}
            if key not in declared:
                self.add("image_asset_mismatch", path, f"Image {value.name} does not declare its asset {key}")
        else:
            self.add("image_asset_review", path, f"Cannot infer an asset ID from {value.name}. Verify its source manually", "warning")
        self.add("image_identity_review", path, f"Confirm {value.name} still matches the reviewed image", "warning")

    def check_relay(self, path, value):
        if value.suffix.lower() != ".png" or not value.stem.endswith("-L"):
            self.add("relay_name", path, "Relay frame must be a PNG named <previous-shot>-L.png")
            return
        previous = value.stem[:-2]
        if previous == path.stem:
            self.add("relay_cycle", path, "A shot cannot depend on its own last frame")
            return
        candidates = list(path.parent.rglob(previous + ".md"))
        if len(candidates) != 1:
            self.add("relay_source", path, f"Cannot identify previous shot {previous}")
            return
        prior = self.read(candidates[0])
        if prior is not None:
            review = section(prior, "媒体验收")
            if not re.search(r"^-\s*状态[：:]\s*已验收\s*$", review, re.M):
                self.add("relay_unreviewed", path, f"Previous shot {previous} lacks 已验收 media status")
        videos = [self.root / "video" / (previous + suffix) for suffix in (".mp4", ".mov")]
        if not any(video.is_file() and video.stat().st_size for video in videos):
            self.add("relay_video", path, f"Missing saved previous video {previous}")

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

    def check_duration(self, path, text, body, prompt):
        model = body["model"]
        selection = self.film.load_model_selection(self.root) or {}
        entry = selection.get("models", {}).get("video", {})
        choices = entry.get("choices")
        choice = choices.get(model) if isinstance(choices, dict) else None
        catalog_model = choice.get("model") if isinstance(choice, dict) else None
        limits = VIDEO_DURATION_LIMITS.get(model)
        if limits is None and isinstance(catalog_model, str):
            limits = VIDEO_DURATION_LIMITS.get(catalog_model)
        duration = body.get("duration")
        if body.get("omni_reference_task_type") == "edit":
            if type(duration) is not int or duration != -1:
                self.add("video_duration", path, "An explicit video edit needs duration -1; fixed-duration storyboard generation is a different task")
            else:
                self.add("duration_review", path, "Video edit inherits the source length; verify model support, source and timeline separately", "warning")
            return
        if type(duration) is not int or duration <= 0:
            self.add("video_duration", path, "Set duration to an explicit positive integer in seconds for a planned shot; do not use the model default or -1")
            return
        if limits is None:
            self.add("duration_review", path, "No local duration rule for this selected model; verify the exact model and task against the current Ark contract", "warning")
        elif not limits[0] <= duration <= limits[1]:
            self.add("video_duration", path, f"Selected model {model} supports {limits[0]}–{limits[1]} whole seconds; duration is {duration}")
        header = prose(text).split("\n##", 1)[0]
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

    def check_shot(self, path):
        path = Path(path).resolve()
        text = self.read(path)
        if text is None:
            return
        self.check_screenplay(path, text)
        self.check_sources(path, text)
        self.check_gate(path, text)
        try:
            current = LEDGER_HEADING.split(text, maxsplit=1)[0]
            request_section = re.search(r"^##\s+请求 JSON\s*\n(.*?)(?=^##\s|\Z)", current, re.M | re.S)
            blocks = self.film.JSON_BLOCK_RE.findall(request_section[1]) if request_section else []
            if len(blocks) != 1:
                raise ValueError("Keep exactly one JSON block under ## 请求 JSON")
            body = json.loads(blocks[0])
            if not isinstance(body, dict):
                raise ValueError("Expected a JSON object")
            if body != self.film.request_from_markdown(path, "video"):
                raise ValueError("Executor request differs from the current request section")
            if self.film.body_kind(body) != "video":
                raise ValueError("Expected video request with model and content[]")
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
                    if value.parent.name == "relay":
                        local_relays.append(value)
                        self.check_relay(path, value)
                    else:
                        local_images.append(value)
                        self.check_reference(path, value)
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
            for label, used in ((r"参考图", local_images), (r"样音|音色|音频参考", local_audio), (r"接力帧|接力", local_relays)):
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
                self.check_duration(path, text, body, prompt)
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

    def run(self, shots):
        self.index_assets()
        shots = list(shots)
        if not shots:
            self.add("storyboard_missing", self.root, "No storyboard Markdown selected")
        for shot in shots:
            self.check_shot(shot)
        return {"ok": not any(item["level"] == "error" for item in self.issues),
                "shots_checked": len(shots), "issues": self.issues,
                "manual_checks": ["Current model/schema and account access", "Actual media quality and audition",
                                  "Sample duration limits for the selected model", "Authorization for this specific generation"]}


def check_project(root, shots=None, film=None, assets_dir=None, tones_md=None, storyboard_dir=None):
    root = Path(root).resolve()
    selected = [local_path(str(path), root) for path in shots] if shots is not None else sorted(
        local_path(str(storyboard_dir or "storyboard"), root).rglob("*.md"))
    return Checker(root, film, assets_dir, tones_md).run(selected)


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
