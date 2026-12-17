#!/usr/bin/python3 -I
"""Store bounded, explicitly selected inspection results in the user's project state."""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile

LIMIT = 2 * 1024 * 1024
MAX_RESULTS = 24
IDENTIFIER = re.compile(r"[0-9]{8}t[0-9]{6}z-[0-9a-f]{8}")


def safe_text(text):
    return "".join(char if char == "\n" or char.isprintable() else f"\\u{ord(char):04x}" for char in text)


class Results:
    def __init__(self, project_data):
        self.directory = Path(project_data) / "results"

    def path(self, ident):
        if not IDENTIFIER.fullmatch(ident):
            raise ValueError("use a result id from nue-project results")
        return self.directory / f"{ident}.json"

    def list(self):
        return sorted((item.stem for item in self.directory.glob("*.json")
                       if IDENTIFIER.fullmatch(item.stem)), reverse=True)

    def save(self, report):
        payload = (json.dumps({"schema": 1, **report}, ensure_ascii=False, indent=2) + "\n").encode()
        if len(payload) > LIMIT:
            raise ValueError("inspection result is too large to save")
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")
        ident = stamp + "-" + secrets.token_hex(4)
        with (self.directory / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if len(self.list()) >= MAX_RESULTS:
                raise ValueError(f"project has {MAX_RESULTS} saved results. remove a result before saving more")
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix=".result-", delete=False) as output:
                pending = Path(output.name)
                try:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                    os.link(pending, self.path(ident))
                finally:
                    pending.unlink(missing_ok=True)
            directory = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        return ident

    def remove(self, ident, missing_ok=False):
        self.path(ident).unlink(missing_ok=missing_ok)

    def render(self, ident):
        descriptor = os.open(self.path(ident), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("result must be a regular file")
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("saved result exceeds the size limit")
        try:
            result = json.loads(data)
            if result["schema"] != 1:
                raise ValueError("unsupported result schema")
            body = result["output"]
            summary = "\n".join(f"{label}  {result[key]}" for label, key in (
                ("input", "input"), ("sha256", "sha256"), ("bytes", "bytes"), ("action", "action"),
                ("tool", "tool"), ("package version", "package_version"), ("elapsed ms", "elapsed_ms"),
                ("outcome", "outcome"), ("exit status", "exit_status"),
            ))
            return safe_text(f"{summary}\n\n{body}\n")
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("invalid saved inspection result") from error
