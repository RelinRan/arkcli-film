#!/usr/bin/env python3
"""Generate one fixed character voice sample with arkcli TTS and bind it in tones.md.

Modes (real synthesis always needs the user's authorization for that specific call):
  (no flag)   offline preview: validate the arguments, estimate the sample length, show the plan
  --dry-run   arkcli client preview: zero network, nothing is written
  --confirm   real synthesis. The sample is saved as <project>/tones/<character>.mp3 and the
              binding row is upserted in <project>/tones/tones.md; replaced files are backed up
              under <project>/back/tones/ first.

The TTS model is never a built-in default: --model, or else the tts choice recorded in
<project>/settings/models.json by ark_film_models.py select, and it must be one of the recorded choices.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import NamedTuple, Optional

HERE = Path(__file__).resolve().parent
SAMPLE_RATES_ALLOWED = ("8000", "16000", "22050", "24000", "32000", "44100", "48000")
# Seedance 2.5 accepts one reference-audio segment of [2, 30] seconds (official snapshot,
# references/official/create-video-generation-task-api.md). Re-verify before submitting a video.
REFERENCE_AUDIO_RANGE = (2.0, 30.0)
PLACEHOLDER_SPEC = "（待填：与 assets/character.md 的声音设定逐字一致）"
TONES_HEADER = "| character | speaker_id | voice_spec | tone_path | note (source/version/confirmation) |"
TONES_TEMPLATE = (
    "# 角色音色台账\n\n"
    "每个有台词的角色固定一段样音，在适用的对白镜头中复用。无对白和严格首尾帧镜头不附加音频参考。`tone_path` 是项目相对路径，分镜请求 JSON 以 `@` 加该路径引用"
    "（如 `@tones/林云舟.mp3`）；`voice_spec` 是提示词中逐字复用的音色描述，与 `assets/character.md` 的声音设定一致；"
    "`note` 记录来源、版本、实际 MP3 的 `sha256=<64 位十六进制>` 与试听状态（待试听 / 已确认），不拼入提示词。\n\n"
    + TONES_HEADER + "\n|---|---|---|---|---|\n"
)
TAG_RE = re.compile(r"\[(?:ACTION|DIALOGUE|PARENTHETICAL|TRANSITION)\]\s*", re.I)
CJK_RE = re.compile(r"[\u3040-\u9fff\uac00-\ud7af]")
INVALID_NAME_PARTS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
                    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}
BITRATES_V1_L3 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
BITRATES_V2_L3 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
SAMPLE_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


class VoiceError(RuntimeError):
    """The sample cannot be generated or bound as requested."""


def load_runner():
    """The arkcli transport lives in the sibling runner; both keep their file names inside a project."""
    source = HERE / "ark_film_generate.py"
    spec = importlib.util.spec_from_file_location("ark_film_generate", source)
    module = importlib.util.module_from_spec(spec)
    exec(compile(spec.loader.get_source("ark_film_generate"), str(source), "exec"), module.__dict__)  # no __pycache__ in the project
    return module


def clean_text(text):
    """Drop the screenplay retrieval tags; every line keeps its own wording."""
    return TAG_RE.sub("", text).strip()


def estimate_seconds(text, speech_rate=0):
    """Rough spoken length: about 4.5 CJK characters per second at the default speech rate."""
    letters = [char for char in text if not char.isspace()]
    cjk = sum(1 for char in letters if CJK_RE.match(char))
    rate_factor = 1.0 / (1.0 + speech_rate / 100.0) if speech_rate > -50 else 1.0
    return round((cjk / 4.5 + (len(letters) - cjk) / 13.0) * rate_factor, 1)


def safe_file_stem(name):
    """Turn a character name into a file stem that is valid on Windows, macOS and Linux."""
    stem = INVALID_NAME_PARTS.sub("", name).strip().strip(". ")
    if not stem or len(stem) > 80:
        raise VoiceError(f"character name cannot be used as a file name: {name!r}")
    if "`" in stem:
        raise VoiceError(f"sample file name cannot contain a Markdown backtick: {name!r}")
    if any(part.rstrip().upper() in WINDOWS_RESERVED for part in stem.split(".")):
        raise VoiceError(f"character name resolves to a reserved file name: {name!r}")
    return stem


def mp3_duration_seconds(path):
    """Best-effort duration read from the MP3 frame headers; None when the stream cannot be parsed."""
    return mp3_data_duration_seconds(Path(path).read_bytes())


def mp3_data_duration_seconds(data):
    offset = 0
    if data[:3] == b"ID3" and len(data) >= 10:
        size = ((data[6] & 0x7F) << 21) | ((data[7] & 0x7F) << 14) | ((data[8] & 0x7F) << 7) | (data[9] & 0x7F)
        offset = 10 + size + (10 if data[5] & 0x10 else 0)
    end = len(data) - 128 if len(data) >= 128 and data[-128:-125] == b"TAG" else len(data)

    def frame(start):
        """Return (seconds, byte length) of the Layer III frame starting at `start`, else None."""
        if start + 4 > end or data[start] != 0xFF or (data[start + 1] & 0xE0) != 0xE0:
            return None
        version, layer = (data[start + 1] >> 3) & 0x3, (data[start + 1] >> 1) & 0x3
        bitrate_index, rate_index = data[start + 2] >> 4, (data[start + 2] >> 2) & 0x3
        if version == 1 or layer != 1 or bitrate_index in (0, 15) or rate_index == 3:
            return None
        rate = SAMPLE_RATES[version][rate_index]
        bitrate = (BITRATES_V1_L3 if version == 3 else BITRATES_V2_L3)[bitrate_index] * 1000
        return (1152 if version == 3 else 576) / rate, (144 if version == 3 else 72) * bitrate // rate + ((data[start + 2] >> 1) & 0x1)

    seconds, frames = 0.0, 0
    while offset + 4 <= end:
        parsed = frame(offset)
        if parsed is None:
            offset += 1
            continue
        duration, length = parsed
        following = offset + length
        if following > end or (following + 4 <= end and frame(following) is None):
            offset += 1  # a false sync: the next frame does not start where this header says
            continue
        seconds += duration
        frames += 1
        offset = following
    return round(seconds, 2) if frames else None


def build_argv(plan, save_to, dry_run):
    argv = ["+gen"]
    if plan["profile"]:
        argv += ["--profile", plan["profile"]]
    argv += ["--modality", "audio", "--model", plan["model"], "--speaker", plan["speaker"]]
    for flag, value in (("--speech-rate", plan["speech_rate"]), ("--loudness-rate", plan["loudness_rate"]),
                        ("--emotion", plan["emotion"]), ("--additions", plan["additions"])):
        if value is not None:
            argv += [flag, str(value)]
    argv += ["--sample-rate", plan["sample_rate"], "--output-format", "mp3", "--save-to", str(save_to),
             "--no-open", "--format", "json"]
    if dry_run:
        argv.append("--dry-run")
    return argv + ["--", plan["text"]]


def selected_tts_model(film, project):
    """The TTS model the user selected for this project, or None before a selection exists."""
    try:
        selection = film.load_model_selection(project)
    except film.ModelNotSelected as exc:
        raise VoiceError(str(exc)) from exc
    entry = selection.get("models", {}).get("tts") if selection else None
    model = entry.get("default") if isinstance(entry, dict) else None
    return model if isinstance(model, str) and model else None


def plan_from_args(args, project, film):
    if args.text_file is not None and not Path(args.text_file).is_file():
        raise VoiceError(f"text file not found: {args.text_file}")
    raw_text = args.text if args.text is not None else Path(args.text_file).read_text(encoding="utf-8-sig")
    text = clean_text(raw_text)
    if not text:
        raise VoiceError("the sample text is empty")
    if "|" in text:
        raise VoiceError('the text cannot contain "|" (tones.md is a Markdown table)')
    validate_table_cell(args.character, "character name", required=True)
    validate_table_cell(args.voice_spec, "voice_spec")
    validate_table_cell(args.out_name, "output name")
    validate_table_cell(args.note, "note")
    if re.search(r"sha256\s*=|待试听|已确认|待确认|未确认|未通过|已撤销", args.note or "", re.I):
        raise VoiceError("--note cannot set the sample fingerprint or audition status")
    if args.speaker and not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.speaker):
        raise VoiceError(f"unsupported speaker ID: {args.speaker!r}")
    model = args.model or selected_tts_model(film, project)
    if model is None:
        raise VoiceError("no TTS model was given and the project has no selected tts model; " + film.selection_hint())
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", model):
        raise VoiceError(f"unsupported model name: {model!r}")
    try:
        profile = film.check_model_selection(project, "tts", model, args.profile)
    except film.ModelNotSelected as exc:
        raise VoiceError(str(exc)) from exc
    if profile and not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", profile):
        raise VoiceError(f"unsupported --profile name: {profile!r}")
    for label, value in (("speech-rate", args.speech_rate), ("loudness-rate", args.loudness_rate)):
        if value is not None and not -50 <= value <= 100:
            raise VoiceError(f"--{label} must be between -50 and 100")
    if args.sample_rate not in SAMPLE_RATES_ALLOWED:
        raise VoiceError("--sample-rate must be one of " + ", ".join(SAMPLE_RATES_ALLOWED))
    if args.emotion and not re.fullmatch(r"[A-Za-z_]{1,40}", args.emotion):
        raise VoiceError(f"unsupported --emotion: {args.emotion!r}")
    additions = None
    if args.additions is not None:
        try:
            additions = json.loads(args.additions)
        except ValueError as exc:
            raise VoiceError(f"--additions must be a JSON object: {exc}") from exc
        if not isinstance(additions, dict):
            raise VoiceError("--additions must be a JSON object")
    stem = safe_file_stem(args.out_name or args.character)
    return {
        "character": args.character,
        "speaker": args.speaker,
        "model": model,
        "profile": profile,
        "text": text,
        "speech_rate": args.speech_rate,
        "loudness_rate": args.loudness_rate,
        "emotion": args.emotion,
        "additions": json.dumps(additions, ensure_ascii=False, separators=(",", ":")) if additions is not None else None,
        "sample_rate": args.sample_rate,
        "voice_spec": args.voice_spec,
        "tone_path": Path(project) / "tones" / (stem + ".mp3"),
        "tones_md": Path(project) / "tones" / "tones.md",
        "estimate_s": estimate_seconds(text, args.speech_rate or 0),
    }


def duration_warning(seconds):
    low, high = REFERENCE_AUDIO_RANGE
    if seconds is None:
        return "the saved sample is not a parsable MP3"
    if low <= seconds <= high:
        return None
    return (f"the sample lasts {seconds:g}s, outside the {low:g}-{high:g}s that Seedance 2.5 accepts for one "
            "reference-audio segment (snapshot value; re-verify before submitting a video)")


def validate_table_cell(value, label, required=False):
    if required and (not value or not value.strip() or value != value.strip() or value != value.strip("`")):
        raise VoiceError(f"{label} must be non-empty and have no surrounding whitespace or backticks")
    if value and ("|" in value or value.rstrip().endswith("\\")
                  or re.search(r"[\x00-\x1f\x7f\ufeff\ufffd]", value) or len(value.splitlines()) != 1):
        raise VoiceError(f'{label} must fit one Markdown cell without "|" or control characters')


def split_row(line):
    line = line.strip()
    if not line.startswith("|") or not line.endswith("|"):
        return []
    return [cell.strip() for cell in line[1:-1].split("|")]


def regular_file(path):
    """Distinguish a missing path from unsafe or inaccessible existing entries."""
    try:
        result = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(result.st_mode):
        raise VoiceError(f"expected a regular file, not a symlink or special file: {path}")
    return result


def ledger_bytes(path):
    return path.read_bytes() if regular_file(path) is not None else None


def path_key(path):
    # Refuse ambiguous aliases even when editing on a case-sensitive filesystem.
    return unicodedata.normalize("NFC", "/".join(part.rstrip(". ") for part in path.parts)).casefold()


class ToneLedger(NamedTuple):
    raw: Optional[bytes]
    lines: list[str]
    table_end: int
    rows: dict[str, tuple[int, list[str]]]
    paths: dict[str, str]


def read_tone_ledger(tones_md, project):
    """Validate the entire active table before trusting an absent row or path."""
    raw = ledger_bytes(tones_md)
    if raw is None:
        return ToneLedger(None, [], 0, {}, {})
    try:
        text = raw.decode("utf-8")
    except UnicodeError as exc:
        raise VoiceError(f"{tones_md}: expected UTF-8 without BOM") from exc
    if any(char in text for char in ("\ufeff", "\ufffd", "\x00")):
        raise VoiceError(f"{tones_md}: expected UTF-8 without BOM, NUL or replacement characters")

    def malformed(line_no, detail):
        return VoiceError(f"malformed tone ledger {tones_md}:{line_no + 1}: {detail}")

    lines = text.splitlines(keepends=True)
    headers = [index for index, line in enumerate(lines) if split_row(line)[:2] == ["character", "speaker_id"]]
    if not headers:
        raise malformed(0, f"missing tones table (expected {TONES_HEADER})")
    header = headers[0]
    columns = split_row(lines[header])
    if (len(headers) != 1 or not lines[header].startswith("|") or len(columns) != 5
            or columns[2:4] != ["voice_spec", "tone_path"]
            or columns[4] not in ("note", "note (source/version/confirmation)")):
        raise malformed(header, "expected one unambiguous five-column tones table")
    delimiter = split_row(lines[header + 1]) if header + 1 < len(lines) else []
    if (len(delimiter) != 5 or not lines[header + 1].startswith("|")
            or not all(re.fullmatch(r":?-{3,}:?", cell) for cell in delimiter)):
        raise malformed(header + 1, "missing or invalid Markdown separator")

    rows, paths = {}, {}
    root = Path(project).resolve()
    end = header + 2
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        cells = split_row(lines[end])
        if not lines[end].startswith("|") or len(cells) != 5 or not cells[0].strip("`") or not cells[3]:
            raise malformed(end, "expected five cells, including a character and tone path")
        if any(re.search(r"[\x00-\x1f\x7f]", cell) for cell in cells):
            raise malformed(end, "unexpected control character in a table cell")
        character, tone = cells[0].strip("`"), cells[3].strip("`").lstrip("@").replace("\\", "/")
        relative = Path(tone)
        if not tone or relative.is_absolute() or PureWindowsPath(tone).drive:
            raise malformed(end, "tone_path must be project-relative")
        local = root / relative
        try:
            resolved = local.resolve()
            resolved.relative_to(root)
        except (ValueError, OSError, RuntimeError) as exc:
            raise malformed(end, "tone_path must resolve within the project") from exc
        keys = {path_key(local), path_key(resolved)}
        if character in rows or any(key in paths for key in keys):
            raise malformed(end, "duplicate character or tone_path")
        rows[character] = end, cells
        paths.update((key, character) for key in keys)
        end += 1
    if any(line.lstrip().startswith("|") for line in lines[end:]):
        raise malformed(end, "table rows must be contiguous; move other tables outside tones.md")
    return ToneLedger(raw, lines, end, rows, paths)


def check_destination(plan, project, ledger, no_ledger):
    tone = plan["tone_path"]
    tones_dir = tone.parent
    if tones_dir.resolve() != Path(project).resolve() / "tones":
        raise VoiceError(f"refusing a redirected tones directory: {tones_dir}")
    if tones_dir.exists() and not tones_dir.is_dir():
        raise VoiceError(f"expected a tones directory: {tones_dir}")
    current = regular_file(tone)
    character = plan["character"]
    owner = ledger.paths.get(path_key(tone.resolve()))
    if owner is not None and (no_ledger or owner != character):
        raise VoiceError(f"tone path already bound to {owner} in {plan['tones_md']}: {tone}")
    if no_ledger and current is not None:
        raise VoiceError(f"--no-ledger will not overwrite an existing sample: {tone}")
    return current


def tones_row(character, speaker, voice_spec, tone_path, note):
    spec = voice_spec or PLACEHOLDER_SPEC
    return f"| {character} | `{speaker}` | {spec} | `{tone_path}` | {note} |"


def write_tones_row(tones_md, character, row, ledger, film, project):
    """Write the prevalidated snapshot under its caller's lock, preserving unrelated text."""
    if ledger_bytes(tones_md) != ledger.raw:
        raise VoiceError(f"Concurrent edit detected; left the tone ledger untouched: {tones_md}")
    if ledger.raw is None:
        content = TONES_TEMPLATE + row + "\n"
    else:
        lines = ledger.lines.copy()
        entry = ledger.rows.get(character)
        index = entry[0] if entry else ledger.table_end
        newline = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
        if entry:
            lines[index] = row + (newline if lines[index].endswith("\n") else "")
        else:
            if not lines[index - 1].endswith("\n"):
                lines[index - 1] += newline
            lines.insert(index, row + newline)
        content = "".join(lines)
    backup = film.backup_existing(tones_md, project) if ledger.raw is not None else None
    incoming = None
    try:
        incoming = stage_bytes(tones_md, content.encode("utf-8"))
        if ledger.raw is None:
            # Atomic no-clobber also protects against a non-cooperating manual creation.
            publish_new(incoming, tones_md)
        else:
            if ledger_bytes(tones_md) != ledger.raw:
                raise VoiceError(f"Concurrent edit detected; left the tone ledger untouched: {tones_md}")
            os.replace(incoming, tones_md)
    finally:
        cleanup_incoming(incoming)
    return backup


