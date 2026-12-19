#!/usr/bin/env python3
"""Forward native Ark image/video JSON bodies and keep generation ledgers in Markdown.

Modes (all need the request Markdown, a .md holding a ```json request block):
  (no flag)   offline preview: parse the request, report the route arkcli will take
  --dry-run   arkcli client preview: zero network, no ledger write
  --confirm   real generation (the caller must hold the user's authorization for it)
"""
import argparse
import base64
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
TERMINAL_STATUSES = ("completed", "failed", "cancelled", "not_submitted", "abandoned")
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
CLI_TIMEOUT_SECONDS = 900  # a hung arkcli must not block the caller forever
EMPTY_LEDGER_PLACEHOLDERS = ("尚无生成记录。", "尚无生成记录", "No generation records yet.")


class NotSubmitted(RuntimeError):
    """The request provably never reached Ark: local check, start failure or client-side rejection."""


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


JSON_BLOCK_RE = re.compile(r"[ \t]*```json[ \t]*\r?\n(.*?)[ \t]*\r?\n[ \t]*```", re.S)
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$", re.M)


def _json_blocks(text):
    """Return (heading title, parsed object) for every fenced ```json block holding an object."""
    headings = [(match.start(), match.end(), match.group(1).strip()) for match in HEADING_RE.finditer(text)]
    blocks = []
    for block in JSON_BLOCK_RE.finditer(text):
        try:
            body = json.loads(block.group(1))
        except ValueError:
            continue
        if isinstance(body, dict):
            title = next((item[2] for item in reversed(headings) if item[1] <= block.start()), "")
            blocks.append((title, body))
    return blocks


def body_kind(body):
    """Guess the request kind from its native shape: video tasks carry content[], images carry prompt."""
    if not isinstance(body.get("model"), str):
        return None
    if isinstance(body.get("content"), list):
        return "video"
    if isinstance(body.get("prompt"), str) and "content" not in body:
        return "image"
    return None


def _pick(pool, path):
    """Return the single body of a candidate pool; identical duplicates count as one."""
    if not pool:
        return None
    if len(pool) > 1 and any(body != pool[0][1] for _, body in pool[1:]):
        listed = "; ".join(f"'{title or '(no heading)'}'" for title, _ in pool)
        raise ValueError(
            f"ambiguous request JSON blocks in {path}: {listed}. Keep one ```json block under a heading "
            "that mentions the request (e.g. '## 请求 JSON') and label examples with other headings or fences."
        )
    return pool[0][1]


def request_from_markdown(path, kind=None):
    """Extract the request body from a Markdown record.

    Candidates are fenced ```json blocks holding an object. The body is chosen
    from blocks under a heading that mentions the request (请求/request), then
    anywhere else; when `kind` is given, blocks shaped like that kind win, and
    blocks carrying a model ID win over those without. Several different
    candidates in the winning group are an error instead of a silent guess.
    """
    text = Path(path).read_text(encoding="utf-8-sig")
    blocks = _json_blocks(text)
    if not blocks:
        raise ValueError(f"no fenced ```json request block found in {path}")
    under_request = [item for item in blocks if "请求" in item[0] or "request" in item[0].lower()]
    chosen = None
    if kind:
        chosen = _pick([item for item in under_request if body_kind(item[1]) == kind], path)
        if chosen is None:
            chosen = _pick([item for item in blocks if body_kind(item[1]) == kind], path)
    if chosen is None:
        with_model = [item for item in under_request if isinstance(item[1].get("model"), str)]
        chosen = _pick(with_model, path) or _pick(under_request, path)
    if chosen is None:
        chosen = _pick([item for item in blocks if isinstance(item[1].get("model"), str)], path) or blocks[0][1]
    return chosen


def load_request_body(request_path, embedded_body):
    """Return the request body, preferring a body embedded in a Markdown record."""
    if embedded_body is not None:
        return embedded_body
    return json.loads(Path(request_path).read_text(encoding="utf-8-sig"))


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


