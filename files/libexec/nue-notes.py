#!/usr/bin/python3 -I
"""Edit a private project note through a temporary copy."""
import fcntl
import os
from pathlib import Path
from runpy import run_path
import shlex
import subprocess
import sys
import tempfile

read_note = run_path(str(Path(__file__).resolve().parents[1] / "bin/nue-export"))["read_note"]


def previous(path):
    try:
        return read_note(path)
    except FileNotFoundError:
        return None


def edit_note(path, storage, ask):
    if not sys.stdin.isatty():
        raise ValueError("edit a project note from a terminal")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    original = previous(path)
    print(f"project note at {str(path)!r}\n{storage}", flush=True)
    editor = shlex.split(os.environ.get("VISUAL") or os.environ.get("EDITOR") or "nano")
    if not editor:
        raise ValueError("choose a local editor with VISUAL or EDITOR")
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".note-edit-") as scratch:
        draft = Path(scratch) / "note.txt"
        draft.write_bytes(original or b"")
        try:
            exit_status = subprocess.run([*editor, draft], check=False).returncode
        except FileNotFoundError as error:
            raise ValueError(f"editor unavailable: {editor[0]!r}") from error
        if exit_status:
            print("note unchanged")
            return
        updated = read_note(draft)
        if updated == (original or b"") or ask("type save to keep the edited note > ") != "save":
            print("note unchanged")
            return
        with (path.parent / ".note.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if previous(path) != original:
                raise ValueError("the note changed during editing. reopen it to keep the current version")
            staged = Path(scratch) / "confirmed"
            descriptor = os.open(staged, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(updated)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(staged, path)
            parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
    print("note saved")
