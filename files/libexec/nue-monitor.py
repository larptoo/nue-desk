#!/usr/bin/python3 -I
"""the desk status line and task monitor, read from /proc once a second. waybar shows each json line.

top   date, time, free memory in hex, each cpu's load, disk activity, the network, and where the machine has
      them the volume, screen brightness and battery
body  per-cpu load and context switches, the busiest task last seen on each cpu, kernel counters
tail  memory, swap, open files, and disk reads and writes. it shares a line with the task buttons

body and tail print nothing while the monitor is hidden (super+m shows it).
"""
from html import escape
import json
import os
from pathlib import Path
from runpy import run_path
import subprocess
import sys
import time

THEMES = run_path("/usr/local/libexec/nue-themes.py")
PAGE = os.sysconf("SC_PAGE_SIZE")
WIDTH = 80
TASK_HEADER = (f"{'Task':_<16}#{'Pid':_<18}_{'UsedMem':_<11}{'AllocMem':_<11}{'Flags':_<16}").ljust(WIDTH, "_")
TAIL_HEADER = f"{'Mem_Used':_<11}{'Mem_Total':_<11}{'Swap':_<9}{'Total':_<9}{'Files':_>7}_{'Reads':_>8}_{'Writes':_>8}"


def cpu_times():
    """{cpu: (busy, total)} from /proc/stat."""
    times = {}
    for line in Path("/proc/stat").read_text().splitlines():
        name, *fields = line.split()
        if name.startswith("cpu") and name != "cpu":
            values = [int(value) for value in fields]
            idle = values[3] + (values[4] if len(values) > 4 else 0)
            times[int(name[3:])] = (sum(values) - idle, sum(values))
    return times


def kernel_counts():
    """the growing system-wide counters in /proc/stat."""
    counts = {}
    for line in Path("/proc/stat").read_text().splitlines():
        name, *fields = line.split()
        if name in ("ctxt", "processes", "intr", "softirq"):
            counts[name] = int(fields[0])
    return counts


def switches():
    """{cpu: schedule() calls} from schedstat, the closest per-cpu count of context switches."""
    counts = {}
    try:
        for line in Path("/proc/schedstat").read_text().splitlines():
            parts = line.split()
            if parts[0].startswith("cpu") and len(parts) > 3:
                counts[int(parts[0][3:])] = int(parts[3])
    except (OSError, ValueError):
        pass
    return counts


def tasks():
    """{pid: (name, state, cpu ticks, last cpu, threads, nice, vsize, rss bytes, flags)}."""
    found = {}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            raw = Path(entry.path, "stat").read_text()
        except OSError:
            continue
        name, rest = raw[raw.index("(") + 1:raw.rindex(")")], raw[raw.rindex(")") + 2:].split()
        found[int(entry.name)] = (name, rest[0], int(rest[11]) + int(rest[12]), int(rest[36]), int(rest[17]),
                                  int(rest[16]), int(rest[20]), int(rest[21]) * PAGE, int(rest[6]))
    return found


def memory():
    info = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        info[key] = int(value.split()[0]) * 1024
    return info


def disks():
    """{whole disk: (reads, writes)}. partitions are left out."""
    found = {}
    for line in Path("/proc/diskstats").read_text().splitlines():
        parts = line.split()
        name = parts[2]
        whole = (name.startswith(("vd", "sd", "hd", "xvd")) and not name[-1].isdigit()
                 or name.startswith("nvme") and "p" not in name[4:]
                 or name.startswith("mmcblk") and "p" not in name[6:] or name.startswith("sr"))
        if whole:
            found[name] = (int(parts[3]), int(parts[7]))
    return found


