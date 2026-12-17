#!/usr/bin/env python3
"""Write a UTF-8 source text file to a project Markdown path without lossy recoding."""
import argparse
import os
import re
import sys
import uuid
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="UTF-8 text file containing the complete Markdown")
    parser.add_argument("destination", type=Path, help="project Markdown file to replace")
    parser.add_argument("--allow-suspicious-text", action="store_true", help="allow replacement characters or runs of three or more question marks")
    args = parser.parse_args()

    try:
        raw = args.source.read_bytes()
        text = raw.decode("utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        parser.error(f"source must be readable strict UTF-8: {exc}")
    if text.startswith("\ufeff"):
        parser.error("source contains a UTF-8 BOM; save it as UTF-8 without BOM")
    suspicious = []
    if "\ufffd" in text:
        suspicious.append("Unicode replacement character U+FFFD")
    if re.search(r"(?<!\\)\?{3,}", text):
        suspicious.append("a run of three or more question marks")
    if suspicious and not args.allow_suspicious_text:
        parser.error("suspicious text detected (" + ", ".join(suspicious) + "); recover the source or inspect it, then pass --allow-suspicious-text only if intentional")

    destination = args.destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temp.open("wb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        if temp.read_bytes().decode("utf-8", errors="strict") != text:
            raise RuntimeError("UTF-8 read-back did not match source")
        os.replace(str(temp), str(destination))
    except Exception as exc:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
        print(f"write failed: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {destination} as UTF-8 without BOM ({len(raw)} source bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
