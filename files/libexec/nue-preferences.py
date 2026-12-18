#!/usr/bin/python3 -I
"""Preview, transfer and undo portable nue preferences."""
import argparse
from contextlib import contextmanager, nullcontext
import copy
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile

LIMIT = 256 * 1024
CATALOG = Path("/usr/local/share/nue/desktop-colors.json")
UNDO = "_nue_preferences_undo"
# nue's built-in launch targets. installed applications are referred to by desktop file id.
PINS = frozenset(("terminal", "files", "system", "projects", "manual", "vm", "tools", "colorways",
                  "status", "shortcuts", "settings", "fetch"))
CURSOR_THEME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")   # an icon theme folder name, never a path
DESKTOP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,200}\.desktop")
LAUNCHERS = 40
# no desktop icons until the user puts some there (ctrl+d in the launcher)
SHORTCUTS = []
FRAMES = ("raised", "boxed", "thin")
PREFIXES = ("default", "ctrl-space", "ctrl-b")
# the wallpaper and the bottom task monitor. a picture is a local file the desktop reads, never runs.
CHOICES = {"wallpaper_filter": ("tones", "lineart", "colors", "original"), "wallpaper_fit": ("contain", "cover"),
           "wallpaper_position": ("center", "left", "right"), "wallpaper_area": ("free", "screen"),
           "monitor": ("full", "compact", "minimal"), "scale": ("auto", "1", "2", "3", "4")}
TERMINAL_PX = (8, 12, 16, 24)
DEFAULTS = {"colorway": "vga", "frame_style": "boxed", "pins": [], "shortcuts": SHORTCUTS,
            "clock": True, "show_manual": False, "work_prefix": "default", "wallpaper": "",
            "wallpaper_filter": "tones", "wallpaper_fit": "cover", "wallpaper_position": "center",
            "wallpaper_area": "free", "monitor": "full", "monitor_shown": False, "scale": "auto",
            "terminal_px": 12, "cursor_theme": "nue", "game_mode": False}
LEGACY = {"colorway": "colorway", "frame_style": "frame-style", "pins": "pins"}


def launcher(name):
    """a built-in name or a desktop file id. never a command line."""
    return isinstance(name, str) and (name in PINS or DESKTOP_ID.fullmatch(name) is not None)


def shortcut_label(label):
    return isinstance(label, str) and 0 < len(label) <= 40 and label.isprintable() and label.strip() == label


def icon(item):
    """a desktop icon: an id and a label, and optionally where it was dragged to."""
    return (isinstance(item, dict) and {"id", "label"} <= set(item) <= {"id", "label", "x", "y"}
            and launcher(item["id"]) and shortcut_label(item["label"])
            and all(type(item.get(axis, 0)) is int and 0 <= item.get(axis, 0) <= 16384 for axis in "xy"))


def picture(path):
    return path == "" or (isinstance(path, str) and path.startswith("/") and len(path) <= 4096
                          and path.isprintable())


def config_dir():
    home = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    return (home if home.is_absolute() else Path.home() / ".config") / "nue"


