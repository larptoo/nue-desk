#!/usr/bin/python3 -I
"""the security tools menu for labwc: installed programs grouped the way pentoo groups them, read from portage's
own records. each opens in a terminal that stays open, so usage text and results can be read and the shell used."""
from pathlib import Path
import re
import sys
from xml.sax.saxutils import quoteattr

PKG = Path("/var/db/pkg")
# pentoo's meta packages, pentoo/pentoo-NAME, each pulls in one kind of tool. these hold the system, not tools
SKIP = {"core", "desktop", "system", "installer", "livecd", "cinnamon", "opencl", "misc"}
# without pentoo's meta packages, as on plain gentoo: whole portage categories
CATEGORIES = {"net-analyzer": "network analysis", "net-wireless": "wireless", "app-forensics": "forensics",
              "app-exploits": "exploits", "app-fuzz": "fuzzers", "net-proxy": "proxies"}
# everyday system packages filed under those categories, not tools
PLUMBING = {"net-wireless/bluez", "net-wireless/wpa_supplicant", "net-wireless/iwd", "net-wireless/iw",
            "net-wireless/wireless-tools", "net-wireless/wireless-regdb", "net-wireless/crda"}
BINS = ("/usr/bin/", "/usr/sbin/", "/bin/", "/sbin/", "/opt/bin/")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}")
ATOM = re.compile(r"[<>=~!]*([A-Za-z0-9][\w+.-]*/[A-Za-z0-9][\w+]*(?:-(?!\d)[\w+]*)*)")
CHUNK = 30   # items per menu before it splits by letter, so a menu fits the screen


def installed(root=PKG):
    """{category/name: record folder} for every installed package."""
    found = {}
    for record in sorted(root.glob("*/*")):
        match = re.fullmatch(r"(.+?)-\d[^-]*(?:-r\d+)?", record.name)
        if match and record.is_dir():
            found[f"{record.parent.name}/{match.group(1)}"] = record
    return found


def programs(record):
    """the programs a package installed into a bin folder."""
    names = set()
    try:
        lines = (record / "CONTENTS").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return names
    for line in lines:
        kind, _, rest = line.partition(" ")
        if kind in ("obj", "sym"):
            path = rest.split(" -> ")[0].rsplit(" ", 2)[0] if kind == "obj" else rest.split(" -> ")[0]
            folder, _, name = path.rpartition("/")
            if folder + "/" in BINS and NAME.fullmatch(name):
                names.add(name)
    return names


def groups(root=PKG):
    """{group: sorted programs}, from pentoo's meta packages when present, else from portage categories."""
    packages = installed(root)
    found = {}
    for atom, record in packages.items():
        group = atom.removeprefix("pentoo/pentoo-")
        if atom.startswith("pentoo/pentoo-") and group not in SKIP:
            try:
                wanted = (record / "RDEPEND").read_text(encoding="utf-8", errors="replace").split()
            except OSError:
                continue
            for token in wanted:
                match = None if token.startswith("!") else ATOM.match(token)   # ! marks a blocker
                if match and not match.group(1).startswith("pentoo/") and match.group(1) in packages:
                    found.setdefault(group, set()).update(programs(packages[match.group(1)]))
    if not found:
        for atom, record in packages.items():
            label = CATEGORIES.get(atom.split("/")[0])
            if label and atom not in PLUMBING:
                found.setdefault(label, set()).update(programs(record))
    return {group: sorted(names, key=str.lower) for group, names in sorted(found.items()) if names}


def item(name):
    command = f"foot -a nue-tool -T {name} bash -c '{name}; exec bash -i'"
    return f'<item label={quoteattr(name)}><action name="Execute" command={quoteattr(command)} /></item>'


def menu(found):
    out = ["<openbox_pipe_menu>"]
    for group, names in found.items():
        slug = re.sub(r"[^a-z0-9]+", "-", group.lower())
        out.append(f'<menu id="nue-tools-{slug}" label={quoteattr(group)}>')
        if len(names) <= CHUNK:
            out += [item(name) for name in names]
        else:
            for start in range(0, len(names), CHUNK):
                part = names[start:start + CHUNK]
                out.append(f'<menu id="nue-tools-{slug}-{start}" label={quoteattr(f"{part[0]} … {part[-1]}")}>')
                out += [item(name) for name in part]
                out.append("</menu>")
        out.append("</menu>")
    if len(out) == 1:
        out.append('<item label="no security tools installed" />')
    out.append("</openbox_pipe_menu>")
    return "\n".join(out)


if __name__ == "__main__":
    print(menu(groups(Path(sys.argv[1]) if len(sys.argv) > 1 else PKG)))