def locate_sample(result, staging):
    """Use arkcli's local_path inside its private directory, else the newest staged MP3."""
    reported = result.get("local_path")
    candidates = [staging / reported] if isinstance(reported, str) and reported else []
    candidates += sorted((path for path in staging.rglob("*") if path.suffix.lower() == ".mp3"),
                         key=lambda path: path.lstat().st_mtime_ns, reverse=True)
    for path in candidates:
        try:
            path.resolve().relative_to(staging.resolve())
        except ValueError:
            continue
        if not path.is_symlink() and path.is_file() and path.stat().st_size:
            return path
    return None


def cleanup_incoming(path):
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            print(f"WARNING: could not remove local temporary file {path}: {exc}", file=sys.stderr)


def stage_bytes(destination, data):
    incoming = destination.with_name(destination.name + ".tmp-" + uuid.uuid4().hex)
    stream = incoming.open("xb")
    try:
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        cleanup_incoming(incoming)
        raise
    return incoming


def publish_new(incoming, destination):
    """Publish without ever overwriting a file that appeared after the precheck."""
    if os.name == "nt":
        os.rename(incoming, destination)  # Windows rename fails if the target exists.
    else:
        os.link(incoming, destination)   # On POSIX rename can replace the target; link cannot.


def install_sample(tone, data, current):
    incoming = stage_bytes(tone, data)
    try:
        if current is None:
            publish_new(incoming, tone)
        else:
            if revision(regular_file(tone)) != revision(current):
                raise VoiceError(f"sample changed before it could be replaced: {tone}")
            os.replace(incoming, tone)
    finally:
        cleanup_incoming(incoming)


