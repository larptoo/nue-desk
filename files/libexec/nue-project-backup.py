"""Store and recover one project with a separately recorded archive digest."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import stat
import tarfile
import tempfile

LIBEXEC = Path(__file__).resolve().parent
MAX_BYTES = 512 * 1024 * 1024
MAX_MEMBERS = 6000
MAX_ARCHIVE = MAX_BYTES + MAX_MEMBERS * 4096
SAVED_RESULT = re.compile(r"state/results/[0-9]{8}t[0-9]{6}z-[0-9a-f]{8}\.json")
SHA256 = re.compile(r"[a-f0-9]{64}")


def member_parts(name):
    parts = name.split("/")
    if len(parts) > 64 or any(part in ("", ".", "..") or "\\" in part for part in parts):
        raise ValueError(f"unsupported backup path: {name!r}")
    return parts


def pack_info(name, size=0, directory=False):
    info = tarfile.TarInfo(name)
    info.size = size
    info.mode = 0o700 if directory else 0o600
    info.type = tarfile.DIRTYPE if directory else tarfile.REGTYPE
    return info


class Backup:
    def __init__(self, archive):
        self.archive = archive
        self.members = 0
        self.size = 0

    def add(self, item, stream=None):
        member_parts(item.name)
        self.members += 1
        self.size += item.size
        if self.members > MAX_MEMBERS or self.size > MAX_BYTES:
            raise ValueError("project backup exceeds 6000 entries or 512 mib")
        self.archive.addfile(item, stream)

    def regular(self, parent, name, target, optional=False):
        flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
        try:
            descriptor = os.open(name, flags, dir_fd=parent)
        except FileNotFoundError:
            if optional:
                return
            raise
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError(f"project backup requires a regular file: {target!r}")
            self.add(pack_info(target, before.st_size), stream)
            after = os.fstat(stream.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError(f"file changed during backup: {target!r}")

    def project(self, folder):
        # An open directory anchors each file read. Reject links and special
        # entries rather than producing a backup with unexplained omissions.
        def walk_error(error):
            raise error

        self.add(pack_info("files", directory=True))
        for base, folders, files, directory in os.fwalk(folder, onerror=walk_error):
            relative = Path("files") / Path(base).relative_to(folder)
            for name in sorted(folders):
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if not stat.S_ISDIR(info.st_mode):
                    raise ValueError(f"project backup requires an ordinary directory: {str(relative / name)!r}")
                self.add(pack_info((relative / name).as_posix(), directory=True))
            for name in sorted(files):
                self.regular(directory, name, (relative / name).as_posix())

    def state(self, path):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        try:
            directory = os.open(path, flags)
        except FileNotFoundError:
            return
        try:
            self.regular(directory, "note.txt", "state/note.txt", optional=True)
            try:
                results = os.open("results", flags, dir_fd=directory)
            except FileNotFoundError:
                return
            try:
                for name in sorted(os.listdir(results)):
                    target = f"state/results/{name}"
                    if SAVED_RESULT.fullmatch(target):
                        self.regular(results, name, target)
            finally:
                os.close(results)
        finally:
            os.close(directory)

    def json(self, name, value):
        payload = (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
        self.add(pack_info(name, len(payload)), io.BytesIO(payload))


def transfer_document():
    preferences = run_path(str(LIBEXEC / "nue-preferences.py"))
    catalog = LIBEXEC.parent / "share/nue/desktop-colors.json"
    values, issues = preferences["Preferences"](preferences["document"](catalog)["themes"]).effective()
    if issues:
        raise ValueError("review nue-preferences status before making a project backup")
    return {"schema": 1, "preferences": values}


def create(name, folder, state, archive):
    parent = archive.parent.resolve(strict=True)
    target = parent / archive.name
    if target.is_relative_to(folder) or folder in (Path("/"), Path.home().resolve()):
        raise ValueError("choose a project folder and place its backup outside that folder")
    if archive.suffix != ".tar" or target.exists() or target.is_symlink():
        raise ValueError("choose a new .tar file")
    mode = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(parent, mode)
    helpers = run_path(str(LIBEXEC.parent / "bin/nue-export"))
    try:
        print(helpers["storage"](directory))
        with tempfile.TemporaryDirectory(dir=parent, prefix=".nue-backup-") as scratch:
            pending = Path(scratch) / "backup.tar"
            with pending.open("xb") as output:
                os.fchmod(output.fileno(), 0o600)
                with tarfile.open(mode="w", fileobj=output) as payload:
                    backup = Backup(payload)
                    backup.json("manifest.json", {"schema": 1, "project": name})
                    backup.json("preferences.json", transfer_document())
                    backup.project(folder)
                    backup.state(state)
                output.flush()
                os.fsync(output.fileno())
            if pending.stat().st_size > MAX_ARCHIVE:
                raise ValueError("backup archive exceeds its size limit")
            with pending.open("rb") as completed:
                digest = hashlib.file_digest(completed, "sha256").hexdigest()
            helpers["rename_new"](directory, str(pending), archive.name)
            os.fsync(directory)
        print(f"backup written to {str(target)!r}")
        print(f"sha256  {digest}")
    finally:
        os.close(directory)


def checked_members(archive):
    seen = set()
    size = 0
    for item in archive:
        parts = member_parts(item.name)
        if item.name in seen or len(seen) >= MAX_MEMBERS:
            raise ValueError("duplicate backup member or too many entries")
        seen.add(item.name)
        size += item.size
        if size > MAX_BYTES or item.size < 0:
            raise ValueError("backup payload exceeds its size limit")
        regular = item.type == tarfile.REGTYPE
        project = parts[0] == "files"
        metadata = item.name in {"manifest.json", "preferences.json", "state/note.txt"} or SAVED_RESULT.fullmatch(item.name)
        if not ((project and (regular or item.isdir())) or (metadata and regular)):
            raise ValueError(f"unsupported backup member: {item.name!r}")
        if item.isdir() and item.size:
            raise ValueError("unexpected directory payload")
        if item.name in {"manifest.json", "preferences.json"} and item.size > 256 * 1024:
            raise ValueError("backup metadata exceeds its size limit")
        yield item
    if not {"manifest.json", "preferences.json", "files"}.issubset(seen):
        raise ValueError("backup is missing its manifest, preferences or project directory")


def extract(path, digest, folder):
    if not SHA256.fullmatch(digest):
        raise ValueError("provide the independently recorded lowercase sha256")
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags), "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_ARCHIVE:
            raise ValueError("expected a regular, bounded project archive")
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError("backup sha256 differs from the recorded digest")
        source.seek(0)
        with tarfile.open(mode="r:", fileobj=source) as archive:
            for item in checked_members(archive):
                output = folder / item.name
                if item.isdir():
                    output.mkdir(mode=0o700, parents=True, exist_ok=True)
                    continue
                output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as stream, archive.extractfile(item) as content:
                    shutil.copyfileobj(content, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
        source.seek(0)
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError("backup changed during restoration")
    if not (folder / "files").is_dir():
        raise ValueError("backup project must be a directory")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if (not isinstance(manifest, dict) or set(manifest) != {"schema", "project"}
            or type(manifest["schema"]) is not int or manifest["schema"] != 1
            or not isinstance(manifest["project"], str)):
        raise ValueError("unsupported backup manifest")
    return manifest["project"]


def publish(new, target):
    helpers = run_path(str(LIBEXEC.parent / "bin/nue-export"))
    # Both staging layouts place the temporary directory beside the target.
    directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        helpers["rename_new"](directory, str(new), target.name)
        os.fsync(directory)
    finally:
        os.close(directory)


def restore(path, target, digest, store, data_directory, validate_name, validate_directory):
    target = target.parent.resolve(strict=True) / target.name
    registered = validate_directory(str(target / "files"))
    if target.exists() or target.is_symlink():
        raise ValueError("choose a new destination directory")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".nue-restore-") as scratch:
        staging = Path(scratch) / "verified"
        staging.mkdir(mode=0o700)
        name = validate_name(extract(path, digest, staging))
        state = data_directory(name)
        with store.edit() as record:
            if name in record["projects"] or state.exists() or state.is_symlink():
                raise ValueError(f"project or saved state already exists for {name!r}")
            if (staging / "state").is_dir():
                state.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=state.parent, prefix=".nue-state-") as saved:
                    gathered = Path(saved) / "state"
                    shutil.copytree(staging / "state", gathered)
                    for base, _, files, directory in os.fwalk(gathered, topdown=False):
                        for item in files:
                            with (Path(base) / item).open("rb") as stream:
                                os.fsync(stream.fileno())
                        os.fsync(directory)
                    publish(staging, target)
                    publish(gathered, state)
            else:
                publish(staging, target)
            record["projects"][name] = registered
    print(f"restored {name!r} to {str(target / 'files')!r}")
    print(f"review desktop preferences with nue-preferences preview {str(target / 'preferences.json')!r}")
