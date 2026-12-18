#!/usr/bin/python3 -I
"""clipboard history for super+v. `wl-paste --type text --watch nue-clips.py store` adds each copied text.
kept only in the session's runtime folder (memory, gone at sign out), readable by the account alone. text a password
manager marks as sensitive is never kept."""
import json
import os
from pathlib import Path
import sys

LIMIT, LARGEST = 30, 100_000   # entries kept, and the longest text kept, in characters


def path():
    return Path(os.environ.get("XDG_RUNTIME_DIR") or "/nonexistent") / "nue-clips.json"


def entries():
    try:
        value = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def save(items):
    target = path()
    if not target.parent.is_dir():
        return
    temporary = target.with_suffix(".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(items[:LIMIT], file)
    os.replace(temporary, target)


def store(text, state=""):
    """newest first, no repeats, nothing blank, sensitive or huge."""
    if state == "sensitive" or not text.strip() or len(text) > LARGEST:
        return
    save([text] + [item for item in entries() if item != text])


def remove(text):
    save([item for item in entries() if item != text])


def clear():
    save([])


if __name__ == "__main__":
    if sys.argv[1:] == ["clear"]:   # the panic key
        clear()
        raise SystemExit
    if sys.argv[1:] != ["store"]:
        raise SystemExit("usage: nue-clips.py store < text | nue-clips.py clear")
    store(sys.stdin.read(LARGEST + 1), os.environ.get("CLIPBOARD_STATE", ""))
