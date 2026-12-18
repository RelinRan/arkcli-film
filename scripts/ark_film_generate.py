#!/usr/bin/env python3
"""Forward native Ark image/video JSON bodies and keep generation ledgers in Markdown."""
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
import tempfile
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

CREATE = {"image": "arkruntime.generate_images", "video": "arkruntime.create_content_generation_task"}
QUERY = "arkruntime.get_content_generation_task"
START_RE = re.compile(r"<!-- ARKCLI_GENERATION:([0-9a-f-]+):START -->")
STATE_START = "<!-- ARKCLI_EXECUTION_STATE:START -->"
STATE_END = "<!-- ARKCLI_EXECUTION_STATE:END -->"


def json_hash(value):
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


JSON_BLOCK_RE = re.compile(r"[ \t]*```json[ \t]*\r?\n(.*?)[ \t]*\r?\n[ \t]*```", re.S)
HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$", re.M)


def request_from_markdown(path):
    """Extract the request body from a Markdown record.

    Prefers a ```json block placed under a heading that mentions the request
    (请求/request), so example blocks elsewhere in the document are not picked
    up by mistake; otherwise falls back to the first ```json block.
    """
    text = Path(path).read_text(encoding="utf-8-sig")
    candidates = []
    for heading in HEADING_RE.finditer(text):
        title = heading.group(1)
        if "请求" not in title and "request" not in title.lower():
            continue
        start = heading.end()
        following = HEADING_RE.search(text, start)
        section = text[start:following.start() if following else len(text)]
        block = JSON_BLOCK_RE.search(section)
        if block:
            candidates.append(block.group(1))
    if not candidates:
        block = JSON_BLOCK_RE.search(text)
        if not block:
            raise ValueError(f"no fenced ```json request block found in {path}")
        candidates.append(block.group(1))
    return json.loads(candidates[0])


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


def atomic_write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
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
                insertion = heading.end() + (next_heading.start() if next_heading else len(self.text) - heading.end())
                self.text = self.text[:insertion].rstrip() + "\n\n" + rendered + "\n\n" + self.text[insertion:].lstrip()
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
        terminal = {"completed", "failed", "cancelled"}
        active = [item["entry"] for item in self.entries.values()
                  if item["entry"].get("status") not in terminal]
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


def invoke(action, body, env):
    cli = shutil.which("arkcli.cmd") or shutil.which("arkcli") or "arkcli"
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    try:
        if os.name == "nt" and cli.lower().endswith((".cmd", ".bat")):
            win_env = env.copy()
            win_env["ARKCLI_FILM_EXECUTABLE"] = cli
            win_env["ARKCLI_FILM_ACTION"] = action
            params_file = Path(tempfile.gettempdir()) / ("arkcli-film-" + uuid.uuid4().hex + ".json")
            params_file.write_bytes(raw.encode("utf-8"))
            win_env["ARKCLI_FILM_PARAMS_FILE"] = str(params_file)
            command = ("[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
                       "$ErrorActionPreference='Stop'; "
                       "$params = [System.IO.File]::ReadAllText($env:ARKCLI_FILM_PARAMS_FILE, [System.Text.Encoding]::UTF8); "
                       "& $env:ARKCLI_FILM_EXECUTABLE api $env:ARKCLI_FILM_ACTION --params $params --format json; "
                       "exit $LASTEXITCODE")
            try:
                proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command], capture_output=True,
                                      text=True, encoding="utf-8", errors="strict", env=win_env, check=False)
            finally:
                try:
                    params_file.unlink()
                except FileNotFoundError:
                    pass
        else:
            proc = subprocess.run([cli, "api", action, "--params", raw, "--format", "json"], capture_output=True,
                                  text=True, encoding="utf-8", errors="strict", env=env, check=False)
    except OSError as exc:
        raise RuntimeError(f"arkcli start failed: {exc}")
    try:
        data = json.loads(proc.stdout)
    except Exception:
        data = None
    if proc.returncode:
        raise RuntimeError(f"{action} exit={proc.returncode}; stdout={proc.stdout}; stderr={proc.stderr}")
    if data is None:
        raise RuntimeError(f"{action} returned non-JSON output: {proc.stdout}")
    return data


def download(url, dest):
    if not isinstance(url, str) or not url.startswith("https://"):
        raise RuntimeError("refusing non-HTTPS or missing output URL")
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = response.read()
    atomic_write_bytes(dest, payload)
    return len(payload)


def save_image_outputs(data, stem, folder, requested_format, entry=None):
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
            atomic_write_bytes(dest, base64.b64decode(raw, validate=True))
        else:
            download(url, dest)
        saved.append(str(dest))
        if entry is not None:
            entry["saved_files"] = list(saved)
    return saved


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
    video_dir = Path(output_dir) if output_dir else ((project / "video") if request_path.parent.name.lower() in ("视频", "video") else request_path.parent)
    dest = video_dir / (request_path.stem + ".mp4")
    download(video_url, dest)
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
        download(tail_url, jpg)
        saved.append(str(jpg))
        entry["saved_files"] = list(saved)
        try:
            from PIL import Image
            png = relay / (request_path.stem + "-L.png")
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


