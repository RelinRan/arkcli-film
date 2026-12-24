#!/usr/bin/env python3
"""Forward native Ark image/video JSON bodies and keep generation ledgers in Markdown.

Modes (all need the request Markdown, a .md holding a ```json request block):
  (no flag)   offline preview: parse the request, report the route arkcli will take
  --dry-run   arkcli client preview: zero network, no ledger write
  --confirm   real generation (the caller must hold the user's authorization for it)
"""
import argparse
import base64
import contextlib
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

CREATE = {"image": "arkruntime.generate_images", "video": "arkruntime.create_content_generation_task"}
QUERY = "arkruntime.get_content_generation_task"
START_RE = re.compile(r"<!-- ARKCLI_GENERATION:([0-9a-f-]+):START -->")
STATE_START = "<!-- ARKCLI_EXECUTION_STATE:START -->"
STATE_END = "<!-- ARKCLI_EXECUTION_STATE:END -->"
# Ledger statuses after which a record no longer blocks new paid requests.
REMOTE_VIDEO_TERMINAL = ("failed", "cancelled", "expired")
TERMINAL_STATUSES = ("completed", "partial", *REMOTE_VIDEO_TERMINAL, "not_submitted", "abandoned")
PROJECT_SOURCE_DIRS = ("assets", "screenplay", "storyboard", "novel", "reference")  # any one of these marks the project root
MEDIA_TYPES = ("image_url", "video_url", "audio_url")
GEN_IMAGE_FLAGS = {
    "size": "--size",
    "output_format": "--output-format",
    "response_format": "--response-format",
    "seed": "--seed",
    "guidance_scale": "--guidance-scale",
    "watermark": "--watermark",
}
SAFE_VIDEO_EXTENSIONS = ("mp4", "mov")
# arkcli +gen routes each --input file by its extension (image/video/audio channel) and silently
# drops files it does not recognise, so a local file must match the content item that references it.
GEN_INPUT_EXTENSIONS = {
    "image_url": ("png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff", "heic", "heif"),
    "video_url": ("mp4", "mov"),
    "audio_url": ("mp3", "wav"),
}
# The user's model choices, written by ark_film_models.py select and read by every execution path.
MODEL_SELECTION_FILE = Path("settings") / "models.json"
CLI_TIMEOUT_SECONDS = 900  # a hung arkcli must not block the caller forever
# Records section of an image/video Markdown. Projects made earlier named it "## Ark 生成记录"; both are read,
# and the executor writes the current name.
LEDGER_HEADING = "## 生成记录"
LEDGER_HEADING_RE = re.compile(r"(?im)^##[ \t]+(?:Ark[ \t]+)?(?:生成记录|Generation Records)[ \t]*\r?$")
RECORD_COLUMNS = ("时间", "请求", "响应", "状态")
# What an empty records section shows until the first generation.
PLACEHOLDER_WORDS = ("尚无生成记录。", "尚无生成记录", "No generation records yet.")
# Lines the executor puts around the rows of the records table, and how many lines around the rows are looked at
# when that frame is found. A person's own table never carries the executor's header, so it is never taken for it.
FRAME_HEADER = "<thead><tr>" + "".join("<th>" + name + "</th>" for name in RECORD_COLUMNS) + "</tr></thead>"
FRAME_TAGS = ("<table>", "<thead>", "</thead>", "<tbody>", "</tbody>", "</table>", "<tr><th>")
FRAME_SCAN = 200
HEADING_LINE = re.compile(r"#{1,6}\s")
# What the 状态 cell shows as JSON. The complete record (route, CLI arguments, uploaded files, paths) travels in
# the row's machine-data comment, which recovery and duplicate protection read.
VISIBLE_STATE = ("record_id", "request_sha256", "task_id", "status", "updated_at", "error", "saved_files",
                 "saved_file_sha256", "image_failed_indices")
ASSET_RECORDS_START = "<!-- ARKCLI_ASSET_RECORDS:START -->"
ASSET_RECORDS_END = "<!-- ARKCLI_ASSET_RECORDS:END -->"
ASSET_SOURCE = re.compile(r"`([^`\n]+\.md)`\s*/\s*\[([^\]\n]+)\]")  # `assets/character.md` / [C01]
ASSET_RECORD_SKELETON = re.compile(
    r"(?m)^\|[ \t]*时间[ \t]*\|[ \t]*请求[ \t]*\|[ \t]*响应[ \t]*\|[ \t]*状态[ \t]*\|[ \t]*\r?\n"
    r"[ \t]*\|[ \t]*:?-{3,}:?[ \t]*\|[ \t]*:?-{3,}:?[ \t]*\|[ \t]*:?-{3,}:?[ \t]*\|[ \t]*:?-{3,}:?[ \t]*\|[ \t]*\r?\n"
    r"[ \t]*\|[ \t]*—[ \t]*\|[ \t]*尚无生成记录[ \t]*\|[ \t]*—[ \t]*\|[ \t]*—[ \t]*\|[ \t]*(?:\r?\n|\Z)")


class NotSubmitted(RuntimeError):
    """The request provably never reached Ark: local check, start failure or client-side rejection."""


class ModelNotSelected(NotSubmitted):
    """The request's model is not one the user selected from Ark's supported, activated models."""


class CliFailure(RuntimeError):
    """arkcli failed in a way that does not prove whether the request was created."""

    def __init__(self, message, returncode=None, error_type=None, not_submitted=False):
        super().__init__(message)
        self.returncode = returncode
        self.error_type = error_type
        self.not_submitted = not_submitted