def read_text(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"expected a regular file at {str(path)!r}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("preferences file changed while opening")
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError(f"preferences file exceeds {LIMIT // 1024} kib")
    return data.decode("utf-8")


def unique_keys(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate keys in preferences JSON")
    return result


def document(path):
    def invalid_number(value):
        raise ValueError(f"unsupported JSON number {value}")

    value = json.loads(read_text(path), object_pairs_hook=unique_keys, parse_constant=invalid_number)
    if not isinstance(value, dict):
        raise ValueError("expected a preferences object")
    return value


def sync_directory(path):
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def write_document(path, value, new=False):
    payload = (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(payload) > LIMIT:
        raise ValueError("preferences and undo would exceed the local file limit")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".nue-preferences-", delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            if new:
                os.link(pending, path)
            else:
                os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)
    sync_directory(path.parent)


class Preferences:
    def __init__(self, palettes, directory=None):
        self.palettes = frozenset(palettes)
        self.directory = config_dir() if directory is None else directory
        self.path = self.directory / "settings.json"

    def valid(self, key, value):
        if key in ("clock", "show_manual", "monitor_shown", "game_mode"):
            return type(value) is bool
        if key == "pins":
            return (isinstance(value, list) and len(value) <= LAUNCHERS
                    and all(launcher(name) for name in value) and len(set(value)) == len(value))
        if key == "shortcuts":
            return (isinstance(value, list) and len(value) <= LAUNCHERS and all(icon(item) for item in value)
                    and len({item["id"] for item in value}) == len(value))
        if key == "wallpaper":
            return picture(value)
        if key == "cursor_theme":
            return isinstance(value, str) and CURSOR_THEME.fullmatch(value) is not None
        if key == "terminal_px":
            return type(value) is int and value in TERMINAL_PX
        if key in CHOICES:
            return isinstance(value, str) and value in CHOICES[key]
        options = {"colorway": self.palettes, "frame_style": FRAMES, "work_prefix": PREFIXES}
        return isinstance(value, str) and value in options[key]

    def current(self):
        try:
            return document(self.path)
        except FileNotFoundError:
            return {}
        except ValueError as error:
            raise ValueError(f"invalid settings.json. original kept ({error})") from error

    def resolved(self, current):
        values, issues = {}, []
        for key, default in DEFAULTS.items():
            if key in current and self.valid(key, current[key]):
                values[key] = current[key]
                continue
            if key in current:
                issues.append(f"invalid {key} in settings.json")
            values[key] = copy.deepcopy(default)
            if key not in LEGACY:
                continue
            try:
                legacy = read_text(self.directory / LEGACY[key]).strip()
                if key == "pins":
                    legacy = list(dict.fromkeys(legacy.split()))
                    if not self.valid(key, legacy):
                        issues.append("invalid entries in legacy pins")
                        legacy = [name for name in legacy if launcher(name)]
                if self.valid(key, legacy):
                    values[key] = legacy
                else:
                    issues.append(f"invalid legacy {LEGACY[key]}")
            except FileNotFoundError:
                pass
            except (OSError, ValueError) as error:
                issues.append(f"legacy {LEGACY[key]} unavailable ({error})")
        if values["cursor_theme"] == "hew":      # the pixel cursors' name before the rename
            values["cursor_theme"] = "nue"
        return values, issues

    def effective(self):
        try:
            current, issues = self.current(), []
        except (OSError, ValueError) as error:
            current, issues = {}, [str(error)]
        values, fields = self.resolved(current)
        return values, issues + fields

    @contextmanager
    def locked(self):
        import fcntl

        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        flags = os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(self.directory / ".preferences.lock", flags, 0o600)
        with os.fdopen(descriptor, "wb") as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                raise ValueError("preferences lock must be a regular file")
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def commit(self, current, changes, undo):
        if undo:
            current[UNDO] = {"previous": {key: current[key] for key in changes if key in current},
                             "missing": [key for key in changes if key not in current], "applied": changes}
        current.update(changes)
        write_document(self.path, current)

    def set(self, changes, *, undo=False):
        self.validate(changes)
        with self.locked():
            current = self.current()
            changed = {key: value for key, value in changes.items()
                       if not self.valid(key, current.get(key)) or current[key] != value}
            if changed:
                self.commit(current, changed, undo)

    def imported(self, path):
        bundle = document(path)
        if set(bundle) != {"schema", "preferences"} or type(bundle["schema"]) is not int or bundle["schema"] != 1:
            raise ValueError("expected a version 1 preferences file")
        return self.validate(bundle["preferences"])

    def validate(self, values):
        if not isinstance(values, dict) or not values:
            raise ValueError("preferences must contain supported fields")
        for key, value in values.items():
            if key not in DEFAULTS or not self.valid(key, value):
                raise ValueError(f"invalid or unsupported preference {key!r}")
        return values

    def transfer(self, changes, apply=False):
        with self.locked() if apply else nullcontext():
            current = self.current()
            effective, _ = self.resolved(current)
            changed = {key: value for key, value in changes.items() if value != effective[key]}
            if changed:
                for key, value in sorted(changed.items()):
                    print(f"{key}  {json.dumps(effective[key])} -> {json.dumps(value)}")
            else:
                print("no effective changes")
            if apply and changed:
                self.commit(current, changed, True)
                print("saved. restart desk or start a fresh work session to load every setting")

    def undo(self):
        with self.locked():
            current = self.current()
            entry = current.get(UNDO)
            if entry is None:
                raise ValueError("no preferences change to undo")
            if not isinstance(entry, dict):
                raise ValueError("invalid undo entry. settings kept")
            previous, missing, applied = (entry.get(key) for key in ("previous", "missing", "applied"))
            if (not isinstance(previous, dict) or not isinstance(missing, list) or not isinstance(applied, dict)
                    or not all(isinstance(key, str) for key in missing)
                    or set(previous) & set(missing) or set(previous) | set(missing) != set(applied)
                    or not applied or not set(applied) <= DEFAULTS.keys()):
                raise ValueError("invalid undo entry. settings kept")
            if any(not self.valid(key, current.get(key)) or not self.valid(key, value) or current[key] != value
                   for key, value in applied.items()):
                raise ValueError("an affected setting changed since import. settings kept")
            del current[UNDO]
            for key in missing:
                current.pop(key, None)
            current.update(previous)
            write_document(self.path, current)
        print("preferences restored. restart desk or start a fresh work session")

    def repair(self):
        with self.locked():
            try:
                self.current()
            except ValueError:
                if not stat.S_ISREG(self.path.lstat().st_mode):
                    raise ValueError("settings.json must be a regular file to preserve it")
                saved = self.path.with_name(f"settings.invalid-{secrets.token_hex(6)}.json")
                os.link(self.path, saved)
                sync_directory(self.directory)
                write_document(self.path, {})
                print(f"original saved at {str(saved)!r}. using defaults and legacy files")
                return
        raise ValueError("settings.json is valid. reset a field individually")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("status", help="show effective settings and malformed values")
    commands.add_parser("undo", help="restore the previous import or field reset")
    commands.add_parser("repair", help="preserve a malformed settings file and start with defaults")
    commands.add_parser("work-prefix", help="show the effective terminal prefix")
    for action in ("export", "preview", "apply"):
        command = commands.add_parser(action)
        command.add_argument("file", type=Path)
    commands.add_parser("reset", help="reset one field with undo").add_argument("field", choices=DEFAULTS)
    args = parser.parse_args(argv)
    # A prefix lookup does not depend on the desktop catalog.
    palettes = () if args.action == "work-prefix" else document(CATALOG)["themes"]
    preferences = Preferences(palettes)
    if args.action == "work-prefix":
        try:
            prefix = preferences.current().get("work_prefix")
        except (OSError, ValueError):
            prefix = None
        print(prefix if preferences.valid("work_prefix", prefix) else "default")
    elif args.action in ("status", "export"):
        values, issues = preferences.effective()
        for issue in issues:
            print(f"nue-preferences: {issue}", file=sys.stderr)
        bundle = {"schema": 1, "preferences": values}
        if args.action == "status":
            print(json.dumps(bundle, indent=2))
        else:
            write_document(args.file, bundle, new=True)
            print(f"saved preferences to {str(args.file)!r}")
    elif args.action in ("preview", "apply"):
        preferences.transfer(preferences.imported(args.file), apply=args.action == "apply")
    elif args.action == "reset":
        preferences.set({args.field: DEFAULTS[args.field]}, undo=True)
        print(f"reset {args.field}. use nue-preferences undo to restore it")
    elif args.action == "repair":
        preferences.repair()
    else:
        preferences.undo()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyError, OSError, ValueError) as error:
        sys.exit(f"nue-preferences: {error}")