def query_task(task_id, env, entry, ledger, project, request_path):
    try:
        data = invoke(QUERY, {"id": task_id}, env)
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
    if status in ("failed", "cancelled", "download_failed"):
        return 1
    return 2


def outputs_exist(entry):
    paths = entry.get("saved_files")
    return isinstance(paths, list) and bool(paths) and all(Path(path).is_file() for path in paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request_json", nargs="?", type=Path)
    parser.add_argument("--kind", choices=("image", "video"))
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--record-md", type=Path, help="Markdown receiving this generation's prompt and log tables")
    parser.add_argument("--confirm", action="store_true", help="authorize this specific remote generation and its polling/download")
    parser.add_argument("--regenerate", action="store_true", help="explicitly authorize a new paid generation with a previously used identical request")
    parser.add_argument("--resume-task", help="query and download a previously recorded video task without resubmitting")
    parser.add_argument("--resume-record", help="resume local output saving from a recorded synchronous image response")
    args = parser.parse_args()
    if not args.record_md and not args.request_json:
        parser.error("request_json or --record-md is required")
    request_path = args.request_json.resolve() if args.request_json else None
    embedded_body = None
    if request_path is not None and request_path.suffix.lower() == ".md":
        try:
            embedded_body = request_from_markdown(request_path)
        except (OSError, ValueError) as exc:
            parser.error(f"cannot read the request JSON block: {exc}")
        markdown = args.record_md.resolve() if args.record_md else request_path
    else:
        markdown = args.record_md.resolve() if args.record_md else request_path.with_suffix(".md")
    if not markdown.is_file():
        parser.error(f"matching Markdown record is required: {markdown}")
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
        print(f"kind={args.kind} action={CREATE.get(args.kind)} model={body['model']} request_sha256={json_hash(body)}")
        warning = watermark_warning(body)
        if warning:
            print("WARNING: " + warning)
        print("OFFLINE PREVIEW ONLY; no Ark CLI/API call or output download made.")
        return 0

    if not args.resume_task and not args.resume_record and (not request_path or not args.kind):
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

    env = os.environ.copy()
    env.update(ARKCLI_NO_UPDATE_NOTIFIER="1", ARKCLI_CALLER_TYPE="ai_agent", ARKCLI_CALLER_NAME="codex", ARKCLI_SKILL_NAME="arkcli-film")
    project = args.project_root.resolve() if args.project_root else (request_path.parent.parent if request_path and request_path.parent.name.lower() in ("视频", "video") else (request_path.parent if request_path else markdown.parent))

    try:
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
                if shutil.which("arkcli") is None and shutil.which("arkcli.cmd") is None:
                    raise RuntimeError("arkcli/arkcli.cmd was not found on PATH; recorded task is still nonterminal")
                recorded_request = Path(entry["request_file"]) if entry.get("request_file") else request_path
                if recorded_request is None:
                    raise RuntimeError("record has no request_file; supply the original request_json path to resume safely")
                recorded_request = recorded_request.expanduser()
                if not recorded_request.is_absolute():
                    recorded_request = (markdown.parent / recorded_request).resolve()
                if not args.project_root and entry.get("project_root"):
                    project = Path(entry["project_root"])
                result = query_task(args.resume_task, env, entry, ledger, project, recorded_request)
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
                entry["saved_files"] = []
                try:
                    saved = save_image_outputs(entry["response"]["submit_response"], image_request.stem, image_request.parent,
                                               entry.get("request", {}).get("output_format", "png"), entry)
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
                raise RuntimeError(f"previous task may still be active ({active.get('status')}, task_id={active.get('task_id')}); resume it before submitting another generation")

            if shutil.which("arkcli") is None and shutil.which("arkcli.cmd") is None:
                raise RuntimeError("arkcli/arkcli.cmd was not found on PATH")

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
                "request": body,
                "response": None,
                "status": "submitting",
                "return_last_frame": body.get("return_last_frame") is True,
                "saved_files": [],
            }
            ledger.save(entry)
            try:
                submit = invoke(entry["action"], body, env)
                entry["response"] = {"submit_response": submit}
                ledger.save(entry)
                if args.kind == "image":
                    try:
                        saved = save_image_outputs(submit, request_path.stem, request_path.parent, body.get("output_format", "png"), entry)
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

                task_id = first_value(submit, "id")
                if not task_id:
                    entry["status"] = "unknown_or_running"
                    entry["error"] = "submission response has no task id; inspect Ark task list before resubmitting"
                    ledger.save(entry)
                    raise RuntimeError(entry["error"])
                entry["task_id"] = str(task_id)
                entry["status"] = "submitted"
                ledger.save(entry)
                deadline = time.monotonic() + 1800
                while time.monotonic() < deadline:
                    result = query_task(task_id, env, entry, ledger, project, request_path)
                    if result["status"] in ("completed", "failed", "cancelled", "download_failed"):
                        return 0 if result["status"] == "completed" else 1
                    time.sleep(15)
                return 2
            except Exception as exc:
                entry["error"] = str(exc)
                if entry.get("status") == "submitting":
                    entry["status"] = "unknown_or_running"
                ledger.save(entry)
                raise
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