def atomic_write(path, content, expected_bytes=None):
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temp.open("w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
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


class MarkdownLedger:
    def __init__(self, path):
        self.path = path
        self.lock_path = path.with_name(path.name + ".arkcli.lock")
        self.lock_fd = None
        self.text = ""
        self.entries = {}

    def __enter__(self):
        try:
            self.lock_fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(self.lock_fd, (str(os.getpid()) + " " + now()).encode("utf-8"))
        except FileExistsError:
            self._remove_dead_lock()
            try:
                self.lock_fd = os.open(str(self.lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.lock_fd, (str(os.getpid()) + " " + now()).encode("utf-8"))
            except FileExistsError:
                raise RuntimeError(f"Markdown is locked by another generation process: {self.lock_path}")
        try:
            self.text = self.path.read_bytes().decode("utf-8")
            self._parse()
            self._migrate_legacy_state()
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def _remove_dead_lock(self):
        try:
            fields = self.lock_path.read_text(encoding="utf-8").split()
            pid = int(fields[0])
        except (FileNotFoundError, ValueError, IndexError):
            return
        dead = False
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
            else:
                dead = ctypes.get_last_error() == 87
        else:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                dead = True
            except (PermissionError, OSError):
                dead = False
        if dead:
            try:
                self.lock_path.unlink()
            except FileNotFoundError:
                pass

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
        updated = self.text[:match.start()] + self.text[match.end():]
        # Replace the legacy state and add its new record in one atomic write.
        if legacy_id not in self.entries:
            heading = re.search(r"(?m)^##\s+Ark 生成记录\s*$", updated)
            rendered = self._render(entry)
            if heading:
                next_heading = re.search(r"(?m)^##\s+", updated[heading.end():])
                insertion = heading.end() + (next_heading.start() if next_heading else len(updated) - heading.end())
                updated = updated[:insertion].rstrip() + "\n\n" + rendered + "\n\n" + updated[insertion:].lstrip()
            else:
                updated = updated.rstrip() + "\n\n## Ark 生成记录\n\n" + rendered + "\n"
        atomic_write(self.path, updated, expected_bytes=self.text.encode("utf-8"))
        self.text = updated
        self._parse()

    def __exit__(self, *_):
        if self.lock_fd is not None:
            os.close(self.lock_fd)
        try:
            self.lock_path.unlink()
        except FileNotFoundError:
            pass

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
        record_id = entry["record_id"]
        payload = base64.urlsafe_b64encode(json.dumps(entry, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii")
        esc = html.escape
        rows = [
            ("Ark 请求", entry.get("request")),
            ("Ark 响应", entry.get("response")),
            ("Ark 执行状态", {k: entry.get(k) for k in ("request_sha256", "task_id", "status", "updated_at", "error", "saved_files") if entry.get(k) is not None}),
        ]
        # A real HTML table safely contains multiline JSON. Markdown pipe tables
        # cannot contain unescaped newlines, even inside <pre>/<details> tags.
        table = ["<table>", "<thead><tr><th>记录项</th><th>内容</th></tr></thead>", "<tbody>"]
        for label, value in rows:
            encoded = json.dumps(value, ensure_ascii=False, indent=2) if value is not None else "待生成"
            details = "<details><summary>查看完整记录</summary><pre>" + esc(encoded) + "</pre></details>"
            table.append("<tr><th>" + esc(label) + "</th><td>" + details + "</td></tr>")
        table.extend(["</tbody>", "</table>"])
        title = entry.get("generation_number", record_id[:8])
        return (f"<!-- ARKCLI_GENERATION:{record_id}:START -->\n"
                f"### 生成记录 {title}\n\n" + "\n".join(table) + "\n\n"
                f"<!-- ARKCLI_DATA:{payload} -->\n"
                f"<!-- ARKCLI_GENERATION:{record_id}:END -->")

    def save(self, entry):
        entry["updated_at"] = now()
        rendered = self._render(entry)
        # Reload immediately before replacement so edits made while Ark is
        # running (especially the current prompt) are retained.
        expected_bytes = self.path.read_bytes()
        self.text = expected_bytes.decode("utf-8")
        self._parse()
        item = self.entries.get(entry["record_id"])
        if item:
            self.text = self.text[:item["start"]] + rendered + self.text[item["end"]:]
        else:
            heading = re.search(r"(?m)^##\s+Ark 生成记录\s*$", self.text)
            if heading:
                next_heading = re.search(r"(?m)^##\s+", self.text[heading.end():])
                section_end = heading.end() + (next_heading.start() if next_heading else len(self.text) - heading.end())
                insertion = section_end
                if self.text[heading.end():section_end].strip() in EMPTY_LEDGER_PLACEHOLDERS:
                    insertion = heading.end()  # the template's placeholder line gives way to the first record
                self.text = self.text[:insertion].rstrip() + "\n\n" + rendered + "\n\n" + self.text[section_end:].lstrip()
            else:
                self.text = self.text.rstrip() + "\n\n## Ark 生成记录\n\n" + rendered + "\n"
        atomic_write(self.path, self.text, expected_bytes=expected_bytes)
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


def save_image_outputs(data, stem, folder, requested_format, entry=None, project=None):
    saved = []
    outputs = first_value(data, "data")
    if not isinstance(outputs, list):
        return saved
    for obj in outputs:
        if not isinstance(obj, dict):
            continue
        raw, url = obj.get("b64_json"), obj.get("url")
        if not isinstance(raw, str) and not (isinstance(url, str) and url.startswith("https://")):
            continue
        ext = str(obj.get("output_format") or requested_format or "png").lower()
        ext = "jpg" if ext == "jpeg" else ext
        if ext not in ("png", "jpg", "webp"):
            raise RuntimeError(f"Unsupported or unsafe image output extension: {ext}")
        dest = folder / (stem + ("." if not saved else f"-{len(saved)+1:02d}.") + ext)
        if isinstance(raw, str):
            backup = atomic_write_bytes(dest, base64.b64decode(raw, validate=True), project)
        else:
            backup = download(url, dest, project)
        saved.append(str(dest))
        if entry is not None:
            entry["saved_files"] = list(saved)
            note_backup(entry, backup)
    return saved


def video_extension(entry, task_data):
    """Extension of the returned video: the URL suffix when known, else the requested format."""
    url = first_value(task_data, "video_url")
    suffix = Path(urlparse(str(url)).path).suffix.lower().lstrip(".") if isinstance(url, str) else ""
    if suffix in SAFE_VIDEO_EXTENSIONS:
        return suffix
    requested = str((entry.get("request") or {}).get("output_format") or "").lower().lstrip(".")
    return requested if requested in SAFE_VIDEO_EXTENSIONS else "mp4"


def download_video_result(entry, task_data, project, request_path, kind):
    saved = []
    video_url = first_value(task_data, "video_url")
    tail_url = first_value(task_data, "last_frame_url")
    if not video_url:
        raise RuntimeError("Task succeeded but no video_url was returned.")
    if entry.get("return_last_frame") and not tail_url:
        raise RuntimeError("Task succeeded but the requested last_frame_url was not returned.")
    entry["saved_files"] = []
    output_dir = entry.get("output_dir")
    video_dir = Path(output_dir) if output_dir else (project / "video")
    dest = video_dir / (request_path.stem + "." + video_extension(entry, task_data))
    note_backup(entry, download(video_url, dest, project))
    saved.append(str(dest))
    entry["saved_files"] = list(saved)
    if entry.get("return_last_frame") and tail_url:
        reference_root = project / "reference"
        for legacy in ("参考图", "reference-images"):
            if not reference_root.exists() and (project / legacy).exists():
                reference_root = project / legacy
                break
        relay = reference_root / "relay"
        jpg = relay / (request_path.stem + "-L-source.jpg")
        download(tail_url, jpg, project)
        saved.append(str(jpg))
        entry["saved_files"] = list(saved)
        try:
            from PIL import Image
            png = relay / (request_path.stem + "-L.png")
            note_backup(entry, backup_existing(png, project))
            temp_png = png.with_name(png.name + ".tmp-" + uuid.uuid4().hex)
            try:
                with Image.open(jpg) as image:
                    image.convert("RGB").save(temp_png, format="PNG")
                os.replace(str(temp_png), str(png))
            finally:
                try:
                    temp_png.unlink()
                except FileNotFoundError:
                    pass
            jpg.unlink()
            saved.pop()
            saved.append(str(png))
        except ImportError:
            pass
        entry["saved_files"] = list(saved)
    return saved


def query_task(task_id, env, entry, ledger, project, request_path, profile=None):
    try:
        data = invoke(QUERY, {"id": task_id}, env, profile=profile or entry.get("profile"))
    except Exception as exc:
        entry["status"] = "unknown_or_running"
        entry["error"] = "Task query failed; safe to retry this query, not the generation: " + str(exc)
        ledger.save(entry)
        return entry
    previous_response = entry.get("response")
    submit_response = previous_response.get("submit_response") if isinstance(previous_response, dict) else None
    entry["response"] = {"submit_response": submit_response, "task_query": data}
    entry.pop("error", None)
    status = first_value(data, "status")
    if status in ("succeeded", "failed", "cancelled"):
        entry["status"] = status
        ledger.save(entry)  # persist Ark's terminal response before attempting downloads
        if status == "succeeded":
            try:
                entry["saved_files"] = download_video_result(entry, data, project, request_path, "video")
                entry["status"] = "completed"
                entry.pop("error", None)
            except Exception as exc:
                entry["status"] = "download_failed"
                entry["error"] = str(exc)
        else:
            entry["error"] = "Ark task ended with status " + str(status)
    else:
        entry["status"] = "unknown_or_running"
    ledger.save(entry)
    return entry


def task_exit_code(status):
    if status == "completed":
        return 0
    if status in ("failed", "cancelled", "download_failed", "not_submitted", "abandoned"):
        return 1
    return 2


def outputs_exist(entry):
    paths = entry.get("saved_files")
    return isinstance(paths, list) and bool(paths) and all(Path(path).is_file() for path in paths)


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
        path_text = unquote(urlparse(value).path)
        path = Path(path_text.lstrip("/") if os.name == "nt" and len(path_text) > 2 and path_text[2] == ":" else path_text)
    elif "://" in value:
        return "remote", value
    else:
        path = Path(value[1:] if value.startswith("@") else value).expanduser()
    if not path.is_absolute():
        path = Path(project) / path
    path = Path(os.path.normpath(str(path)))
    if not path.is_file():
        raise NotSubmitted(f"local media file not found: {path}")
    return "local", path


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
    model = body["model"]
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    refs = list(media_refs(body, kind))
    kinds = [classify_media_ref(url, project)[0] for _, _, url in refs]
    limit = command_line_limit("exe")
    plan = {"route": "api", "local": [], "model": model, "raw_length": len(raw), "command_limit": limit}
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


def preflight_video(project, markdown, assets_dir=None, tones_md=None):
    """Load the sibling checker without resolving a CLI or contacting Ark."""
    source = Path(__file__).resolve().with_name("ark_film_preflight.py")
    if not source.is_file():
        raise NotSubmitted("video preflight requires ark_film_preflight.py beside ark_film_generate.py")
    spec = importlib.util.spec_from_file_location("ark_film_preflight", source)
    checker = importlib.util.module_from_spec(spec)
    exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), checker.__dict__)
    return checker.check_project(project, [markdown], assets_dir=assets_dir, tones_md=tones_md)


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
    parser.add_argument("--profile", help="arkcli profile used for this call only")
    args = parser.parse_args()
    if not args.record_md and not args.request_json:
        parser.error("request_json or --record-md is required")
    request_path = args.request_json.resolve() if args.request_json else None
    embedded_body = None
    if request_path is not None and request_path.suffix.lower() == ".md":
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
        body = load_request_body(request_path, embedded_body) if request_path else None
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
            report = preflight_video(project, request_path, args.assets_dir, args.tones_md)
            errors = [item for item in report["issues"] if item["level"] == "error"]
            if errors:
                raise NotSubmitted("video preflight blocked submission. " + " | ".join(
                    f"[{item['code']}] {item['file']} - {item['message']}" for item in errors))
            print("PREFLIGHT PASS. Manual media/model checks and specific user authorization remain required.", file=sys.stderr)
            for item in report["issues"]:
                print(f"WARNING [{item['code']}] {item['message']}", file=sys.stderr)
        with MarkdownLedger(markdown) as ledger:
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
                if entry.get("status") in ("failed", "cancelled"):
                    print(json.dumps(entry, ensure_ascii=False, indent=2))
                    return 1
                resolve_cli()
                recorded_request = Path(entry["request_file"]) if entry.get("request_file") else request_path
                if recorded_request is None:
                    raise RuntimeError("record has no request_file; supply the original request_json path to resume safely")
                recorded_request = recorded_request.expanduser()
                if not recorded_request.is_absolute():
                    recorded_request = (markdown.parent / recorded_request).resolve()
                if not args.project_root and entry.get("project_root"):
                    project = Path(entry["project_root"])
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
                if entry.get("status") == "completed" and outputs_exist(entry):
                    print(json.dumps(entry, ensure_ascii=False, indent=2))
                    return 0
                image_request_path = entry.get("request_file") or (str(request_path) if request_path else None)
                if not image_request_path:
                    raise RuntimeError("record has no request_file; supply the original request JSON path to recover image output")
                image_request = Path(image_request_path).expanduser()
                if not image_request.is_absolute():
                    image_request = (markdown.parent / image_request).resolve()
                resume_project = Path(entry["project_root"]) if entry.get("project_root") else project
                entry["saved_files"] = []
                try:
                    saved = save_image_outputs(entry["response"]["submit_response"], image_request.stem, image_request.parent,
                                               entry.get("request", {}).get("output_format", "png"), entry, resume_project)
                    if not saved:
                        raise RuntimeError("recorded response contains no recognized image data[].url/b64_json")
                    entry["saved_files"] = saved
                    entry["status"] = "completed"
                    entry.pop("error", None)
                except Exception as exc:
                    entry["status"] = "download_failed"
                    entry["error"] = str(exc)
                    ledger.save(entry)
                    raise
                ledger.save(entry)
                print(json.dumps(entry, ensure_ascii=False, indent=2))
                return 0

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
                              and item["entry"].get("status") == "completed"), None)
            if duplicate and not args.regenerate:
                raise RuntimeError(f"an identical request is already completed (record_id={duplicate['record_id']}); edit the request or pass --regenerate to explicitly authorize a repeat generation")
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
                "profile": args.profile,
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
                    try:
                        saved = save_image_outputs(entry["response"]["submit_response"], request_path.stem, request_path.parent,
                                                   body.get("output_format", "png"), entry, project)
                        if not saved:
                            raise RuntimeError("no recognized image data[].url/b64_json returned")
                        entry["saved_files"] = saved
                        entry["status"] = "completed"
                        entry.pop("error", None)
                        ledger.save(entry)
                        return 0
                    except Exception as exc:
                        entry["status"] = "download_failed"
                        entry["error"] = str(exc)
                        ledger.save(entry)
                        raise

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
                    if result["status"] in ("completed", "failed", "cancelled", "download_failed"):
                        return 0 if result["status"] == "completed" else 1
                    time.sleep(15)
                return 2
            except CliFailure as exc:
                if exc.not_submitted:
                    entry["status"] = "not_submitted"
                elif args.kind == "image":
                    entry["status"] = "failed"  # synchronous: nothing to track, the response is simply lost
                else:
                    entry["status"] = "unknown_or_running"
                entry["error"] = str(exc)
                ledger.save(entry)
                raise RuntimeError(str(exc) + ("" if exc.not_submitted or args.kind == "image" else "\n" + UNKNOWN_HINT)) from exc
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
