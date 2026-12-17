#!/usr/bin/python3 -I
"""Choose local nue projects and remember them only by preference."""
import argparse
from contextlib import contextmanager
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
from runpy import run_path
import stat
import sys
import tarfile
import tempfile

LIMIT = 128 * 1024


def local_dir(variable, fallback):
    configured = Path(os.environ.get(variable, ""))
    return configured if configured.is_absolute() else Path.home() / fallback


def project_data(name):
    identity = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return local_dir("XDG_STATE_HOME", ".local/state") / "nue/project-data" / identity


def active_project(explicit=None):
    name = explicit if explicit is not None else os.environ.get("NUE_PROJECT_NAME")
    if not name or name not in Projects().read()["projects"]:
        raise ValueError("open a saved project or choose one with --project NAME")
    return name


def project_name(name):
    if not name or len(name) > 64 or name != name.strip() or not name.isprintable():
        raise ValueError("use a printable project name of 1–64 characters")
    return name


def directory_name(path):
    if not path or not path.isprintable() or not Path(path).is_absolute():
        raise ValueError("use an absolute project directory without control characters")
    return path


def existing_directory(path):
    try:
        folder = Path(path).expanduser().resolve(strict=True)
        if folder.is_dir() and os.access(folder, os.R_OK | os.X_OK):
            return directory_name(str(folder))
    except (OSError, RuntimeError):
        pass
    raise ValueError(f"project directory is unavailable: {path!r}")


def initial_record():
    return {"schema": 1, "projects": {}, "resume": False, "quiet": False, "last": None}


