"""One local field manual for the TTY and the desktop."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

MANUAL = Path("/usr/local/share/nue/field-manual.txt")


def chapters(path=MANUAL):
    sections = re.split(r"^## (.+)$", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return [(title.strip(), body.strip("\n")) for title, body in zip(sections[1::2], sections[2::2])]


def search(sections, query):
    words = query.casefold().split()
    return [(title, body) for title, body in sections
            if all(word in (title + "\n" + body).casefold() for word in words)]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="guide", description="read and search the offline nue field manual")
    parser.add_argument("words", metavar="WORD", nargs="*", help="show chapters matching every word")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="list chapter titles")
    mode.add_argument("--all", action="store_true", help="read the whole manual")
    parser.add_argument("--plain", action="store_true", help="print without a pager")
    args = parser.parse_args(argv)
    entries = chapters()
    if args.words:
        entries = search(entries, " ".join(args.words))
        if not entries:
            print("guide: no matching chapter. try guide --list", file=sys.stderr)
            return 1
    if args.list:
        output = "\n".join(title for title, _ in entries)
    else:
        if not args.all and not args.words:
            output = entries[0][1] + "\n\nchapters\n" + "\n".join(f"  {title}" for title, _ in entries)
        else:
            output = "\n\n".join(f"{title}\n{'=' * len(title)}\n\n{body}" for title, body in entries)
    if sys.stdout.isatty() and not args.plain and Path("/usr/bin/less").is_file():
        return subprocess.run(["/usr/bin/less", "-FRX"], input=output + "\n", text=True,
                              env={**os.environ, "LESSSECURE": "1"}).returncode
    print(output)
    return 0