def revision(file_stat):
    # Access time can change when the old sample is backed up; it is not a revision.
    if file_stat is not None:
        return (file_stat.st_dev, file_stat.st_ino, file_stat.st_size,
                file_stat.st_mtime_ns, file_stat.st_ctime_ns)
    return None


def install_binding(args, plan, row, data, ledger, expected_tone, film, project):
    tone, tones_md = plan["tone_path"], plan["tones_md"]
    tone.parent.mkdir(parents=True, exist_ok=True)
    # Serialize paid runs' local writes; do not hold a project lock while waiting for Ark.
    with film.path_write_lock(tones_md):
        if ledger_bytes(tones_md) != ledger.raw:
            raise VoiceError(f"Concurrent edit detected; left the tone ledger and sample untouched: {tones_md}")
        current = check_destination(plan, project, ledger, args.no_ledger)
        if revision(current) != expected_tone:
            raise VoiceError(f"sample changed during synthesis; left it untouched: {tone}")
        try:
            old_tone_backup = film.backup_existing(tone, project) if current is not None else None
            install_sample(tone, data, current)
        except (OSError, VoiceError) as exc:
            raise VoiceError(f"could not install voice sample at {tone}: {exc}") from exc
        backups = [old_tone_backup]
        if not args.no_ledger:
            try:
                backups.append(write_tones_row(tones_md, plan["character"], row, ledger, film, project))
            except (Exception, KeyboardInterrupt) as exc:
                try:
                    if regular_file(tone) is None or tone.read_bytes() != data:
                        raise VoiceError(f"sample changed during ledger update: {tone}")
                    if old_tone_backup is not None:
                        film.atomic_write_bytes(tone, old_tone_backup.read_bytes())
                        recovery = f"restored the previous sample from {old_tone_backup}"
                    else:
                        tone.unlink()
                        recovery = "removed the new sample"
                except Exception as rollback_error:
                    hint = f" and backup {old_tone_backup}" if old_tone_backup is not None else ""
                    raise VoiceError(f"could not update the tone ledger ({exc}) and sample rollback failed "
                                     f"({rollback_error}). Inspect {tone}{hint}") from exc
                raise VoiceError(f"could not update the tone ledger ({exc}). {recovery}") from exc
    return backups