def json_hash(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def file_sha256(path):
    """Fingerprint a specific local media revision without loading it all into memory."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


REQUEST_HEADING = re.compile(r"^##[ \t]+(?:请求 JSON|Request JSON)[ \t]*$", re.I)
SECTION_BOUNDARY = re.compile(r"^#{1,2}[ \t]+")
FENCE_LINE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})([^\n]*)$")


def current_request_blocks(text):
    """Find the sole current section, ignoring headings inside examples and the ledger."""
    sections, blocks, fence = [], None, None
    for line in text.splitlines():
        if fence:
            char, width, capture, content = fence
            if re.fullmatch(r"[ \t]{0,3}" + re.escape(char) + r"{" + str(width) + r",}[ \t]*", line):
                if capture:
                    blocks.append("\n".join(content))
                fence = None
            elif capture:
                content.append(line)
            continue
        match = FENCE_LINE.match(line)
        if match:
            marker, language = match.groups()
            fence = marker[0], len(marker), blocks is not None and language.strip().lower() == "json", []
        elif LEDGER_HEADING_RE.fullmatch(line):
            break
        elif REQUEST_HEADING.fullmatch(line):
            blocks = []
            sections.append(blocks)
        elif SECTION_BOUNDARY.match(line):
            blocks = None
    if len(sections) != 1 or len(sections[0]) != 1 or (fence and fence[2]):
        raise ValueError("keep exactly one fenced json block in one current ## 请求 JSON section")
    return sections[0][0]


def body_kind(body):
    """Guess the request kind from its native shape: video tasks carry content[], images carry prompt."""
    if not isinstance(body.get("model"), str):
        return None
    if isinstance(body.get("content"), list):
        return "video"
    if isinstance(body.get("prompt"), str) and "content" not in body:
        return "image"
    return None


def unique_json_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON field: {key}")
        value[key] = item
    return value


def request_from_markdown(path, kind=None, *, text=None):
    """Parse only the current request. Never substitute another block on failure."""
    if text is None:
        text = Path(path).read_text(encoding="utf-8-sig")
    body = json.loads(current_request_blocks(text), object_pairs_hook=unique_json_object)
    if not isinstance(body, dict):
        raise ValueError("the current request JSON must be an object")
    if kind is not None and body_kind(body) != kind:
        raise ValueError(f"the current request JSON does not match --kind {kind}")
    return body


def load_request_body(request_path, embedded_body):
    """Return the request body, preferring a body embedded in a Markdown record."""
    if embedded_body is not None:
        return embedded_body
    return json.loads(Path(request_path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_json_object)


WATERMARK_WARNING = (
    'watermark is not explicitly false; this project disables watermarks: set '
    '"watermark": false in the request JSON (the Ark image API defaults to true)'
)


def watermark_warning(body):
    """Return a warning when a request does not explicitly disable watermarking."""
    if isinstance(body, dict) and body.get("watermark") is not False:
        return WATERMARK_WARNING
    return None


def now():
    return datetime.now(timezone.utc).isoformat()


def process_is_alive(pid):
    """Whether a process ID currently exists, using the platform API when available."""
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if handle:
            kernel32.CloseHandle(handle)
            return True
        return ctypes.get_last_error() != 87
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True


def remove_dead_path_lock(lock):
    """Only reclaim a lock with a known dead owner, never a replacement lock."""
    try:
        with lock.open("rb") as stream:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                # Serialize competing stale-lock removers on the old inode.
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            pid = int(stream.read().split(None, 1)[0])
            if pid <= 0 or process_is_alive(pid):
                return False
            if os.name != "nt":
                if not os.path.samestat(os.fstat(stream.fileno()), lock.stat()):
                    return False
                lock.unlink()
                return True
        lock.unlink()
        return True
    except (ValueError, IndexError, OSError, OverflowError):
        return False


@contextlib.contextmanager
def path_write_lock(path, *, wait_seconds=0):
    """One cooperative lock per Markdown, including the original generation lock."""
    path = Path(path)
    lock = path.with_name(path.name + ".arkcli.lock")
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError as exc:
            if remove_dead_path_lock(lock):
                continue
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Concurrent write in progress; left the file untouched: {path}") from exc
            time.sleep(0.05)
    try:
        owner = f"{os.getpid()} {now()}".encode("utf-8")
        if os.write(fd, owner) != len(owner):
            raise OSError(f"Incomplete lock metadata: {lock}")
        yield
    finally:
        os.close(fd)
        lock.unlink(missing_ok=True)


def atomic_write(path, content, expected_bytes=None, lock_held=False):
    path = Path(path)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temp.open("w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        # Keep the byte check and replacement in the same critical section.
        with contextlib.nullcontext() if lock_held else path_write_lock(path):
            if expected_bytes is not None and path.read_bytes() != expected_bytes:
                raise RuntimeError(f"Concurrent edit detected; left the Markdown untouched: {path}")
            os.replace(str(temp), str(path))
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass


def backup_existing(path, project):
    """Copy a file into <project>/back/ before it is replaced; an older backup is never overwritten."""
    if not path.is_file():
        return None
    root = Path(project)
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        relative = Path(path.name)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = root / "back" / relative.parent / f"{relative.stem}-{stamp}{relative.suffix}"
    suffix = 1
    while backup.exists():
        backup = backup.with_name(f"{relative.stem}-{stamp}-{suffix}{relative.suffix}")
        suffix += 1
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(path), str(backup))
    return backup


def atomic_write_bytes(path, content, project=None):
    """Write bytes atomically; when `project` is given, an existing file is first copied to back/."""
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = backup_existing(path, project) if project is not None else None
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temp.open("wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(temp), str(path))
    finally:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
    return backup


def note_backup(entry, backup):
    if backup is not None:
        entry.setdefault("backups", []).append(str(backup))


def uses_crlf(data):
    """Whether most line endings of a file are CRLF. Such a file is written back with CRLF on every line."""
    return data.count(b"\r\n") * 2 > data.count(b"\n")


def record_notes(body):
    """Remove only the template placeholder, preserving adjacent tables and notes verbatim."""
    body = ASSET_RECORD_SKELETON.sub("", body, count=1)
    return "\n".join(line for line in body.splitlines() if line.strip() not in PLACEHOLDER_WORDS).strip("\n")


def local_time(value):
    """A stored ISO timestamp as this machine's wall-clock time, or None when it cannot be read."""
    try:
        return datetime.fromisoformat(str(value)).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def json_details(label, value):
    """JSON shown as JSON inside a table cell.

    A Markdown pipe row cannot hold line breaks, so records are written as a real HTML table. The
    JSON is folded behind its label so that every execution stays one compact row of the list.
    """
    if value is None:
        return ""
    # In element text only &, < and > need escaping; quotes stay literal so the raw file still reads as JSON.
    shown = html.escape(json.dumps(value, ensure_ascii=False, indent=2), quote=False)
    return "<details><summary>" + label + "</summary><pre>" + shown + "</pre></details>"


def record_row(entry):
    """One execution as one row: 时间 | 请求 | 响应 | 状态."""
    created, updated = local_time(entry.get("created_at")), local_time(entry.get("updated_at"))
    when = [created or html.escape(str(entry.get("created_at") or "时间未记录"), quote=False)]
    number = str(entry.get("generation_number") or "")
    when.append("第 " + number + " 次生成" if number.isdigit() else "早期记录")
    if updated and updated != created:
        when.append("更新 " + updated)
    request, response = entry.get("request"), entry.get("response")
    settled = entry.get("status") in TERMINAL_STATUSES + ("download_failed",)
    state = [html.escape(str(entry.get("status") or "未知"), quote=False)]
    if entry.get("error"):
        error = str(entry["error"]).replace("\r\n", "\n").replace("\r", "\n")
        state.append(html.escape(error, quote=False).replace("\n", "<br>"))
    state.append(json_details("查看状态 JSON", {key: entry.get(key) for key in VISIBLE_STATE if entry.get(key) is not None}))
    return ("<tr><td>" + "<br>".join(when) + "</td>"
            "<td>" + (json_details("查看请求 JSON", request) or "无请求") + "</td>"
            "<td>" + (json_details("查看响应 JSON", response) or ("无响应" if settled else "待生成")) + "</td>"
            "<td>" + "<br>".join(state) + "</td></tr>")


def record_table(rows):
    """The horizontal records table: one header, one row per execution."""
    head = "<thead><tr>" + "".join("<th>" + name + "</th>" for name in RECORD_COLUMNS) + "</tr></thead>"
    return "<table>\n" + head + "\n<tbody>\n" + "\n".join(rows) + "\n</tbody>\n</table>"


def asset_records_block(entries):
    """Records of one image as copied into its asset entry; the machine data stays with the image Markdown."""
    return ASSET_RECORDS_START + "\n" + record_table([record_row(entry) for entry in entries]) + "\n" + ASSET_RECORDS_END


def frame_notes(fragment):
    """Lines a person wrote into a stretch of the records table; the table's own frame does not count."""
    return [line.strip() for line in fragment.splitlines() if line.strip() and not line.strip().startswith(FRAME_TAGS)]


def opening_frame(head):
    """(start, notes): where the table frame in front of the first record begins, and the lines a person wrote inside it.

    `start == len(head)` when the records are not in such a frame; the older layout gave every record a table of its own.
    Only the nearest <table> is considered and it has to carry the executor's own header, so a table of the user's
    further up in the file is never taken for the frame. Line endings and blank lines do not matter.
    """
    lines = head.splitlines(keepends=True)
    table = len(lines) - 1
    while table >= 0 and lines[table].strip() != "<table>":
        table -= 1
    inside = [line.strip() for line in lines[table + 1:]] if table >= 0 else []
    if len(inside) > FRAME_SCAN or FRAME_HEADER not in inside or "<tbody>" not in inside:
        return len(head), []
    return sum(len(line) for line in lines[:table]), [line for line in inside if line and not line.startswith(FRAME_TAGS)]


def closing_frame(tail):
    """(end, notes): where the table frame after the last record ends, and the lines a person wrote inside it."""
    notes, closed, end = [], [], 0
    for line in tail.splitlines(keepends=True)[:FRAME_SCAN]:
        end += len(line)
        stripped = line.strip()
        if stripped == "</table>":
            return (end, notes) if "</tbody>" in closed else (0, [])
        if HEADING_LINE.match(stripped):
            break  # the next section has begun; nothing in it belongs to the frame
        closed.append(stripped)
        if stripped and not stripped.startswith(FRAME_TAGS):
            notes.append(stripped)
    return 0, []


class MarkdownLedger:
    def __init__(self, path):
        self.path = path
        self._lock = None
        self.text = ""
        self.raw = b""
        self.crlf = False
        self.entries = {}

    def __enter__(self):
        lock = path_write_lock(self.path)
        lock.__enter__()
        self._lock = lock
        try:
            self._read()
            self._parse()
            self._migrate_legacy_state()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def _read(self):
        """Load the file as it is on disk. `self.text` always uses LF; `self.crlf` is the line ending the file itself uses."""
        self.raw = self.path.read_bytes()
        self.text = self.raw.decode("utf-8").replace("\r\n", "\n")
        self.crlf = uses_crlf(self.raw)

    def _as_written(self, text):
        """Text for the disk: a file that uses CRLF keeps CRLF on every line, the records table included."""
        return text.replace("\n", "\r\n") if self.crlf else text

    def _migrate_legacy_state(self):
        starts, ends = self.text.count(STATE_START), self.text.count(STATE_END)
        if starts != ends or starts > 1:
            raise RuntimeError(f"Duplicate or unbalanced legacy execution-state markers in {self.path}")
        if not starts:
            return
        match = re.search(re.escape(STATE_START) + r"\s*```json\s*(.*?)\s*```\s*" + re.escape(STATE_END), self.text, re.S)
        if not match:
            raise RuntimeError(f"Malformed legacy execution-state block in {self.path}")
        try:
            old = json.loads(match.group(1))
        except Exception as exc:
            raise RuntimeError(f"Invalid legacy execution-state JSON: {exc}")
        if not isinstance(old, dict):
            raise RuntimeError("Legacy execution-state JSON must be an object")
        legacy_id = str(uuid.uuid5(uuid.NAMESPACE_URL, str(self.path.resolve()) + str(old.get("request_sha256", "legacy"))))
        if legacy_id not in self.entries:
            entry = {
                "record_id": legacy_id,
                "generation_number": "legacy",
                "created_at": old.get("timestamp_utc", now()),
                "kind": old.get("kind", "unknown"),
                "request_sha256": old.get("request_sha256"),
                "task_id": old.get("task_id"),
                "request": {"legacy_note": "Request body was not present in the old execution-state block."},
                "response": {"legacy_note": "Response body was not present in the old execution-state block."},
                "status": old.get("status", "legacy_unknown"),
                "legacy": True,
            }
        else:
            entry = self.entries[legacy_id]["entry"]
        # Remove only the machine block. The heading and any human notes in
        # the surrounding section are user content and must remain untouched.
        expected = self.raw  # the bytes `self.text` was read from
        original_text, original_entries = self.text, self.entries
        self.text = self.text[:match.start()] + self.text[match.end():]
        try:
            self._parse()  # record offsets moved with the removed block
            if legacy_id in self.entries:
                written = self._as_written(self.text)
                atomic_write(self.path, written, expected_bytes=expected, lock_held=self._lock is not None)
                self.raw = written.encode("utf-8")
            else:
                self.save(entry, expected_bytes=expected)
        except Exception:
            self.text, self.entries = original_text, original_entries
            raise

    def __exit__(self, *exc):
        lock, self._lock = self._lock, None
        if lock is not None:
            lock.__exit__(*exc)

    def _parse(self):
        self.entries = {}
        starts = list(START_RE.finditer(self.text))
        all_markers = re.findall(r"<!-- ARKCLI_GENERATION:[^>]* -->", self.text)
        marker_re = re.compile(r"<!-- ARKCLI_GENERATION:([0-9a-f-]+):(START|END) -->")
        markers = list(marker_re.finditer(self.text))
        if len(all_markers) != len(markers):
            raise RuntimeError(f"Malformed generation markers in {self.path}")
        marker_stack = []
        end_markers = []
        for marker in markers:
            marker_id, edge = marker.groups()
            if edge == "START":
                marker_stack.append(marker_id)
            else:
                end_markers.append(marker_id)
                if not marker_stack or marker_stack.pop() != marker_id:
                    raise RuntimeError(f"Nested or mismatched generation markers in {self.path}")
        if marker_stack:
            raise RuntimeError(f"Unclosed generation markers in {self.path}")
        if len(starts) != len(end_markers):
            raise RuntimeError(f"Unbalanced generation record markers in {self.path}")
        seen = set()
        seen_tasks = {}
        for match in reversed(starts):
            entry_id = match.group(1)
            if entry_id in seen:
                raise RuntimeError(f"Duplicate generation record ID {entry_id} in {self.path}")
            seen.add(entry_id)
            end_tag = f"<!-- ARKCLI_GENERATION:{entry_id}:END -->"
            end = self.text.find(end_tag, match.end())
            if end < 0:
                raise RuntimeError(f"Unclosed generation record {entry_id} in {self.path}")
            data_markers = list(re.finditer(r"<!-- ARKCLI_DATA:[^>]* -->", self.text[match.end():end]))
            if len(data_markers) != 1:
                raise RuntimeError(f"Expected exactly one machine-data record for generation {entry_id}")
            raw_start = match.end() + data_markers[0].start()
            raw_end = self.text.find(" -->", raw_start, end) if raw_start >= 0 else -1
            if raw_start < 0 or raw_end < 0:
                raise RuntimeError(f"Missing machine data for generation record {entry_id}")
            payload = self.text[raw_start + len("<!-- ARKCLI_DATA:"):raw_end]
            try:
                packed = base64.b64decode(payload.encode("ascii"), altchars=b"-_", validate=True)
                entry = json.loads(packed.decode("utf-8"))
            except Exception as exc:
                raise RuntimeError(f"Corrupt machine data for generation record {entry_id}: {exc}")
            if not isinstance(entry, dict) or entry.get("record_id") != entry_id:
                raise RuntimeError(f"Generation record ID mismatch: {entry_id}")
            if not isinstance(entry.get("status"), str) or not isinstance(entry.get("request"), (dict, type(None))) or not isinstance(entry.get("response"), (dict, type(None))):
                raise RuntimeError(f"Invalid generation record fields: {entry_id}")
            saved_files = entry.get("saved_files", [])
            if not isinstance(saved_files, list) or any(not isinstance(path, str) for path in saved_files):
                raise RuntimeError(f"Invalid saved_files in generation record: {entry_id}")
            task_id = entry.get("task_id")
            if task_id is not None:
                if str(task_id) in seen_tasks:
                    raise RuntimeError(f"Duplicate task ID {task_id} in records {seen_tasks[str(task_id)]} and {entry_id}")
                seen_tasks[str(task_id)] = entry_id
            block_start = match.start()
            block_end = end + len(end_tag)
            self.entries[entry_id] = {"entry": entry, "start": block_start, "end": block_end}

    def _render(self, entry):
        """One execution as a table row, wrapped in the markers the parser reads."""
        record_id = entry["record_id"]
        payload = base64.urlsafe_b64encode(json.dumps(entry, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii")
        return (f"<!-- ARKCLI_GENERATION:{record_id}:START -->\n" + record_row(entry) + "\n"
                f"<!-- ARKCLI_DATA:{payload} -->\n"
                f"<!-- ARKCLI_GENERATION:{record_id}:END -->")

    def _with_records(self, entry):
        """The file text with `entry` saved and every generation drawn as one row of the single records table."""
        text = self.text
        records = [item["entry"] for item in sorted(self.entries.values(), key=lambda item: item["start"])]
        if any(item["record_id"] == entry["record_id"] for item in records):
            records = [entry if item["record_id"] == entry["record_id"] else item for item in records]
        else:
            records.append(entry)
        table = record_table([self._render(item) for item in records])
        heading = LEDGER_HEADING_RE.search(text)
        if not self.entries:
            if heading:
                following = re.search(r"(?m)^#{1,2}[ \t]", text[heading.end():])
                close = heading.end() + (following.start() if following else len(text) - heading.end())
                notes = record_notes(text[heading.end():close])  # the placeholder table gives way to the real rows
                head = text[:heading.start()] + LEDGER_HEADING + "\n\n" + (notes + "\n\n" if notes else "")
                tail = text[close:]
            else:
                head, tail = text.rstrip() + "\n\n" + LEDGER_HEADING + "\n\n", ""
            return head + table + (("\n\n" + tail.lstrip("\n")) if tail.strip() else "\n")
        spans = sorted((item["start"], item["end"]) for item in self.entries.values())
        # Rows written in this layout already share one <table>; records of the older vertical layout each
        # carried a table of their own. All of them are redrawn here. The frame is found by its lines, so other
        # line endings, blank lines or a note written inside it never leave half a table behind.
        start, above = opening_frame(text[:spans[0][0]])
        end, below = closing_frame(text[spans[-1][1]:])
        end += spans[-1][1]
        head, tail = text[:start], text[end:]
        if heading and heading[0] != LEDGER_HEADING:
            # The executor owns this section: older projects get the current heading with the current layout.
            if heading.start() >= end:
                offset = heading.start() - end
                tail = tail[:offset] + LEDGER_HEADING + tail[offset + len(heading[0]):]
            elif heading.end() <= start:
                head = head[:heading.start()] + LEDGER_HEADING + head[heading.end():]
        # Text a person wrote between records survives the redraw, after the table; the frame itself never counts.
        notes = [note for (_, previous_end), (item_start, _) in zip(spans, spans[1:]) for note in frame_notes(text[previous_end:item_start])]
        head = head.rstrip() + "\n\n" if head.strip() else ""
        if above:
            head += "\n\n".join(above) + "\n\n"
        tail = ("\n\n" + tail.lstrip("\n")) if tail.strip() else "\n"
        notes += below
        return head + table + (("\n\n" + "\n\n".join(notes)) if notes else "") + tail

    def save(self, entry, expected_bytes=None):
        """Persist `entry` and redraw the records table with one row per execution.

        The ledger holds an exclusive path lock from read through replace, preventing a concurrent
        executor from racing the comparison. The byte check catches edits visible before replacement.
        """
        entry["updated_at"] = now()
        if expected_bytes is None:
            self._read()
            expected_bytes = self.raw
            self._parse()
        updated = self._with_records(entry)
        written = self._as_written(updated)
        atomic_write(self.path, written, expected_bytes=expected_bytes, lock_held=self._lock is not None)
        self.text, self.raw = updated, written.encode("utf-8")
        self._parse()

    def find_task(self, task_id):
        for item in self.entries.values():
            entry = item["entry"]
            if str(entry.get("task_id")) == str(task_id):
                return entry
        return None

    def migrate_legacy_file(self, legacy_path):
        if not legacy_path.is_file():
            return
        try:
            old = json.loads(legacy_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Cannot parse legacy execution file {legacy_path}: {exc}")
        if not isinstance(old, dict) or not isinstance(old.get("status"), str):
            raise RuntimeError(f"Invalid legacy execution file: {legacy_path}")
        task_id = old.get("task_id")
        digest = old.get("request_sha256")
        existing = self.find_task(task_id) if task_id else None
        if not existing and digest:
            existing = next((item["entry"] for item in self.entries.values() if item["entry"].get("request_sha256") == digest), None)
        if existing:
            if existing.get("task_id") != task_id or existing.get("request_sha256") != digest or existing.get("status") != old.get("status"):
                raise RuntimeError(f"Conflicting legacy and Markdown generation records; resolve manually: {legacy_path}")
        else:
            legacy_id = str(uuid.uuid5(uuid.NAMESPACE_URL, str(legacy_path.resolve()) + str(digest or task_id or "legacy")))
            self.save({
                "record_id": legacy_id,
                "generation_number": "legacy",
                "created_at": old.get("timestamp_utc", now()),
                "kind": old.get("kind", "unknown"),
                "action": old.get("action"),
                "model": old.get("model"),
                "request_sha256": digest,
                "task_id": task_id,
                "request_file": old.get("request_file"),
                "request": {"legacy_note": "Full request was not stored in the legacy execution sidecar."},
                "response": {"legacy_record": old},
                "status": old["status"],
                "legacy": True,
            })
        legacy_path.unlink()

    def latest_active(self):
        # Any non-terminal record must be resolved before a new paid request.
        # In particular, a crash can leave a terminal Ark response persisted
        # before its media download; `succeeded` is therefore recoverable too.
        active = [item["entry"] for item in self.entries.values()
                  if item["entry"].get("status") not in TERMINAL_STATUSES]
        return max(active, key=lambda e: e.get("updated_at", "")) if active else None


def ledger_entries_in_order(ledger):
    """The records of a ledger as they appear in the file (oldest row first)."""
    return sorted(ledger.entries.values(), key=lambda item: item["start"])


def asset_entry_target(stem, sources):
    """(asset Markdown, asset ID) of the entry that owns an image, judged by the sources the image declares."""
    owners = [(path, key) for path, key in sources if stem == key or stem.startswith(key + "-")]
    return max(owners, key=lambda item: len(item[1])) if owners else None


def with_asset_records(text, key, block):
    """Put the executor's records table into asset entry `key`, after 媒体状态, leaving the rest of the file alone."""
    heading = re.search(r"^(#{1,6})\s+" + re.escape(key) + r"(?=\s|$)", text, re.M)
    if not heading:
        raise RuntimeError(f"asset entry {key} was not found")
    following = re.search(r"(?m)^#{1,%d}\s" % len(heading[1]), text[heading.end():])
    close = heading.end() + (following.start() if following else len(text) - heading.end())
    entry = text[heading.end():close]
    written = re.search(re.escape(ASSET_RECORDS_START) + r".*?" + re.escape(ASSET_RECORDS_END), entry, re.S)
    skeleton = ASSET_RECORD_SKELETON.search(entry)
    if written:  # an earlier copy: the table is replaced where it stands
        entry = entry[:written.start()] + block + entry[written.end():]
    elif skeleton:  # the empty table a director wrote from the template gives way to the real rows
        before, after = entry[:skeleton.start()], entry[skeleton.end():]
        if not before.rstrip().endswith(("生成记录：", "生成记录:")):
            before = before.rstrip() + "\n\n- 生成记录：\n\n"
        entry = before + block + ("\n\n" + after.lstrip("\n") if after.strip() else "\n")
    else:
        label = re.search(r"(?m)^-[ \t]*生成记录[：:][ \t]*\r?\n", entry)
        status = re.search(r"(?m)^-[ \t]*媒体状态[：:][^\n]*\r?\n?", entry)
        if label:  # the label survived, its table did not
            after = entry[label.end():]
            entry = entry[:label.end()] + "\n" + block + (after if after.startswith(("\n", "\r")) else "\n" + after)
        elif status:
            entry = entry[:status.end()] + "- 生成记录：\n\n" + block + "\n" + entry[status.end():]
        else:
            entry = entry.rstrip() + "\n\n- 生成记录：\n\n" + block + "\n"
    return text[:heading.end()] + entry + text[close:]


def declared_asset_owner(text, stem, root):
    """Resolve only the source entry selected as this image's owner."""
    header = LEDGER_HEADING_RE.split(text, maxsplit=1)[0]
    sources = [(Path(match[1].strip()), match[2].strip())
               for match in ASSET_SOURCE.finditer(header)]
    selected = asset_entry_target(stem, sources)
    if selected is None:
        return None
    source, key = selected
    resolved = source if source.is_absolute() else Path(root) / source
    return Path(resolved).resolve(), key


def image_records_for_asset(root, asset_path, asset_id, current_markdown, current_ledger):
    """Collect records from existing siblings that actually belong to this asset entry."""
    combined = {}
    current_path = Path(current_markdown).resolve()
    for item in ledger_entries_in_order(current_ledger):
        entry = item["entry"]
        if entry.get("kind") == "image":
            combined[entry["record_id"]] = entry
    ref_root = (Path(root) / "reference").resolve()
    if not ref_root.is_dir():
        return sorted(combined.values(), key=lambda entry: (str(entry.get("created_at") or ""), entry["record_id"]))
    ref_root.relative_to(Path(root).resolve())
    for candidate in ref_root.rglob("*.md"):
        candidate = candidate.resolve()
        try:
            candidate.relative_to(ref_root)
        except ValueError:
            continue
        if candidate == current_path:
            continue
        try:
            data = candidate.read_bytes()
        except OSError as exc:
            raise RuntimeError(f"cannot inspect reference Markdown; kept the asset copy unchanged: {candidate}") from exc
        try:
            text = data.decode("utf-8").replace("\r\n", "\n")
        except UnicodeError:
            # If the file even declares this asset, a partial mirror must not replace its rows.
            declaration_text = data.decode("utf-8", errors="ignore")
            if declared_asset_owner(declaration_text, candidate.stem, root) == (asset_path, asset_id):
                raise RuntimeError(f"matching image ledger is unreadable; kept the asset copy unchanged: {candidate}")
            continue
        owner = declared_asset_owner(text, candidate.stem, root)
        if owner != (asset_path, asset_id):
            continue
        try:
            other = MarkdownLedger(candidate)
            other.text, other.raw = text, data
            other._parse()
        except (RuntimeError, ValueError) as exc:
            raise RuntimeError(f"matching image ledger is unreadable; kept the asset copy unchanged: {candidate}") from exc
        for item in ledger_entries_in_order(other):
            entry = item["entry"]
            if entry.get("kind") == "image":
                combined.setdefault(entry["record_id"], entry)
    return sorted(combined.values(), key=lambda entry: (str(entry.get("created_at") or ""), entry["record_id"]))


def sync_asset_records(ledger, markdown, project):
    """Copy image records from all variants into their owning asset entry; returns that Markdown or None."""
    current_records = [item["entry"] for item in ledger_entries_in_order(ledger) if item["entry"].get("kind") == "image"]
    if not current_records:
        return None
    current = LEDGER_HEADING_RE.split(ledger.text, maxsplit=1)[0]
    declared = [(match[1].strip(), match[2].strip()) for match in ASSET_SOURCE.finditer(current)]
    target = asset_entry_target(Path(markdown).stem, declared)
    if target is None:
        return None  # key frames and other images that are not an asset have no entry to update
    source, key = target
    root = Path(next((item["project_root"] for item in reversed(current_records) if item.get("project_root")), project)).resolve()
    path = Path(source)
    path = (path if path.is_absolute() else root / path).resolve()
    if root not in path.parents:
        raise RuntimeError(f"asset source {source} is outside the project; only project files are written")
    with path_write_lock(path):
        records = image_records_for_asset(root, path, key, markdown, ledger)
        original = path.read_bytes()
        text = original.decode("utf-8")
        crlf = uses_crlf(original)
        updated = with_asset_records(text.replace("\r\n", "\n"), key, asset_records_block(records))
        if crlf:
            updated = updated.replace("\n", "\r\n")
        if updated != text:
            atomic_write(path, updated, expected_bytes=original, lock_held=True)
    return path


@contextlib.contextmanager
def asset_record_mirror(ledger, markdown, project):
    """When a run on an image Markdown ends, copy its records into the asset entry.

    The copy is a convenience view for the asset file: the image Markdown stays the
    record that recovery reads, so a failed copy is reported and never fails the generation.
    """
    try:
        yield
    finally:
        try:
            sync_asset_records(ledger, markdown, project)
        except Exception as exc:
            print(f"WARNING: generation records were not copied into the asset Markdown: {exc}", file=sys.stderr)


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def first_value(obj, key):
    for item in walk(obj):
        if key in item and item[key] is not None:
            return item[key]
    return None


def windows_real_executable(shim):
    """Return the platform executable an npm arkcli.cmd/.bat shim forwards to, or None."""
    folder = Path(shim).resolve().parent
    try:
        text = Path(shim).read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    # Shims reference their target as %dp0%\<relative path>.exe. The staged
    # update bootstrap is skipped: the binary it swaps in is the second match.
    for match in re.finditer(r'%dp0%\\?([^"%\r\n]+?\.exe)', text, re.I):
        candidate = folder / match.group(1).replace("\\", "/")
        if candidate.name.lower().startswith("arkcli") and candidate.is_file():
            return str(candidate)
    package_bin = folder / "node_modules" / "@volcengine" / "ark-cli" / "bin"
    if package_bin.is_dir():
        for candidate in sorted(package_bin.glob("arkcli-*.exe")):
            return str(candidate)
    return None


def resolve_cli():
    """Locate a directly runnable arkcli.

    On Windows a .cmd/.bat shim hands its arguments to cmd.exe, which drops the
    JSON double quotes and re-parses | < > & inside --params, so the real
    executable behind the shim is used instead. ARKCLI_FILM_CLI overrides the
    lookup with a path to the executable.
    """
    override = os.environ.get("ARKCLI_FILM_CLI")
    if override:
        found = shutil.which(override) or override
        if not Path(found).is_file():
            raise NotSubmitted(f"ARKCLI_FILM_CLI does not point to a file: {override}")
        if os.name == "nt" and Path(found).suffix.lower() in (".cmd", ".bat"):
            # The shim itself hands its arguments to cmd.exe, which drops JSON quotes.
            real = windows_real_executable(found)
            if not real:
                raise NotSubmitted(
                    f"ARKCLI_FILM_CLI points at the shim {found}, which cannot carry a JSON body safely on Windows. "
                    "Point it at the real arkcli-windows-*.exe (node_modules/@volcengine/ark-cli/bin/).")
            found = real
        return {"prefix": [found], "name": found, "mode": "exe"}
    if os.name != "nt":
        cli = shutil.which("arkcli") or shutil.which("arkcli.cmd")
        if not cli:
            raise NotSubmitted("arkcli was not found on PATH")
        return {"prefix": [cli], "name": cli, "mode": "exe"}
    exe = shutil.which("arkcli.exe")
    if exe:
        return {"prefix": [exe], "name": exe, "mode": "exe"}
    shim = shutil.which("arkcli.cmd") or shutil.which("arkcli.bat")
    real = windows_real_executable(shim) if shim else None
    if real:
        return {"prefix": [real], "name": real, "mode": "exe"}
    node = shutil.which("node")
    run_js = Path(shim).resolve().parent / "node_modules" / "@volcengine" / "ark-cli" / "scripts" / "run.js" if shim else None
    if node and run_js is not None and run_js.is_file():
        return {"prefix": [node, str(run_js)], "name": f"node {run_js}", "mode": "node"}
    if shim:
        raise NotSubmitted(
            "only the arkcli.cmd shim was found; it cannot carry a JSON body safely on Windows. Set "
            "ARKCLI_FILM_CLI to the real arkcli-windows-*.exe path (node_modules/@volcengine/ark-cli/bin/)."
        )
    raise NotSubmitted("arkcli was not found on PATH")


def command_line_limit(mode):
    """Largest command line this runner passes to CreateProcess/execve."""
    if os.name == "nt":
        return 32000  # CreateProcess caps lpCommandLine at 32,767 characters
    if sys.platform.startswith("linux"):
        return 131000  # MAX_ARG_STRLEN: 131,072 bytes per argument
    if sys.platform == "darwin":
        return 1000000
    return 64000


def command_line_length(line):
    return len(line) if os.name == "nt" else len(line.encode("utf-8"))


def build_env():
    """Process environment for arkcli: caller attribution per the arkcli-shared protocol."""
    env = os.environ.copy()
    caller = env.get("ARKCLI_CALLER_NAME") or ("claude-code" if env.get("CLAUDECODE") else "unknown_agent")
    env.update(ARKCLI_NO_UPDATE_NOTIFIER="1", ARKCLI_CALLER_TYPE="ai_agent",
               ARKCLI_CALLER_NAME=caller, ARKCLI_SKILL_NAME="arkcli-film")
    return env


def error_envelope(*streams):
    for stream in streams:
        try:
            data = json.loads(stream)
        except (TypeError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            return data["error"]
    return None


def proven_not_submitted(error_type, detail):
    """True only for failures that prove arkcli never created the request.

    validation / requires_confirmation are arkcli's own pre-flight gates; tos_not_activated is
    documented to fail before any upload, hence before any task creation. Anything else (transport,
    server, unknown) may hide a created task and must stay "unknown".
    """
    return error_type in ("validation", "requires_confirmation") or "tos_not_activated" in f"{error_type} {detail}"


def run_cli(target, argv, env):
    """Run arkcli once and return its parsed JSON stdout.

    NotSubmitted is raised only when the request provably was not created: the
    command line does not fit, the process could not start, or arkcli rejected
    the call with a client-side validation error. Every other failure raises
    CliFailure, because a transport or server error may hide a created task.
    """
    command = list(target["prefix"]) + list(argv)
    line = subprocess.list2cmdline(command)
    limit = command_line_limit(target["mode"])
    if command_line_length(line) > limit:
        raise NotSubmitted(
            f"request does not fit the arkcli command line ({command_line_length(line)} > {limit} characters). "
            "arkcli api takes --params only as a literal string, so inline base64 media cannot be submitted; "
            "reference media by local file path (@<project-relative path>) or HTTPS URL instead."
        )
    try:
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                              check=False, timeout=CLI_TIMEOUT_SECONDS)
    except OSError as exc:
        raise NotSubmitted(f"arkcli could not be started ({target['name']}): {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        # arkcli was stopped mid-call: whether the request reached Ark is unknown.
        raise CliFailure(f"arkcli did not finish within {CLI_TIMEOUT_SECONDS}s and was stopped: {exc}", error_type="timeout") from exc
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        data = None
    error = error_envelope(proc.stderr, proc.stdout)
    if proc.returncode:
        error_type = error.get("type") if error else None
        message = error.get("message") if error else None
        detail = message or (proc.stderr or proc.stdout).strip()[:600]
        proven = proven_not_submitted(error_type, detail)
        raise CliFailure(f"arkcli exit={proc.returncode}; type={error_type or 'unknown'}; {detail}",
                         returncode=proc.returncode, error_type=error_type, not_submitted=proven)
    if data is None:
        raise CliFailure(f"arkcli returned non-JSON output: stdout={proc.stdout[:400]}; stderr={proc.stderr[:400]}")
    if isinstance(data, dict) and data.get("ok") is False:
        if not isinstance(error, dict):
            error = data.get("error") if isinstance(data.get("error"), dict) else {}
        message = error.get("message") or json.dumps(data, ensure_ascii=False)[:400]
        raise CliFailure(f"arkcli reported an error: type={error.get('type')}; {message}",
                         error_type=error.get("type"), not_submitted=proven_not_submitted(error.get("type"), message))
    return data


def invoke(action, body, env, target=None, profile=None):
    """Call a registered raw action with a JSON body."""
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    argv = ["--profile", profile] if profile else []
    return run_cli(target or resolve_cli(), argv + ["api", action, "--params", raw, "--format", "json"], env)


def download(url, dest, project=None):
    if not isinstance(url, str) or not url.startswith("https://"):
        raise RuntimeError("refusing non-HTTPS or missing output URL")
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = response.read()
    return atomic_write_bytes(dest, payload, project)


def begin_outputs(entry):
    entry["saved_files"] = []
    entry["saved_file_sha256"] = {}


def remember_output(entry, path, backup=None):
    identity = file_sha256(path)
    entry["saved_files"].append(str(path))
    entry["saved_file_sha256"][str(path)] = identity
    note_backup(entry, backup)


def image_encoding(path):
    with Path(path).open("rb") as stream:
        prefix = stream.read(12)
    if prefix.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if prefix.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return "webp"
    raise RuntimeError("a returned image is not recognizable as PNG, JPEG or WebP")


def save_image_outputs(data, stem, folder, entry=None, project=None):
    outputs = first_value(data, "data")
    if entry is None:
        entry = {}
    begin_outputs(entry)
    entry["image_failed_indices"] = []
    if not isinstance(outputs, list):
        return []
    for index, obj in enumerate(outputs, 1):
        if not isinstance(obj, dict) or obj.get("error") is not None:
            entry["image_failed_indices"].append(index)
            continue
        raw, url = obj.get("b64_json"), obj.get("url")
        if not isinstance(raw, str) and not (isinstance(url, str) and url.startswith("https://")):
            entry["image_failed_indices"].append(index)
            continue
        staging = folder / (".ark-film-image-" + uuid.uuid4().hex)
        try:
            if isinstance(raw, str):
                atomic_write_bytes(staging, base64.b64decode(raw, validate=True))
            else:
                download(url, staging)
            ext = image_encoding(staging)
            # The response index, not the number saved, identifies a group member.
            dest = folder / (stem + ("." if index == 1 else f"-{index:02d}.") + ext)
            backup = backup_existing(dest, project) if project is not None else None
            os.replace(str(staging), str(dest))
            remember_output(entry, dest, backup)
        finally:
            staging.unlink(missing_ok=True)
    return entry["saved_files"]


def finish_image(entry, stem, folder, project):
    data = entry["response"]["submit_response"]
    try:
        saved = save_image_outputs(data, stem, folder, entry, project)
        outputs = first_value(data, "data")
        if not saved:
            if isinstance(outputs, list) and outputs and all(isinstance(obj, dict) and obj.get("error") for obj in outputs):
                entry.update(status="failed", error="Ark reported an error for every image in the result")
                return
            raise RuntimeError("no recognized image data[].url/b64_json returned")
    except Exception as exc:
        entry.update(status="download_failed", error=str(exc))
    else:
        failed = entry["image_failed_indices"]
        if failed:
            entry.update(status="partial", error=f"image response slots missing or failed: {', '.join(map(str, failed))}")
        else:
            entry["status"] = "completed"
            entry.pop("error", None)


def video_extension(entry, task_data):
    """Extension of the returned video: the URL suffix when known, else the requested format."""
    url = first_value(task_data, "video_url")
    suffix = Path(urlparse(str(url)).path).suffix.lower().lstrip(".") if isinstance(url, str) else ""
    if suffix in SAFE_VIDEO_EXTENSIONS:
        return suffix
    requested = str((entry.get("request") or {}).get("output_format") or "").lower().lstrip(".")
    return requested if requested in SAFE_VIDEO_EXTENSIONS else "mp4"


def publish_video_outputs(staged, entry, project):
    # Validate and back up all parts before changing any canonical output. If installation
    # fails mid-pair, restore what was replaced instead of pairing a new clip with an old tail.
    fingerprints = {str(dest): file_sha256(source) for source, dest in staged}
    backups = {dest: backup_existing(dest, project) for _, dest in staged}
    for backup in backups.values():
        note_backup(entry, backup)
    installed = []
    try:
        for source, dest in staged:
            os.replace(str(source), str(dest))
            installed.append(dest)
    except OSError as exc:
        rollback_errors = []
        for dest in reversed(installed):
            try:
                if backups[dest] is None:
                    dest.unlink(missing_ok=True)
                else:
                    atomic_write_bytes(dest, backups[dest].read_bytes())
            except OSError as rollback:
                rollback_errors.append(f"{dest}: {rollback}")
        if rollback_errors:
            raise RuntimeError(f"could not install video outputs ({exc}); inspect recorded backups: {rollback_errors}") from exc
        raise
    entry["saved_files"] = [str(dest) for _, dest in staged]
    entry["saved_file_sha256"] = fingerprints
    return entry["saved_files"]


def download_video_result(entry, task_data, project, request_path, kind):
    video_url = first_value(task_data, "video_url")
    tail_url = first_value(task_data, "last_frame_url")
    if not video_url:
        raise RuntimeError("Task succeeded but no video_url was returned.")
    needs_tail = entry.get("return_last_frame")
    if needs_tail and not tail_url:
        raise RuntimeError("Task succeeded but the requested last_frame_url was not returned.")
    if needs_tail:
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("Pillow is required to recover the requested last-frame PNG; install it and resume this task") from exc
    alternate = entry.get("recovery_dir")
    video_dir = Path(alternate or entry.get("output_dir") or project / "video")
    dest = video_dir / (request_path.stem + "." + video_extension(entry, task_data))
    reference_root = project / "reference"
    for legacy in ("参考图", "reference-images"):
        if not reference_root.exists() and (project / legacy).exists():
            reference_root = project / legacy
            break
    frames_dir = Path(alternate) if alternate else reference_root / "frames"
    png = frames_dir / (request_path.stem + "-L.png")
    token = uuid.uuid4().hex
    movie = video_dir / (".ark-film-" + token + dest.suffix)
    source_tail = frames_dir / (".ark-film-" + token + ".jpg")
    converted = frames_dir / (".ark-film-" + token + ".png")
    try:
        download(video_url, movie)
        staged = [(movie, dest)]
        if needs_tail:
            download(tail_url, source_tail)
            with Image.open(source_tail) as image:
                image.convert("RGB").save(converted, format="PNG")
            staged.append((converted, png))
        return publish_video_outputs(staged, entry, project)
    finally:
        for path in (movie, source_tail, converted):
            path.unlink(missing_ok=True)


def finish_video(entry, data, project, request_path):
    try:
        entry["saved_files"] = download_video_result(entry, data, project, request_path, "video")
    except Exception as exc:
        entry.update(status="download_failed", error=str(exc))
    else:
        entry["status"] = "completed"
        entry.pop("error", None)


def query_task(task_id, env, entry, ledger, project, request_path, profile=None):
    previous_response = entry.get("response")
    previous_response = previous_response if isinstance(previous_response, dict) else {}
    known = previous_response.get("task_query")
    succeeded = first_value(known, "status") == "succeeded"
    if succeeded:
        # A saved success response may still have working URLs. No query is needed if they work.
        finish_video(entry, known, project, request_path)
        if entry["status"] == "completed":
            ledger.save(entry)
            return entry
        # Persist success and the local failure before querying for a fresh set of URLs.
        ledger.save(entry)
    try:
        data = invoke(QUERY, {"id": task_id}, env, profile=profile or entry.get("profile"))
    except Exception as exc:
        if succeeded:
            entry["error"] += "; refreshing output URLs failed: " + str(exc)
        else:
            entry.update(status="unknown_or_running", error="Task query failed; safe to retry this query, not the generation: " + str(exc))
    else:
        status = first_value(data, "status")
        if succeeded and status != "succeeded":
            entry["error"] += f"; refresh returned {status!r}, prior success retained"
        else:
            entry["response"] = {"submit_response": previous_response.get("submit_response"), "task_query": data}
            entry.pop("error", None)
            if status == "succeeded":
                entry["status"] = status
                ledger.save(entry)  # persist Ark's terminal response before attempting downloads
                finish_video(entry, data, project, request_path)
            elif status in REMOTE_VIDEO_TERMINAL:
                entry.update(status=status, error="Ark task ended with status " + str(status))
            else:
                entry["status"] = "unknown_or_running"
    ledger.save(entry)
    return entry


def task_exit_code(status):
    if status == "completed":
        return 0
    if status in TERMINAL_STATUSES or status == "download_failed":
        return 1
    return 2


def outputs_exist(entry):
    """Do not infer ownership of a stable filepath from existence alone."""
    paths, identities = entry.get("saved_files"), entry.get("saved_file_sha256")
    if not isinstance(paths, list) or not paths or not isinstance(identities, dict):
        return False
    if entry.get("return_last_frame") and not any(str(path).endswith("-L.png") for path in paths):
        return False
    try:
        return all(identities.get(path) and file_sha256(path) == identities[path] for path in paths)
    except OSError:
        return False


def protect_recovery_destination(entry, ledger, project):
    """Recover an older or replaced result separately; never overwrite a newer deliverable."""
    records = [row["entry"] for row in ledger_entries_in_order(ledger)]
    index = next((i for i, row in enumerate(records) if row["record_id"] == entry["record_id"]), len(records))
    archive = any(not row.get("recovery_dir") and (row.get("saved_files") or row.get("status") in ("completed", "partial"))
                  for row in records[index + 1:])
    paths = entry.get("saved_files") or []
    known = entry.get("saved_file_sha256") or {}
    if entry.get("status") in ("completed", "partial") and not known:
        archive = True  # a legacy terminal record cannot prove that it owns the canonical path
    for name in paths:
        if Path(name).is_file() and (name not in known or file_sha256(name) != known[name]):
            archive = True
            break
    if archive and not entry.get("recovery_dir"):
        record_id = str(entry["record_id"])
        if not re.fullmatch(r"[0-9a-f-]+", record_id):
            raise RuntimeError("cannot archive this historical recovery: invalid generation record ID")
        entry["recovery_dir"] = str(project / "back" / "recovered" / record_id)


def detect_project_root(start):
    """Nearest ancestor (up to three levels up) holding a project source directory."""
    start = Path(start).resolve()
    for depth in range(4):
        candidate = start if depth == 0 else start.parents[depth - 1]
        if any((candidate / name).is_dir() for name in PROJECT_SOURCE_DIRS):
            return candidate
    return None


def locate_project(explicit, anchor, request_path):
    """Project root: --project-root, else the nearest ancestor holding a source directory, else the old guess."""
    if explicit:
        return explicit.resolve()
    detected = detect_project_root(anchor)
    if detected:
        return detected
    if request_path and request_path.parent.name.lower() in ("视频", "video"):
        return request_path.parent.parent
    return anchor


def classify_media_ref(url, project):
    """Sort a media source into 'local', 'remote' or 'asset' and resolve local paths.

    Local sources are `@<project-relative path>`, file:// URLs or plain paths.
    """
    if not isinstance(url, str) or not url.strip():
        raise NotSubmitted("every media url must be a non-empty string")
    value = url.strip()
    if value.lower().startswith(("data:", "asset://", "tos://")):
        return value.split(":", 1)[0], value
    if value.lower().startswith("file:"):
        uri = urlparse(value)
        if uri.netloc and uri.netloc.lower() != "localhost":
            raise NotSubmitted("file URI must refer to a local file inside the project")
        path_text = unquote(uri.path)
        path = Path(path_text.lstrip("/") if os.name == "nt" and len(path_text) > 2 and path_text[2] == ":" else path_text)
    elif "://" in value:
        return "remote", value
    else:
        path = Path(value[1:] if value.startswith("@") else value).expanduser()
    if not path.is_absolute():
        path = Path(project) / path
    try:
        path = path.resolve()
    except (OSError, RuntimeError) as exc:
        raise NotSubmitted(f"cannot resolve local media file: {path}") from exc
    root = Path(project).resolve()
    if path != root and root not in path.parents:
        raise NotSubmitted(f"local media file is outside the project: {path}")
    if not path.is_file():
        raise NotSubmitted(f"local media file not found: {path}")
    return "local", path


def model_selection_path(project):
    return Path(project) / MODEL_SELECTION_FILE


def selection_hint():
    return ("show `python scripts/ark_film_models.py list` to the user, then record their choice with "
            "`python scripts/ark_film_models.py select`")


def load_model_selection(project):
    """The recorded choices of settings/models.json, or None before the first select."""
    path = model_selection_path(project)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ModelNotSelected(f"model selection {path} cannot be read; fix it or run ark_film_models.py select again: {exc}") from exc
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ModelNotSelected(f"model selection {path} is not valid UTF-8 JSON; run ark_film_models.py select again: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("models"), dict):
        raise ModelNotSelected(f"model selection {path} has no models object; run ark_film_models.py select again")
    return data


def check_model_selection(project, kind, model, profile=None):
    """Refuse a model the user has not selected for `kind` (video, image or tts); return the profile it runs on.

    The choice is recorded per project from Ark's catalog and the account's activation state; without it
    nothing is planned, previewed or submitted, so no hardcoded or guessed default model reaches Ark.
    A choice is verified on one profile, so it runs there: that profile is applied even when the caller
    named none, and another explicit profile is refused instead of sending the request to another account.
    """
    selection = load_model_selection(project)
    if selection is None:
        raise ModelNotSelected(f"no {kind} model has been selected for this project ({model_selection_path(project)}); "
                               + selection_hint())
    entry = selection["models"].get(kind)
    allowed = entry.get("allowed") if isinstance(entry, dict) else None
    if not isinstance(allowed, list) or not allowed or not all(isinstance(item, str) and item for item in allowed):
        raise ModelNotSelected(f"no {kind} model has been selected for this project ({model_selection_path(project)}); "
                               + selection_hint())
    if model not in allowed:
        raise ModelNotSelected(
            f"model {model!r} is not among the {kind} models the user selected ({', '.join(allowed)}); " + selection_hint())
    choices = entry.get("choices") if isinstance(entry.get("choices"), dict) else {}
    chosen = choices.get(model) if isinstance(choices.get(model), dict) else {}
    recorded = chosen.get("profile") if isinstance(chosen.get("profile"), str) and chosen.get("profile") else None
    if profile and recorded and profile != recorded:
        raise ModelNotSelected(
            f"model {model!r} was selected on profile {recorded!r}, not {profile!r}: pass no --profile or --profile {recorded}, "
            "or run ark_film_models.py list and select again for the other profile")
    return recorded or profile


def selected_model_id(project, kind, call_id):
    selection = load_model_selection(project) or {}
    entry = selection.get("models", {}).get(kind, {})
    choices = entry.get("choices") if isinstance(entry, dict) else None
    choice = choices.get(call_id) if isinstance(choices, dict) else None
    exact = choice.get("resolved_model_id") if isinstance(choice, dict) else None
    if isinstance(exact, str) and exact:
        return exact
    if call_id.startswith("ep-"):
        raise NotSubmitted("the selected endpoint has no recorded model version; reselect it after checking Ark")
    return call_id


def check_image_size(body, model):
    # Checked output sizes, not input-reference sizes; only apply evidenced contracts.
    contracts = {
        "doubao-seedream-4-0": ({"1K", "2K", "4K"}, 4096 * 4096),
        "doubao-seedream-4-0-20260415": ({"1K", "2K", "4K"}, 4096 * 4096),
        "doubao-seedream-5-5": ({"1K", "1.5K", "2K"}, 2880 * 2880),
        "doubao-seedream-5-5-261028": ({"1K", "1.5K", "2K"}, 2880 * 2880),
    }
    if model not in contracts or body.get("layer_decomposition") is True:
        return  # Other model/mode contracts remain manual checks; do not apply another variant's table.
    if model.startswith("doubao-seedream-4-0") and "output_format" in body:
        raise NotSubmitted("Seedream 4.0 does not support output_format; omit it and verify the actual returned image format")
    if "size" not in body:
        raise NotSubmitted("set size explicitly to avoid a model default that exceeds the project's image specification")
    size = body["size"]
    tiers, maximum = contracts[model]
    if isinstance(size, str):
        if size in tiers:
            return
        pixels = re.fullmatch(r"([1-9][0-9]{0,6})x([1-9][0-9]{0,6})", size)
        if pixels:
            width, height = map(int, pixels.groups())
            if 1280 * 720 <= width * height <= maximum and width <= 16 * height and height <= 16 * width:
                return
    raise NotSubmitted(f"{model} size must be one of {', '.join(sorted(tiers))} or supported WIDTHxHEIGHT pixels")


def save_model_selection(project, selection):
    """Write settings/models.json; an earlier selection is copied to <project>/back/ first."""
    path = model_selection_path(project)
    content = json.dumps(selection, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path_write_lock(path):
        backup = backup_existing(path, project)
        atomic_write(path, content, lock_held=True)
    return backup


def _gen_reference(role, kind, value):
    reference = "@" + str(value).replace("\\", "/") if kind == "local" else str(value)
    return f"{role}:{reference}" if role else reference


def media_refs(body, kind):
    """Yield (content type, role, url) for every media source in a request body."""
    if kind == "video":
        content = body.get("content")
        items = [item for item in content if isinstance(item, dict) and item.get("type") in MEDIA_TYPES] if isinstance(content, list) else []
        for item in items:
            holder = item.get(item["type"])
            yield item["type"], item.get("role"), holder.get("url") if isinstance(holder, dict) else None
    else:
        image = body.get("image")
        for ref in ([image] if isinstance(image, str) else image) if isinstance(image, (str, list)) else []:
            yield "image_url", None, ref


def _check_local_extension(item_type, value):
    extension = value.suffix.lower().lstrip(".")
    if extension not in GEN_INPUT_EXTENSIONS[item_type]:
        raise NotSubmitted(
            f"local media {value} is referenced as {item_type} but its extension is not one of "
            f"{', '.join(GEN_INPUT_EXTENSIONS[item_type])}; arkcli +gen routes a file by its extension and "
            "silently drops formats it does not recognise")


def _plan_video_gen(body, project, refs):
    content = body.get("content")
    texts = [item for item in content if isinstance(item, dict) and item.get("type") == "text"]
    media = [item for item in content if isinstance(item, dict) and item.get("type") in MEDIA_TYPES]
    if len(content) != len(texts) + len(media) or len(texts) != 1 or not isinstance(texts[0].get("text"), str) or not texts[0]["text"].strip():
        raise NotSubmitted(
            "local media needs the arkcli +gen route, which takes exactly one text item as the prompt "
            "plus image_url/video_url/audio_url items; host the media at HTTPS URLs for other shapes"
        )
    inputs, local = [], []
    for (item_type, role, url), item in zip(refs, media):
        ref_kind, value = classify_media_ref(url, project)
        if ref_kind in ("asset", "data"):
            raise NotSubmitted(
                f"{ref_kind}: sources cannot be combined with local files; use @<project-relative path> for local media "
                "and plain HTTPS URLs for hosted media in every item"
            )
        if role is not None and not re.fullmatch(r"[a-z_]{1,40}", str(role)):
            raise NotSubmitted(f"unsupported media role: {role!r}")
        if role is None and not (len(media) == 1 and item_type == "image_url"):
            raise NotSubmitted(f"content item {item_type} needs an explicit role (first_frame, last_frame, reference_image, reference_video, reference_audio)")
        if ref_kind == "local":
            _check_local_extension(item_type, value)
        inputs.append(_gen_reference(role, ref_kind, value))
        if ref_kind == "local":
            local.append({"role": role, "type": item_type, "path": str(value), "bytes": value.stat().st_size})
    extra = {key: item for key, item in body.items() if key not in ("model", "content")}
    return {"prompt": texts[0]["text"], "inputs": inputs, "extra": extra, "local": local}


def _plan_image_gen(body, project, refs):
    inputs, local = [], []
    for (_, role, ref) in refs:
        ref_kind, value = classify_media_ref(ref, project)
        if ref_kind in ("asset", "data"):
            raise NotSubmitted(
                f"{ref_kind}: sources cannot be combined with local files; use @<project-relative path> for local media "
                "and plain HTTPS URLs for hosted media in every item"
            )
        inputs.append(_gen_reference(role, ref_kind, value))
        if ref_kind == "local":
            _check_local_extension("image_url", value)
            local.append({"type": "image_url", "path": str(value), "bytes": value.stat().st_size})
    flags = []
    extra = {key: item for key, item in body.items() if key not in ("model", "prompt", "image")}
    unsupported = sorted(key for key in extra if key not in GEN_IMAGE_FLAGS)
    if unsupported:
        raise NotSubmitted(
            f"image fields {unsupported} have no arkcli +gen flag and would be dropped silently; "
            "host the reference image at an HTTPS URL so the request can use the raw api route"
        )
    for key, value in extra.items():
        flag = GEN_IMAGE_FLAGS[key]
        flags += [f"{flag}={'true' if value else 'false'}"] if key == "watermark" else [flag, str(value)]
    return {"prompt": body["prompt"], "inputs": inputs, "flags": flags, "local": local}


def plan_request(body, kind, project, inline_local=False, dry_run=False, profile=None):
    """Choose how a body reaches arkcli and build the argv for that route.

    api  : `arkcli api <action> --params <json>` passes the body through as-is
           (URLs or data URLs); the whole body must fit the command line.
    gen  : `arkcli +gen` with `--input <role>:@file` lets arkcli upload local
           media to the account's TOS; other top-level fields go through
           --extra-body (video) or the matching image flags.
    """
    if not isinstance(body, dict) or body_kind(body) != kind:
        raise NotSubmitted(f"the native JSON body does not match --kind {kind}")
    model = body["model"]
    profile = check_model_selection(project, kind, model, profile)
    if kind == "image":
        check_image_size(body, selected_model_id(project, kind, model))
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    refs = list(media_refs(body, kind))
    kinds = [classify_media_ref(url, project)[0] for _, _, url in refs]
    limit = command_line_limit("exe")
    plan = {"route": "api", "local": [], "model": model, "profile": profile, "raw_length": len(raw), "command_limit": limit}
    gen = None
    if any(ref_kind in ("local", "tos") for ref_kind in kinds):
        gen = _plan_video_gen(body, project, refs) if kind == "video" else _plan_image_gen(body, project, refs)
    if gen is None:
        plan["command_length"] = command_line_length(subprocess.list2cmdline(["arkcli", "api", CREATE[kind], "--params", raw]))
        if plan["command_length"] > limit:
            raise NotSubmitted(
                f"request does not fit the arkcli command line ({plan['command_length']} > {limit} characters). arkcli api "
                "takes --params only as a literal string, so inline base64 media cannot be submitted that way; reference media "
                "by local file path (@<project-relative path>) or HTTPS URL instead."
            )
        argv = ["api", CREATE[kind], "--params", raw, "--format", "json"]
        if dry_run:
            argv.append("--dry-run")
        plan.update(argv=(["--profile", profile] if profile else []) + argv)
        return plan
    argv = ["+gen"] + (["--profile", profile] if profile else []) + ["--model", model, "--modality", kind]
    if inline_local:
        argv.append("--inline-local")
    for reference in gen["inputs"]:
        argv += ["--input", reference]
    if kind == "video":
        if gen["extra"]:
            argv += ["--extra-body", json.dumps(gen["extra"], ensure_ascii=False, separators=(",", ":"))]
    else:
        argv += gen["flags"]
    argv += ["--format", "json", "--no-open", "--no-gallery", "--save-to="]
    if dry_run:
        argv.append("--dry-run")
    plan.update(route="gen", argv=argv + ["--", gen["prompt"]], local=gen["local"])
    plan["command_length"] = command_line_length(subprocess.list2cmdline(["arkcli"] + plan["argv"]))
    return plan


def image_result_from_gen(result):
    """The raw-API shape (data[].url) of an arkcli +gen image result."""
    urls = result.get("output_urls") if isinstance(result.get("output_urls"), list) else []
    if not urls and isinstance(result.get("output_url"), str):
        urls = [result["output_url"]]
    return {"data": [{"url": url} for url in urls]}


def task_id_of(submit):
    if isinstance(submit, dict) and submit.get("task_id"):
        return str(submit["task_id"])
    task_id = first_value(submit, "id")
    return str(task_id) if task_id else None


UNKNOWN_HINT = (
    "  status is unknown: check the Ark task list (`arkcli gen list --format json`), then either bind the task "
    "with --attach-task <record-id> --task-id <task-id> --record-md <markdown> --confirm to resume it, or pass "
    "--abandon-record <record-id> --record-md <markdown> --confirm once you have confirmed no task was created."
)


def configure_streams():
    """Make stdout/stderr safe to capture.

    Agents read these scripts through pipes and expect UTF-8; on Windows a pipe would otherwise use the
    ANSI code page and Chinese paths, rows and messages turn into mojibake. An interactive console keeps
    its own encoding, and an explicit PYTHONIOENCODING / PYTHONUTF8 setting is left alone.
    """
    explicit = "PYTHONIOENCODING" in os.environ or "PYTHONUTF8" in os.environ
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream.isatty() or explicit:
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def preflight_video(project, markdown, assets_dir=None, tones_md=None, expected_request=None):
    """Load the sibling checker without resolving a CLI or contacting Ark."""
    source = Path(__file__).resolve().with_name("ark_film_preflight.py")
    if not source.is_file():
        raise NotSubmitted("video preflight requires ark_film_preflight.py beside ark_film_generate.py")
    spec = importlib.util.spec_from_file_location("ark_film_preflight", source)
    checker = importlib.util.module_from_spec(spec)
    exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), checker.__dict__)
    return checker.check_project(project, [markdown], assets_dir=assets_dir, tones_md=tones_md,
                                 expected_request=expected_request)


def main():
    configure_streams()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("request_json", nargs="?", type=Path)
    parser.add_argument("--kind", choices=("image", "video"))
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--record-md", type=Path, help="Markdown receiving this generation's prompt and log tables")
    parser.add_argument("--assets-dir", type=Path, help="video preflight asset directory override")
    parser.add_argument("--tones-md", type=Path, help="video preflight tone ledger override")
    parser.add_argument("--confirm", action="store_true", help="authorize this specific remote generation (and the upload of the local media it references) and its polling/download")
    parser.add_argument("--dry-run", action="store_true", help="arkcli client preview: zero network, no ledger write")
    parser.add_argument("--regenerate", action="store_true", help="explicitly authorize a new paid generation with a previously used identical request")
    parser.add_argument("--resume-task", help="query and download a previously recorded video task without resubmitting")
    parser.add_argument("--resume-record", help="resume local output saving from a recorded synchronous image response")
    parser.add_argument("--attach-task", metavar="RECORD_ID", help="bind a task ID found in the Ark task list to a stuck record, then resume it (needs --task-id)")
    parser.add_argument("--task-id", help="task ID for --attach-task")
    parser.add_argument("--abandon-record", metavar="RECORD_ID", help="mark a stuck record as abandoned after confirming in Ark that nothing needs tracking")
    parser.add_argument("--note", help="reason stored with --abandon-record")
    parser.add_argument("--inline-local", action="store_true", help="(+gen route, image only) inline local reference images as base64 instead of uploading them to TOS")
    parser.add_argument("--profile", help="arkcli profile used for this call only; a recorded choice already belongs to the profile it was verified on, which is applied automatically and cannot be overridden")
    args = parser.parse_args()
    if not args.record_md and not args.request_json:
        parser.error("request_json or --record-md is required")
    request_path = args.request_json.resolve() if args.request_json else None
    embedded_body = None
    recovery = args.resume_task or args.resume_record or args.attach_task or args.abandon_record
    if request_path is not None and request_path.suffix.lower() == ".md":
        if not recovery:
            try:
                embedded_body = request_from_markdown(request_path, args.kind)
            except (OSError, ValueError) as exc:
                parser.error(f"cannot read the request JSON block: {exc}")
        markdown = args.record_md.resolve() if args.record_md else request_path
    else:
        markdown = args.record_md.resolve() if args.record_md else request_path.with_suffix(".md")
    if not markdown.is_file():
        parser.error(f"matching Markdown record is required: {markdown}")
    if args.attach_task and not (args.task_id and args.confirm):
        parser.error("--attach-task needs --task-id and --confirm")
    if args.abandon_record and not args.confirm:
        parser.error("--abandon-record changes a generation record; pass --confirm")
    if args.inline_local and args.kind != "image":
        parser.error("--inline-local applies to --kind image requests on the +gen route")
    if args.dry_run and (args.confirm or args.resume_task or args.resume_record or args.attach_task or args.abandon_record):
        parser.error("--dry-run is a client preview; it takes no --confirm/resume/attach/abandon option")

    if args.dry_run:
        if not request_path or not args.kind:
            parser.error("request_json and --kind are required for --dry-run")
        try:
            body = load_request_body(request_path, embedded_body)
            if not isinstance(body, dict) or body_kind(body) != args.kind:
                raise NotSubmitted(f"the native JSON body does not match --kind {args.kind}")
            project = locate_project(args.project_root, request_path.parent, request_path)
            plan = plan_request(body, args.kind, project, args.inline_local, dry_run=True, profile=args.profile)
            data = run_cli(resolve_cli(), plan["argv"], build_env())
        except NotSubmitted as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        except (OSError, ValueError, CliFailure) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if not (isinstance(data, dict) and data.get("dry_run") is True):
            print("error: arkcli did not report a client preview; refusing to treat this output as one: "
                  + json.dumps(data, ensure_ascii=False)[:400], file=sys.stderr)
            return 1
        print(f"CLIENT PREVIEW via arkcli (route={plan['route']}); network blocked by arkcli, no ledger write.")
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    if not args.confirm:
        if args.resume_task or args.resume_record:
            parser.error("resume operations access Ark or save generated outputs; pass --confirm")
        if not request_path:
            parser.error("request_json is required for offline preview")
        try:
            body = load_request_body(request_path, embedded_body)
        except Exception as exc:
            parser.error(f"cannot read valid UTF-8 JSON: {exc}")
        if not isinstance(body, dict) or not body or not isinstance(body.get("model"), str):
            parser.error("request must be a non-empty JSON object with exact model ID")
        kind = args.kind or body_kind(body)
        print(f"kind={args.kind} action={CREATE.get(kind)} model={body['model']} request_sha256={json_hash(body)}")
        warning = watermark_warning(body)
        if warning:
            print("WARNING: " + warning)
        if kind is None:
            print("ROUTE UNKNOWN: pass --kind image|video to check how the request reaches arkcli.")
        else:
            try:
                project = locate_project(args.project_root, request_path.parent, request_path)
                plan = plan_request(body, kind, project, args.inline_local, profile=args.profile)
            except NotSubmitted as exc:
                print(f"ROUTE ERROR: {exc}")
                return 1
            describe_route(plan, project)
        print("OFFLINE PREVIEW ONLY; no Ark CLI/API call or output download made.")
        return 0

    if not args.resume_task and not args.resume_record and not args.attach_task and not args.abandon_record and (not request_path or not args.kind):
        parser.error("request_json and --kind are required for a new generation")
    try:
        body = load_request_body(request_path, embedded_body) if request_path and not recovery else None
    except Exception as exc:
        parser.error(f"cannot read valid UTF-8 JSON: {exc}")
    if body is not None and (not isinstance(body, dict) or not body or not isinstance(body.get("model"), str) or not body["model"].strip()):
        parser.error("request must be a non-empty object with exact callable model ID")
    if args.kind == "video" and body and body.get("return_last_frame") is True and importlib.util.find_spec("PIL") is None:
        parser.error("Pillow is required to convert a returned tail frame to PNG")
    warning = watermark_warning(body)
    if warning:
        print("WARNING: " + warning, file=sys.stderr)

    env = build_env()
    project = locate_project(args.project_root, request_path.parent if request_path else markdown.parent, request_path)

    try:
        recovery = args.resume_task or args.resume_record or args.attach_task or args.abandon_record
        if args.kind == "video" and not recovery:
            if request_path is None or request_path.suffix.lower() != ".md":
                raise NotSubmitted("new videos require storyboard Markdown as input for project preflight")
            report = preflight_video(project, request_path, args.assets_dir, args.tones_md, expected_request=body)
            errors = [item for item in report["issues"] if item["level"] == "error"]
            if errors:
                raise NotSubmitted("video preflight blocked submission. " + " | ".join(
                    f"[{item['code']}] {item['file']} - {item['message']}" for item in errors))
            print("PREFLIGHT PASS. Manual media/model checks and specific user authorization remain required.", file=sys.stderr)
            for item in report["issues"]:
                print(f"WARNING [{item['code']}] {item['message']}", file=sys.stderr)
        with MarkdownLedger(markdown) as ledger, asset_record_mirror(ledger, markdown, project):
            legacy_candidates = set()
            if request_path:
                legacy_candidates.add(request_path.with_name(request_path.stem + ".execution.json"))
            legacy_candidates.add(markdown.with_name(markdown.stem + ".execution.json"))
            if args.resume_task:
                for candidate in markdown.parent.glob("*.execution.json"):
                    try:
                        candidate_data = json.loads(candidate.read_text(encoding="utf-8"))
                    except (OSError, ValueError, UnicodeDecodeError):
                        continue
                    if isinstance(candidate_data, dict) and str(candidate_data.get("task_id")) == str(args.resume_task):
                        legacy_candidates.add(candidate)
            for item in ledger.entries.values():
                recorded = item["entry"].get("request_file")
                if recorded:
                    old_request = Path(recorded)
                    legacy_candidates.add(old_request.with_name(old_request.stem + ".execution.json"))
            for legacy_path in legacy_candidates:
                ledger.migrate_legacy_file(legacy_path)

            if args.abandon_record:
                entry = ledger.entries.get(args.abandon_record, {}).get("entry")
                if not entry:
                    raise RuntimeError(f"generation record {args.abandon_record} was not found in {markdown}")
                if entry.get("status") in TERMINAL_STATUSES:
                    raise RuntimeError(f"generation record {args.abandon_record} is already terminal ({entry.get('status')}); nothing to abandon")
                previous = entry.get("status")
                entry["status"] = "abandoned"
                entry["error"] = "abandoned by user confirmation (was " + str(previous) + (
                    ", task_id=" + str(entry["task_id"]) if entry.get("task_id") else ", no task id recorded") + ")" + (": " + args.note if args.note else "")
                ledger.save(entry)
                print(json.dumps(entry, ensure_ascii=False, indent=2))
                return 0

            if args.attach_task:
                entry = ledger.entries.get(args.attach_task, {}).get("entry")
                if not entry:
                    raise RuntimeError(f"generation record {args.attach_task} was not found in {markdown}")
                if entry.get("status") in TERMINAL_STATUSES:
                    raise RuntimeError(f"generation record {args.attach_task} is already terminal ({entry.get('status')})")
                if entry.get("kind") != "video":
                    raise RuntimeError("only a video generation record can be attached to an Ark video task ID")
                if entry.get("profile") and args.profile and entry["profile"] != args.profile:
                    raise RuntimeError("use the original generation profile to attach this task")
                other = ledger.find_task(args.task_id)
                if other is not None and other is not entry:
                    raise RuntimeError(f"task ID {args.task_id} is already recorded by generation record {other['record_id']}")
                entry["task_id"] = str(args.task_id)
                entry["status"] = "submitted"
                entry["error"] = "task ID attached by user confirmation after an unknown submission state"
                ledger.save(entry)
                args.resume_task = str(args.task_id)

            if args.resume_task:
                entry = ledger.find_task(args.resume_task)
                if not entry:
                    raise RuntimeError(f"task ID {args.resume_task} is not recorded in {markdown}; refusing untracked query")
                if entry.get("status") == "completed" and outputs_exist(entry):
                    print(json.dumps(entry, ensure_ascii=False, indent=2))
                    return 0
                if entry.get("status") in REMOTE_VIDEO_TERMINAL:
                    print(json.dumps(entry, ensure_ascii=False, indent=2))
                    return 1
                recorded_request = Path(entry["request_file"]) if entry.get("request_file") else request_path
                if recorded_request is None:
                    raise RuntimeError("record has no request_file; supply the original request_json path to resume safely")
                recorded_request = recorded_request.expanduser()
                if not recorded_request.is_absolute():
                    recorded_request = (markdown.parent / recorded_request).resolve()
                if not args.project_root and entry.get("project_root"):
                    project = Path(entry["project_root"])
                if entry.get("profile") and args.profile and entry["profile"] != args.profile:
                    raise RuntimeError("use the original generation profile to recover this task")
                protect_recovery_destination(entry, ledger, project)
                result = query_task(args.resume_task, env, entry, ledger, project, recorded_request, profile=args.profile)
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return task_exit_code(result["status"])
            if args.resume_record:
                entry = ledger.entries.get(args.resume_record, {}).get("entry")
                if not entry:
                    raise RuntimeError(f"generation record {args.resume_record} was not found in {markdown}")
                response = entry.get("response")
                if entry.get("kind") != "image" or not isinstance(response, dict) or not response.get("submit_response"):
                    raise RuntimeError("record has no recoverable image response; inspect the Ark result before considering another generation")
                if entry.get("status") == "failed" or (entry.get("status") in ("completed", "partial") and outputs_exist(entry)):
                    print(json.dumps(entry, ensure_ascii=False, indent=2))
                    return task_exit_code(entry["status"])
                image_request_path = entry.get("request_file") or (str(request_path) if request_path else None)
                if not image_request_path:
                    raise RuntimeError("record has no request_file; supply the original request JSON path to recover image output")
                image_request = Path(image_request_path).expanduser()
                if not image_request.is_absolute():
                    image_request = (markdown.parent / image_request).resolve()
                resume_project = Path(entry["project_root"]) if entry.get("project_root") else project
                protect_recovery_destination(entry, ledger, resume_project)
                folder = Path(entry["recovery_dir"]) if entry.get("recovery_dir") else image_request.parent
                finish_image(entry, image_request.stem, folder, resume_project)
                ledger.save(entry)
                print(json.dumps(entry, ensure_ascii=False, indent=2))
                return task_exit_code(entry["status"])

            active = ledger.latest_active()
            if active:
                raise RuntimeError(
                    f"previous task may still be active (record_id={active.get('record_id')}, status={active.get('status')}, "
                    f"task_id={active.get('task_id')}); resume it before submitting another generation. If its outcome is unknown, "
                    "check the Ark task list and use --attach-task or --abandon-record."
                )

            cli = resolve_cli()
            # Plan before writing the ledger: an unusable request leaves no record behind.
            plan = plan_request(body, args.kind, project, args.inline_local, profile=args.profile)
            describe_route(plan, project, stream=sys.stderr)
            digest = json_hash(body)
            duplicate = next((item["entry"] for item in ledger.entries.values()
                              if item["entry"].get("request_sha256") == digest
                              and item["entry"].get("status") in ("completed", "partial")), None)
            if duplicate and not args.regenerate:
                raise RuntimeError(f"an identical request is already {duplicate['status']} (record_id={duplicate['record_id']}); edit the request or pass --regenerate to explicitly authorize a repeat generation")
            entry = {
                "record_id": str(uuid.uuid4()),
                "generation_number": str(len(ledger.entries) + 1),
                "created_at": now(),
                "kind": args.kind,
                "action": CREATE[args.kind],
                "model": body["model"],
                "request_sha256": digest,
                "request_file": str(request_path),
                "project_root": str(project),
                "output_dir": str((project / "video") if args.kind == "video" else request_path.parent),
                "route": plan["route"],
                "profile": plan.get("profile"),
                "local_assets": plan["local"],
                "request": body,
                "response": None,
                "status": "submitting",
                "return_last_frame": body.get("return_last_frame") is True,
                "saved_files": [],
            }
            if plan["route"] == "gen":
                entry["cli_argv"] = plan["argv"]
            ledger.save(entry)
            try:
                submit = run_cli(cli, plan["argv"], env)
                if args.kind == "image" and plan["route"] == "gen":
                    entry["response"] = {"submit_response": image_result_from_gen(submit), "gen_result": submit}
                else:
                    entry["response"] = {"submit_response": submit}
                ledger.save(entry)
                if args.kind == "image":
                    finish_image(entry, request_path.stem, request_path.parent, project)
                    ledger.save(entry)
                    if entry.get("error"):
                        print("error: " + entry["error"], file=sys.stderr)
                    return task_exit_code(entry["status"])

                task_id = task_id_of(submit)
                if not task_id:
                    entry["status"] = "unknown_or_running"
                    entry["error"] = "submission response has no task id; inspect the Ark task list before resubmitting"
                    ledger.save(entry)
                    raise RuntimeError(entry["error"])
                entry["task_id"] = task_id
                entry["status"] = "submitted"
                ledger.save(entry)
                deadline = time.monotonic() + 1800
                while time.monotonic() < deadline:
                    result = query_task(task_id, env, entry, ledger, project, request_path)
                    if result["status"] in ("completed", "download_failed", *REMOTE_VIDEO_TERMINAL):
                        return task_exit_code(result["status"])
                    time.sleep(15)
                return 2
            except CliFailure as exc:
                entry["status"] = "not_submitted" if exc.not_submitted else "unknown_or_running"
                entry["error"] = str(exc)
                ledger.save(entry)
                hint = ("Synchronous image outcome is unknown: verify Ark activity before abandoning this record; do not resubmit blindly."
                        if args.kind == "image" else UNKNOWN_HINT)
                raise RuntimeError(str(exc) + ("" if exc.not_submitted else "\n" + hint)) from exc
            except NotSubmitted as exc:
                entry["status"] = "not_submitted"
                entry["error"] = str(exc)
                ledger.save(entry)
                raise
            except Exception as exc:
                entry["error"] = str(exc)
                if entry.get("status") == "submitting":
                    entry["status"] = "unknown_or_running"
                ledger.save(entry)
                raise
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def describe_route(plan, project, stream=None):
    """Print how the request reaches arkcli; local files are the ones arkcli uploads to TOS."""
    lines = [f"route={plan['route']} model={plan['model']} project_root={project}"]
    if plan.get("profile"):
        lines.append(f"profile={plan['profile']} (the profile this model was selected on; passed to arkcli for this call only)")
    if plan["route"] == "api":
        lines.append(f"route detail: arkcli api passes the JSON body as-is ({plan['command_length']} of {plan['command_limit']} "
                     "command-line characters); media sources must be URLs.")
    else:
        lines.append("route detail: arkcli +gen uploads the local media below to the account's TOS bucket before submitting (TOS must be activated).")
        for index, item in enumerate(plan["local"], 1):
            lines.append(f"  {index}. role={item.get('role') or '(no role)'} type={item['type']} {item['path']} ({item['bytes']} bytes)")
    for line in lines:
        print(line, file=stream)


if __name__ == "__main__":
    raise SystemExit(main())