class Projects:
    def __init__(self):
        self.path = local_dir("XDG_STATE_HOME", ".local/state") / "nue/projects.json"

    def read(self):
        try:
            descriptor = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return initial_record()
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("project settings must be a regular file")
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("project settings are too large")
        try:
            record = json.loads(data)
            if (not isinstance(record, dict) or record.get("schema") != 1
                    or not isinstance(record.get("projects"), dict)
                    or type(record.get("resume")) is not bool or type(record.get("quiet")) is not bool):
                raise ValueError("invalid project settings")
            for name, folder in record["projects"].items():
                project_name(name)
                directory_name(folder)
            last = record.get("last")
            if last is not None and (not isinstance(last, str) or last not in record["projects"]):
                raise ValueError("unknown last project")
            return record
        except (TypeError, ValueError, AttributeError) as error:
            raise ValueError(f"invalid project settings at {str(self.path)!r}. original kept") from error

    @contextmanager
    def edit(self):
        parent = self.path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(parent / "projects.lock", flags, 0o600)
        with os.fdopen(descriptor, "wb") as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                raise ValueError("project lock must be a regular file")
            fcntl.flock(lock, fcntl.LOCK_EX)
            record = self.read()
            previous = copy.deepcopy(record)
            yield record
            if record == previous:
                return
            payload = (json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
            if len(payload) > LIMIT:
                raise ValueError("project settings are too large")
            with tempfile.NamedTemporaryFile(dir=parent, prefix=".projects-", delete=False) as output:
                temporary = Path(output.name)
                try:
                    output.write(payload)
                    output.flush()
                    os.fsync(output.fileno())
                    os.replace(temporary, self.path)
                finally:
                    temporary.unlink(missing_ok=True)
            descriptor = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def remember(self, name, stored_path):
        with self.edit() as record:
            if record["resume"] and record["projects"].get(name) == stored_path:
                record["last"] = name


def profile():
    try:
        return json.loads(Path("/etc/nue/build.json").read_text(encoding="utf-8"))["profile"]
    except (KeyError, OSError, TypeError, ValueError):
        return "unknown"


def ask(prompt):
    if not sys.stdin.isatty():
        raise ValueError("open the project chooser from a terminal")
    print(prompt, end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().rstrip("\r\n")


def choose(projects):
    if not projects:
        print("no saved projects. add one with nue-project add NAME DIRECTORY", file=sys.stderr)
        return None
    names = sorted(projects, key=str.casefold)
    for index, name in enumerate(names, 1):
        print(f"{index:3d}  {name}   {projects[name]}", file=sys.stderr)
    answer = ask("project number, or enter to cancel > ").strip()
    if not answer:
        return None
    if not answer.isascii() or not answer.isdigit() or len(answer) > 6 or not 1 <= int(answer) <= len(names):
        raise ValueError("choose a project number from the list")
    return names[int(answer) - 1]


def resolve(store, record, name, active_profile):
    if name not in record["projects"]:
        raise ValueError(f"unknown project: {name!r}. run nue-project list")
    registered = record["projects"][name]
    try:
        folder = existing_directory(registered)
    except ValueError as error:
        print(error, file=sys.stderr)
        replacement = ask("folder for this session, or enter to cancel > ")
        if not replacement:
            return None
        return existing_directory(replacement)
    if active_profile == "personal" and record["resume"] and record["last"] != name:
        store.remember(name, registered)
    return folder


def launch(store, argv):
    parser = argparse.ArgumentParser(prog="nue-project", add_help=False)
    approaches = parser.add_mutually_exclusive_group()
    approaches.add_argument("--project")
    approaches.add_argument("--projects", action="store_true")
    approaches.add_argument("--fresh", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    try:
        record = store.read()
    except (OSError, ValueError) as error:
        if args.project is not None or args.projects:
            raise
        print(f"nue-project: {error}. starting with defaults", file=sys.stderr)
        record = initial_record()
    active_profile = profile()
    name = args.project
    if args.projects:
        name = choose(record["projects"])
        if name is None:
            return 3
    if name is None and not args.fresh and active_profile == "personal" and record["resume"]:
        name = record["last"]
    folder = ""
    if name is not None:
        folder = resolve(store, record, name, active_profile)
        if folder is None:
            return 3
    print(int(args.quiet or record["quiet"]), name or "", folder, sep="\t")
    return 0


def main(argv):
    store = Projects()
    if argv[:1] == ["_launch"]:
        return launch(store, argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    add = commands.add_parser("add", help="register a named project folder")
    add.add_argument("name")
    add.add_argument("directory")
    move = commands.add_parser("move", help="change the saved folder for a project")
    move.add_argument("name")
    move.add_argument("directory")
    commands.add_parser("list", help="list local projects and their folders")
    settings = commands.add_parser("set", help="change a manager startup preference")
    settings.add_argument("setting", choices=("resume", "quiet"))
    settings.add_argument("value", choices=("on", "off"))
    listing = commands.add_parser("results", help="list inspection results for a project")
    listing.add_argument("--project")
    notes = commands.add_parser("notes", help="edit or locate the project's note")
    notes.add_argument("--project")
    notes.add_argument("--path", action="store_true", help="show the note path without writing")
    export = commands.add_parser("export", help="preview and export one project note or saved result")
    export.add_argument("destination", type=Path)
    export.add_argument("--project")
    export.add_argument("--result", help="choose a saved result id instead of the project note")
    export.add_argument("--dry-run", action="store_true", help="preview without writing")
    backup = commands.add_parser("backup", help="save one project, notes, results and portable preferences to a new .tar")
    backup.add_argument("archive", type=Path)
    backup.add_argument("--project")
    restore = commands.add_parser("restore", help="verify and register a project from a backup in a new directory")
    restore.add_argument("archive", type=Path)
    restore.add_argument("directory", type=Path)
    restore.add_argument("--sha256", required=True, help="digest independently recorded when making the backup")
    for command, help_text in (("show-result", "read a saved result"),
                               ("remove-result", "remove one saved result")):
        result = commands.add_parser(command, help=help_text)
        result.add_argument("id")
        result.add_argument("--project")
    clear = commands.add_parser("clear-results", help="clear a project's saved results after confirmation")
    clear.add_argument("--project")
    args = parser.parse_args(argv)
    if args.action in {"add", "move"}:
        name = project_name(args.name)
        folder = existing_directory(args.directory)
        with store.edit() as record:
            if args.action == "add" and name in record["projects"]:
                raise ValueError(f"project {name!r} already exists")
            if args.action == "move" and name not in record["projects"]:
                raise ValueError(f"unknown project: {name!r}")
            record["projects"][name] = folder
        print(f"saved {name}   {folder}")
    elif args.action == "list":
        for name, folder in sorted(store.read()["projects"].items(), key=lambda pair: pair[0].casefold()):
            print(f"{name}   {folder}")
    elif args.action == "set":
        if args.setting == "resume" and args.value == "on" and profile() != "personal":
            raise ValueError("automatic project resume is available on nue personal")
        with store.edit() as record:
            record[args.setting] = args.value == "on"
            if args.setting == "resume" and args.value == "off":
                record["last"] = None
    elif args.action == "notes":
        name = active_project(args.project)
        path = project_data(name) / "note.txt"
        if args.path:
            print(path)
        else:
            labels = {"live": "live home resets at reboot. export the note to keep it",
                      "personal": "saved in your personal state directory"}
            note = run_path(str(Path(__file__).with_name("nue-notes.py")))["edit_note"]
            note(path, labels.get(profile(), "storage durability unknown"), ask)
    elif args.action == "export":
        name = active_project(args.project)
        data = project_data(name)
        export = run_path(str(Path(__file__).resolve().parents[1] / "bin/nue-export"))
        if args.result is None:
            export["export_text"]("note.txt", export["read_note"](data / "note.txt"),
                                  args.destination, args.dry_run)
        else:
            history = run_path(str(Path(__file__).with_name("nue-results.py")))
            text = history["Results"](data).render(args.result).encode("utf-8")
            export["export_text"](f"result-{args.result}.txt", text, args.destination,
                                  args.dry_run, limit=history["LIMIT"])
    elif args.action in {"backup", "restore"}:
        backup = run_path(str(Path(__file__).with_name("nue-project-backup.py")))
        if args.action == "backup":
            name = active_project(args.project)
            folder = Path(existing_directory(store.read()["projects"][name]))
            backup["create"](name, folder, project_data(name), args.archive)
        else:
            backup["restore"](args.archive, args.directory, args.sha256, store, project_data,
                              project_name, directory_name)
    else:
        name = active_project(args.project)
        results = run_path(str(Path(__file__).with_name("nue-results.py")))["Results"](project_data(name))
        if args.action == "results":
            for ident in results.list():
                print(ident)
        elif args.action == "show-result":
            print(results.render(args.id), end="")
        elif args.action == "remove-result":
            results.remove(args.id)
        else:
            ids = results.list()
            if ids and ask(f"remove {len(ids)} results for {name}? type clear > ") == "clear":
                for ident in ids:
                    results.remove(ident, missing_ok=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
    except (AttributeError, EOFError, OSError, ValueError, tarfile.TarError) as error:
        sys.exit(f"nue-project: {error}")