def open_files():
    try:
        return int(Path("/proc/sys/fs/file-nr").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return 0


def colors():
    settings = THEMES["settings"](THEMES["catalog"]())
    return THEMES["catalog"]()[settings["colorway"]], settings


def paint(text, color, background=None):
    shade = f' background="{background}"' if background else ""
    return f'<span color="{color}"{shade}>{escape(text)}</span>'


def run(*argv):
    try:
        return subprocess.run(argv, text=True, capture_output=True, timeout=2, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def wifi():
    """on another gentoo, without nue's network profile: the wifi name and signal, wired, or off."""
    wired = None
    for link in sorted(Path("/sys/class/net").glob("*")):
        try:
            up = (link / "operstate").read_text().strip() == "up"
        except OSError:
            continue
        if not up or link.name == "lo":
            continue
        if not (link / "wireless").exists():
            wired = wired or "wired"
            continue
        signal = ""
        try:
            for line in Path("/proc/net/wireless").read_text().splitlines()[2:]:
                name, _, rest = line.partition(":")
                if name.strip() == link.name:
                    signal = f" {min(100, round(float(rest.split()[1].rstrip('.')) * 100 / 70))}%"
        except (OSError, ValueError, IndexError):
            pass
        found = run("iw" if Path("/usr/bin/iw").exists() else "/usr/sbin/iw", "dev", link.name, "link") or ""
        names = [line.split(":", 1)[1].strip() for line in found.splitlines() if line.strip().startswith("SSID:")]
        return (names[0][:24] if names else link.name) + signal
    return wired or "off"


def bluetooth(sysfs=Path("/sys/class")):
    """'' without an adapter (the marker is then hidden), 0 when blocked or off, 1 when on, else what is connected."""
    if not any((sysfs / "bluetooth").glob("hci*")):
        return ""
    for switch in (sysfs / "rfkill").glob("rfkill*"):
        try:
            if (switch / "type").read_text().strip() == "bluetooth" and "1" in (
                    (switch / "soft").read_text().strip(), (switch / "hard").read_text().strip()):
                return "0"
        except OSError:
            continue
    shown = run("bluetoothctl", "show") or ""
    if "Powered: yes" not in shown:
        return "0"
    connected = [line.split(" ", 2)[2] for line in (run("bluetoothctl", "devices", "Connected") or "").splitlines()
                 if line.startswith("Device ") and line.count(" ") >= 2]
    return connected[0][:20] if connected else "1"


def volume():
    """the output volume in percent, M when muted, or none without a sound server or mixer."""
    found = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    if found and found.startswith("Volume:"):
        return "M" if "MUTED" in found else str(round(float(found.split()[1]) * 100))
    found = run("pactl", "get-sink-volume", "@DEFAULT_SINK@")
    if found and "%" in found:
        if "yes" in (run("pactl", "get-sink-mute", "@DEFAULT_SINK@") or ""):
            return "M"
        return next(word for word in found.split() if word.endswith("%"))[:-1]
    found = run("amixer", "get", "Master") or ""
    for line in found.splitlines():
        if "[" in line and "%]" in line:
            return "M" if "[off]" in line else line.split("[", 1)[1].split("%", 1)[0]
    return None


def brightness():
    for light in sorted(Path("/sys/class/backlight").glob("*")):
        try:
            return str(round(100 * int((light / "brightness").read_text()) / int((light / "max_brightness").read_text())))
        except (OSError, ValueError, ZeroDivisionError):
            continue
    return None


def battery():
    """charge in percent, + while charging. ! below 15% so low charge never depends on color alone."""
    for supply in sorted(Path("/sys/class/power_supply").glob("*")):
        try:
            if (supply / "type").read_text().strip() != "Battery":
                continue
            charge = int((supply / "capacity").read_text())
            status = (supply / "status").read_text().strip()
        except (OSError, ValueError):
            continue
        return charge, f"{charge}{'+' if status == 'Charging' else ''}{'!' if charge < 15 and status != 'Charging' else ''}"
    return None


def network():
    """the profile as one sign: ⊘ offline, ! a check failed, ? not yet known. elsewhere the wifi or wire."""
    if not Path("/usr/local/bin/nue-status").exists():
        return wifi()
    try:
        label = subprocess.run(["/usr/local/bin/nue-status", "--panel"], text=True, capture_output=True,
                               timeout=2, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "?"
    return {"offline profile": "⊘", "network: check": "!"}.get(label, "?")


def top_line(state, palette, settings):
    now, before = cpu_times(), state.get("cpus", {})
    loads = []
    for index, cpu in enumerate(sorted(now)):
        busy = now[cpu][0] - before.get(cpu, (0, 0))[0]
        total = now[cpu][1] - before.get(cpu, (0, 0))[1]
        load = round(100 * busy / total) if total else 0
        loads.append(paint(f"{load:>2}", palette["accent"] if index % 2 == 0 else palette["bar_ink"]))
    if len(loads) > 16:
        loads[16:] = [escape(f"+{len(loads) - 16}")]
    # one letter per disk from c, as on the reference. a disk read or written since the last second is inverted
    letters, seen = [], disks()
    for index, (name, counts) in enumerate(sorted(seen.items())[:8]):
        letter = chr(ord("C") + index)
        busy = counts != state.get("disks", {}).get(name, counts)
        letters.append(paint(letter, palette["bar"], palette["bar_ink"]) if busy else escape(letter))
    state.update(cpus=now, disks=seen)
    stamp = time.strftime("%a %m/%d %H:%M:%S") if settings.get("clock", True) else ""
    free = memory().get("MemAvailable", 0)
    # game mode, inverted so it reads as a state without relying on color
    extra = [paint("GAME", palette["bar"], palette["bar_ink"])] if settings.get("game_mode") else []
    level = volume()
    if level is not None:
        extra.append(escape(f"VOL:{level}"))
    light = brightness()
    if light is not None:
        extra.append(escape(f"LCD:{light}"))
    charge = battery()
    if charge is not None:
        extra.append(paint(f"BAT:{charge[1]}", palette["warm"]) if charge[1].endswith("!")
                     else escape(f"BAT:{charge[1]}"))
    return (f"{escape(stamp)} Mem:{free:010X} CPU{''.join(loads)} {' '.join(letters)}"
            + "".join(" " + part for part in extra))


def net_line(state):
    """NET on its own, so a click on it alone opens the wifi list. checked every 15 seconds."""
    if time.monotonic() - state.get("checked", -60) >= 15:
        state.update(checked=time.monotonic(), net=network())
    net = state["net"]
    return escape(f" NET{net if len(net) == 1 else ':' + net}")


def bt_line(state):
    """BT on its own for a click that opens the bluetooth list. hidden when there is no adapter."""
    if time.monotonic() - state.get("bt_checked", -60) >= 15:
        state.update(bt_checked=time.monotonic(), bt=bluetooth())
    bt = state["bt"]
    return escape(f" BT{bt if len(bt) == 1 else ':' + bt}") if bt else ""


def body_lines(state, palette, settings):
    if not settings["monitor_shown"]:
        return ""
    full = settings["monitor"] == "full"
    now, rates, seen, counts = cpu_times(), switches(), tasks(), kernel_counts()
    elapsed = max(time.monotonic() - state.get("when", 0), 0.1)
    total_rate = round((counts.get("ctxt", 0) - state.get("counts", counts).get("ctxt", 0)) / elapsed)
    per_cpu = any(rates.values())
    rows = [escape(TASK_HEADER)] if full else []
    busiest = {}
    for pid, task in seen.items():
        delta = task[2] - state.get("tasks", {}).get(pid, (0, 0, task[2]))[2]
        if delta > busiest.get(task[3], (-1,))[0]:
            busiest[task[3]] = (delta, pid, task)
    if settings["monitor"] != "minimal":
        for cpu in sorted(now, reverse=True):
            before = state.get("cpus", {}).get(cpu, now[cpu])
            total = now[cpu][1] - before[1]
            load = round(100 * (now[cpu][0] - before[0]) / total) if total else 0
            # per-cpu counts exist only while kernel.sched_schedstats is on. otherwise the * marks the system rate
            count = rates.get(cpu, 0)
            rate = round((count - state.get("rates", {}).get(cpu, count)) / elapsed) if per_cpu else total_rate
            rows.append(escape(f"CPU{cpu:02d} {load:3d}% ContextSwaps/s{':' if per_cpu else '*'}{rate:>11,}"))
            if full and cpu in busiest:
                _, pid, (name, _, _, _, threads, nice, vsize, rss, flags) = busiest[cpu]
                rows.append(paint(f"{name[:15]:<16}#{pid:018X} {rss:010X}/{vsize:010X} "
                                  f"{nice + 20:04X}:{min(threads, 255):02X}:{flags & 0xFFFFFFFF:08X}",
                                  palette["warm"]))
    if full:
        rows.append(escape(f"ProgressBars:{counts.get('ctxt', 0):016X} {counts.get('intr', 0):016X} "
                           f"{counts.get('processes', 0):016X} {counts.get('softirq', 0):016X}"[:WIDTH]))
    rows.append(escape(TAIL_HEADER))
    state.update(when=time.monotonic(), cpus=now, rates=rates, tasks=seen, counts=counts)
    return "\n".join(rows)


def tail_line(palette, settings):
    if not settings["monitor_shown"]:
        return ""
    info, seen = memory(), disks().values()
    used = info.get("MemTotal", 0) - info.get("MemAvailable", 0)
    swap = info.get("SwapTotal", 0) - info.get("SwapFree", 0)
    reads, writes = sum(counts[0] for counts in seen), sum(counts[1] for counts in seen)
    return paint(f"{used:010X}/{info.get('MemTotal', 0):010X} {swap:08X}/{info.get('SwapTotal', 0):08X} "
                 f"{open_files():>7} {reads % 10**8:>8} {writes % 10**8:>8}", palette["accent"])


def lines(mode):
    """yield one waybar json line per second."""
    state = {"cpus": cpu_times(), "disks": disks()}
    while True:
        palette, settings = colors()
        if mode == "top":
            text = top_line(state, palette, settings)
        elif mode == "net":
            text = net_line(state)
        elif mode == "bt":
            text = bt_line(state)
        elif mode == "body":
            text = body_lines(state, palette, settings)
        else:
            text = tail_line(palette, settings)
        yield json.dumps({"text": text, "tooltip": ""})
        time.sleep(1)


def main(args):
    if args not in (["top"], ["net"], ["bt"], ["body"], ["tail"]):
        raise SystemExit("usage: nue-monitor top|net|bt|body|tail")
    for line in lines(args[0]):
        print(line, flush=True)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (BrokenPipeError, KeyboardInterrupt):
        pass
