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
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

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
    "`note` 记录来源、版本与试听状态（待试听 / 已确认），不拼入提示词。\n\n"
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
    stem = INVALID_NAME_PARTS.sub("", name).strip().strip(".")
    if not stem or len(stem) > 80:
        raise VoiceError(f"character name cannot be used as a file name: {name!r}")
    if any(part.upper() in WINDOWS_RESERVED for part in stem.split(".")):
        raise VoiceError(f"character name resolves to a reserved file name: {name!r}")
    return stem


def mp3_duration_seconds(path):
    """Best-effort duration read from the MP3 frame headers; None when the stream cannot be parsed."""
    data = Path(path).read_bytes()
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
        if following + 4 <= end and frame(following) is None:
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
    if any("|" in value for value in (text, args.character, args.voice_spec or "", args.out_name or "") if value):
        raise VoiceError('the text, the character name and voice_spec cannot contain "|" (tones.md is a Markdown table)')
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


def split_row(line):
    if not line.startswith("|"):
        return None
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def read_tones_row(tones_md, character):
    """Return the character's existing table cells in tones.md, or None."""
    if not Path(tones_md).is_file():
        return None
    lines = Path(tones_md).read_bytes().decode("utf-8").split("\n")
    header = next((index for index, line in enumerate(lines) if line.startswith("|") and split_row(line)[:2] == ["character", "speaker_id"]), None)
    if header is None:
        raise VoiceError(f"{tones_md} exists but has no tones table (header line: {TONES_HEADER})")
    index = header + 2
    while index < len(lines) and lines[index].startswith("|"):
        cells = split_row(lines[index])
        if cells and cells[0] == character:
            return cells
        index += 1
    return None


def tones_row(character, speaker, voice_spec, tone_path, note):
    spec = voice_spec or PLACEHOLDER_SPEC
    return f"| {character} | `{speaker}` | {spec} | `{tone_path}` | {note} |"


def write_tones_row(tones_md, character, row, film, project):
    """Insert or replace the character's row; the previous tones.md is backed up before the write."""
    tones_md = Path(tones_md)
    if tones_md.is_file():
        raw = tones_md.read_bytes()
        lines = raw.decode("utf-8").split("\n")
        header = next((index for index, line in enumerate(lines) if line.startswith("|") and split_row(line)[:2] == ["character", "speaker_id"]), None)
        if header is None:
            raise VoiceError(f"{tones_md} exists but has no tones table (header line: {TONES_HEADER})")
        index, table_end, replaced = header + 2, header + 2, False
        while index < len(lines) and lines[index].startswith("|"):
            cells = split_row(lines[index])
            if cells and cells[0] == character:
                lines[index] = row
                replaced = True
            index += 1
            table_end = index
        if not replaced:
            lines.insert(table_end, row)
        content = "\n".join(lines)
    else:
        raw, content = None, TONES_TEMPLATE + row + "\n"
    backup = film.backup_existing(tones_md, project)
    tones_md.parent.mkdir(parents=True, exist_ok=True)
    film.atomic_write(tones_md, content, expected_bytes=raw)
    return backup


def locate_sample(result, staging):
    """The audio file arkcli saved for this call: its reported local_path, else the newest audio file in staging."""
    candidates = []
    reported = result.get("local_path") if isinstance(result, dict) else None
    if isinstance(reported, str) and reported:
        path = Path(reported)
        if not path.is_absolute():
            path = Path(staging) / path
        try:
            path.resolve().relative_to(Path(staging).resolve())
            inside = path.is_file()
        except ValueError:
            inside = False
        if inside:
            candidates.append(path)
    if not candidates:
        audio = sorted((item for item in Path(staging).rglob("*") if item.is_file() and item.suffix.lower() == ".mp3"),
                       key=lambda item: item.stat().st_mtime)
        candidates += audio[-1:]
    return candidates[0] if candidates and candidates[0].stat().st_size > 0 else None