def keep_recovery(sample, plan, project, unverified):
    """Publish a recovery copy outside tones/, retaining staging if this also fails."""
    folder = Path(project) / "back" / "tones"
    folder.mkdir(parents=True, exist_ok=True)
    label = "unverified" if unverified else "recovery"
    recovery = folder / (f"{plan['tone_path'].stem}-{label}-{datetime.now():%Y%m%d-%H%M%S}-"
                         f"{uuid.uuid4().hex[:12]}.mp3")
    incoming = stage_bytes(recovery, sample.read_bytes())
    try:
        publish_new(incoming, recovery)
    finally:
        cleanup_incoming(incoming)
    return recovery


def synthesize(args, plan, summary, film, env, target, project):
    # Fail closed before a potentially paid call, even when --no-ledger was requested.
    ledger = read_tone_ledger(plan["tones_md"], project)
    expected_tone = revision(check_destination(plan, project, ledger, args.no_ledger))
    character = plan["character"]
    previous = ledger.rows.get(character) if not args.no_ledger else None
    voice_spec, version = plan["voice_spec"], 1
    if previous:
        cells = previous[1]
        if voice_spec is None and cells[2] != PLACEHOLDER_SPEC:
            voice_spec = cells[2]
        found = re.match(r"v([0-9]{1,12})\b", cells[4])
        if found:
            version = int(found.group(1)) + 1
    relative_tone = Path("tones", plan["tone_path"].name).as_posix()
    staging = Path(tempfile.mkdtemp(prefix="ark-film-voice-"))
    sample, seconds, keep_staging = None, None, False
    try:
        cli_warning, result = None, {}
        try:
            result = film.run_cli(target, build_argv(plan, staging, False), env)
        except film.CliFailure as exc:
            # A locally saved MP3 can survive a late CLI failure; keep the warning for the user.
            cli_warning = str(exc)
        except KeyboardInterrupt:
            keep_staging = True
            raise VoiceError(f"synthesis was interrupted; inspect {staging} for saved audio before retrying") from None
        if not isinstance(result, dict):
            result = {}
        try:
            sample = locate_sample(result, staging)
        except (OSError, ValueError, RuntimeError) as exc:
            keep_staging = True
            raise VoiceError(f"could not locate the saved sample ({exc}); inspect staging {staging}. "
                             "Recover any saved audio locally before considering another synthesis.") from exc
        if sample is None:
            raise VoiceError(cli_warning or "arkcli reported success but saved no audio file")
        data = sample.read_bytes()
        seconds = mp3_data_duration_seconds(data)
        if seconds is None:
            raise VoiceError("the saved file is not a parsable MP3, so it was not bound to the character"
                             + (f"; arkcli said: {cli_warning}" if cli_warning else ""))
        fingerprint = hashlib.sha256(data).hexdigest()
        note = (f"v{version} · arkcli TTS {plan['model']} · {datetime.now():%Y-%m-%d} · {seconds:g}s · "
                f"sha256={fingerprint} · 待试听" + (f" · {args.note}" if args.note else ""))
        row = tones_row(character if not args.no_ledger or character not in ledger.rows else "<角色及状态>",
                        plan["speaker"], voice_spec, relative_tone, note)
        backups = install_binding(args, plan, row, data, ledger, expected_tone, film, project)
    except (Exception, KeyboardInterrupt) as exc:
        if sample is None:
            raise
        try:
            recovery = keep_recovery(sample, plan, project, unverified=seconds is None)
        except (Exception, KeyboardInterrupt) as copy_error:
            keep_staging = True
            recovery = f"{sample} (staging retained; could not copy to back/tones: {copy_error})"
        advice = ("Inspect the saved audio; do not bind it unless verified." if seconds is None
                  else "Recover this MP3 locally, then manually enroll and audition it; no new synthesis is needed.")
        raise VoiceError(f"{exc}. Saved audio for recovery: {recovery}. {advice}") from exc
    finally:
        if not keep_staging:
            shutil.rmtree(staging, ignore_errors=True)

    warning = duration_warning(seconds)
    if warning:
        print("WARNING: " + warning, file=sys.stderr)
    if cli_warning:
        print("WARNING: arkcli reported a problem although a complete audio file was saved: " + cli_warning, file=sys.stderr)
    summary.update(mode="confirm", tone_path=str(plan["tone_path"]), bytes=len(data), sha256=fingerprint,
                   duration_s=seconds, duration_ok=warning is None, version=f"v{version}",
                   tones_md_updated=not args.no_ledger, tones_md=str(plan["tones_md"]), tones_row=row,
                   backups=[str(item) for item in backups if item], cli_warning=cli_warning,
                   log_id=result.get("log_id"), usage=result.get("usage"))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.no_ledger:
        print(f"已保存 {relative_tone}（{seconds:g}s），未登记，原绑定不变。请先在 tones.md 手工登记（可参考 tones_row；"
              "同角色的变体使用独立角色状态名），保留 sha256；用户试听通过后再改为“已确认”并用于分镜。")
    else:
        print(f"已保存 {relative_tone}（{seconds:g}s）。请试听；确认后在 tones.md 把“待试听”改为“已确认”，"
              f"保留 sha256，分镜请求 JSON 用 @{relative_tone} 引用。")
    return 0


