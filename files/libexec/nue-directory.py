#!/usr/bin/python3 -I
"""Read local directory batches away from the graphical event loop."""
import codecs
import os
from pathlib import Path
from queue import Empty, Full, Queue
import shutil
import stat
import threading
import time

BATCH_SIZE = 128
PREVIEW_BYTES = 64 * 1024


def preview_text(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("select a regular file for preview")
        data = stream.read(PREVIEW_BYTES + 1)
    truncated = len(data) > PREVIEW_BYTES
    try:
        decoder = codecs.getincrementaldecoder("utf-8")()
        text = decoder.decode(data[:PREVIEW_BYTES], final=not truncated)
    except UnicodeError as error:
        raise ValueError("text preview supports plain UTF-8 files") from error
    if any(ord(char) < 32 and char not in "\t\n\r" or char == "\x7f" for char in text):
        raise ValueError("text preview supports plain UTF-8 files")
    readable = "".join(char if char in "\n\t\r" or char.isprintable() else f"\\u{ord(char):04x}" for char in text)
    return readable, truncated


class Scan:
    def __init__(self, path, show_hidden):
        self.path = path
        self.show_hidden = show_hidden
        self.events = Queue(maxsize=4)
        self.canceled = threading.Event()

    def send(self, kind, payload):
        while not self.canceled.is_set():
            try:
                self.events.put((kind, payload), timeout=0.05)
                return
            except Full:
                pass


class DirectoryLoader:
    def __init__(self):
        self.requests = Queue(maxsize=1)
        self.current = None
        threading.Thread(target=self.run, daemon=True).start()

    def cancel(self):
        if self.current is not None:
            self.current.canceled.set()

    def start(self, path, show_hidden):
        self.cancel()
        try:
            self.requests.get_nowait()
        except Empty:
            pass
        self.current = Scan(path, show_hidden)
        self.requests.put_nowait(self.current)
        return self.current

    def close(self):
        self.cancel()
        try:
            self.requests.get_nowait()
        except Empty:
            pass
        self.requests.put_nowait(None)

    def run(self):
        while (scan := self.requests.get()) is not None:
            if not scan.canceled.is_set():
                read_directory(scan)


def read_directory(job):
    batch = []
    skipped = 0
    try:
        path = job.path.resolve()
        with os.scandir(path) as entries:
            job.send("start", path)
            for entry in entries:
                if job.canceled.is_set():
                    return
                if not job.show_hidden and entry.name.startswith("."):
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                    stamp = time.strftime("%y-%m-%d  %H:%M", time.localtime(info.st_mtime))
                except (OSError, OverflowError, ValueError):
                    skipped += 1
                    continue
                kind = ("dir" if stat.S_ISDIR(info.st_mode) else
                        "file" if stat.S_ISREG(info.st_mode) else
                        "link" if stat.S_ISLNK(info.st_mode) else "device")
                size = f"{info.st_size:,}" if kind == "file" else ""
                batch.append((entry.name, kind, size, stamp, Path(entry.path)))
                if len(batch) == BATCH_SIZE:
                    job.send("entries", batch)
                    batch = []
        if batch:
            job.send("entries", batch)
        job.send("complete", skipped)
    except (OSError, RuntimeError, ValueError) as error:
        job.send("error", str(error))
        return
    if job.canceled.is_set():
        return
    try:
        space = f"{shutil.disk_usage(path).free // (1024 * 1024):,} mib free"
    except OSError:
        space = "space unavailable"
    job.send("space", space)