def synthesize(args, plan, summary, film, env, target, project):
    staging = Path(tempfile.mkdtemp(prefix="ark-film-voice-"))
    try:
        cli_warning, result = None, {}
        try:
            result = film.run_cli(target, build_argv(plan, staging, False), env)
        except film.CliFailure as exc:
            # arkcli saves no partial audio, so a complete MP3 in the private staging folder still means
            # the synthesis finished; the CLI message is kept and reported instead of being discarded.
            cli_warning = str(exc)
        if not isinstance(result, dict):
            result = {}
        sample = locate_sample(result, staging)
        if sample is None:
            raise VoiceError(cli_warning or "arkcli reported success but saved no audio file")
        seconds = mp3_duration_seconds(sample)
        if seconds is None:
            keep_unverified(sample, plan, project)
            raise VoiceError("the saved file is not a parsable MP3, so it was not bound to the character"
                             + (f"; arkcli said: {cli_warning}" if cli_warning else ""))
        previous = read_tones_row(plan["tones_md"], plan["character"])
        voice_spec = plan["voice_spec"]
        if voice_spec is None and previous and len(previous) > 2 and previous[2] != PLACEHOLDER_SPEC:
            voice_spec = previous[2]
        version = 1
        if previous and len(previous) > 4:
            found = re.search(r"\bv(\d+)\b", previous[4])
            version = int(found.group(1)) + 1 if found else version
        relative_tone = Path("tones") / (plan["tone_path"].name)
        note = (f"v{version} · arkcli TTS {plan['model']} · {datetime.now():%Y-%m-%d} · {seconds:g}s · 待试听"
                + (f" · {args.note}" if args.note else ""))
        row = tones_row(plan["character"], plan["speaker"], voice_spec, relative_tone.as_posix(), note)
        plan["tone_path"].parent.mkdir(parents=True, exist_ok=True)
        old_tone_backup = film.backup_existing(plan["tone_path"], project)
        backups = [old_tone_backup]
        incoming = plan["tone_path"].with_name(plan["tone_path"].name + ".tmp-" + uuid.uuid4().hex)
        try:
            shutil.move(str(sample), str(incoming))
            os.replace(str(incoming), str(plan["tone_path"]))
        except OSError as exc:
            raise VoiceError(f"could not install voice sample at {plan['tone_path']}: {exc}") from exc
        finally:
            incoming.unlink(missing_ok=True)
        if not args.no_ledger:
            try:
                backups.append(write_tones_row(plan["tones_md"], plan["character"], row, film, project))
            except Exception as exc:
                try:
                    if old_tone_backup is not None:
                        film.atomic_write_bytes(plan["tone_path"], old_tone_backup.read_bytes())
                        recovery = "restored the previous sample"
                    else:
                        plan["tone_path"].unlink(missing_ok=True)
                        recovery = "removed the new sample"
                except Exception as rollback_error:
                    hint = f" and backup {old_tone_backup}" if old_tone_backup is not None else ""
                    raise VoiceError(
                        f"could not update the tone ledger ({exc}) and sample rollback failed "
                        f"({rollback_error}). Inspect {plan['tone_path']}{hint}"
                    ) from exc
                raise VoiceError(f"could not update the tone ledger ({exc}). {recovery}") from exc
        warning = duration_warning(seconds)
        if warning:
            print("WARNING: " + warning, file=sys.stderr)
        if cli_warning:
            print("WARNING: arkcli reported a problem although a complete audio file was saved: " + cli_warning, file=sys.stderr)
        summary.update(mode="confirm", tone_path=str(plan["tone_path"]), bytes=plan["tone_path"].stat().st_size,
                       duration_s=seconds, duration_ok=warning is None, version=f"v{version}",
                       tones_md_updated=not args.no_ledger, tones_md=str(plan["tones_md"]), tones_row=row,
                       backups=[str(item) for item in backups if item], cli_warning=cli_warning,
                       log_id=result.get("log_id"), usage=result.get("usage"))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"已保存 {relative_tone.as_posix()}（{seconds:g}s）。请试听；确认后在 tones.md 把“待试听”改为“已确认”，"
              "分镜请求 JSON 用 @" + relative_tone.as_posix() + " 引用。")
        return 0
    finally:
        shutil.rmtree(str(staging), ignore_errors=True)


def keep_unverified(sample, plan, project):
    """A paid synthesis whose format cannot be read is kept for manual inspection instead of being deleted."""
    folder = Path(project) / "back" / "tones"
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(sample), str(folder / f"{plan['tone_path'].stem}-unverified-{datetime.now():%Y%m%d-%H%M%S}{sample.suffix}"))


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
    parser.add_argument("--no-ledger", action="store_true", help="with --confirm: save the sample but leave tones.md untouched")
    parser.add_argument("--note", default="", help="extra text appended to the tones.md note column")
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