def main(argv=None):
    film = load_runner()
    film.configure_streams()  # UTF-8 when captured through a pipe, so Chinese paths and rows stay readable
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--character", required=True, help="character name as used in the storyboard and tones.md")
    parser.add_argument("--speaker", help="official voice ID for this character; required for --dry-run and --confirm")
    text = parser.add_mutually_exclusive_group(required=True)
    text.add_argument("--text", help="sample text: a short line spoken in the character's own voice")
    text.add_argument("--text-file", type=Path, help="UTF-8 file holding the sample text")
    parser.add_argument("--voice-spec", help="stable voice description used verbatim in prompts (kept from tones.md when omitted)")
    parser.add_argument("--out-name", help="file stem of the sample when it differs from the character name, e.g. 林云舟-激动")
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--profile", help="arkcli profile used for this call only; the recorded tts choice already belongs to the profile it was verified on, which is applied automatically and cannot be overridden")
    parser.add_argument("--model", help="TTS model; defaults to the tts choice recorded in settings/models.json and must be one of them")
    parser.add_argument("--speech-rate", type=int, help="-50..100")
    parser.add_argument("--loudness-rate", type=int, help="-50..100")
    parser.add_argument("--emotion")
    parser.add_argument("--additions", help="JSON object forwarded as extra TTS parameters")
    parser.add_argument("--sample-rate", default="24000")
    parser.add_argument("--dry-run", action="store_true", help="arkcli client preview: zero network, nothing written")
    parser.add_argument("--confirm", action="store_true", help="authorize this specific synthesis and the tones.md update")
    parser.add_argument("--no-ledger", action="store_true", help="with --confirm: save to a new, unbound path for manual enrollment")
    parser.add_argument("--note", default="", help="extra text appended to the note; cannot set audition status or fingerprint")
    args = parser.parse_args(argv)
    if args.dry_run and args.confirm:
        parser.error("--dry-run is a client preview; it takes no --confirm")
    if args.no_ledger and not args.confirm:
        parser.error("--no-ledger applies to --confirm")
    if "|" in args.note:
        parser.error('--note cannot contain "|"')
    try:
        project = film.locate_project(args.project_root, Path.cwd(), None)
        plan = plan_from_args(args, project, film)
        summary = {
            "mode": "dry-run" if args.dry_run else ("confirm" if args.confirm else "offline-preview"),
            "character": plan["character"], "speaker_id": plan["speaker"], "model": plan["model"], "profile": plan["profile"],
            "text": plan["text"], "text_characters": len(plan["text"]), "estimated_seconds": plan["estimate_s"],
            "tone_path": str(plan["tone_path"]), "tones_md": str(plan["tones_md"]), "project_root": str(project),
        }
        advice = duration_warning(plan["estimate_s"])
        if advice and not args.confirm:
            print("WARNING (estimated from the text length, not measured): " + advice, file=sys.stderr)
        if not args.dry_run and not args.confirm:
            print("OFFLINE PREVIEW ONLY; no Ark CLI/API call made.")
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0
        if not args.speaker:
            raise VoiceError("--speaker is required: choose the voice from the official speaker list for this character")
        env, target = film.build_env(), film.resolve_cli()
        if args.dry_run:
            data = film.run_cli(target, build_argv(plan, Path(tempfile.gettempdir()), True), env)
            if not (isinstance(data, dict) and data.get("dry_run") is True):
                print("error: arkcli did not report a client preview; refusing to treat this output as one: "
                      + json.dumps(data, ensure_ascii=False)[:400], file=sys.stderr)
                return 1
            print("CLIENT PREVIEW via arkcli; network blocked by arkcli, nothing written.")
            print(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        return synthesize(args, plan, summary, film, env, target, project)
    except (VoiceError, OSError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
