# nue desk

the graphical desktop from nue, a terminal-first gentoo workstation, for an existing gentoo or pentoo install: a
templeos-style workbench on labwc with a blue status line, white windows with blue frames, an original 8×8 pixel
font, 1-bit cursors, fifteen palettes that gtk apps follow too, and `fetch`, which answers as `fastfetch` and draws
the nue logo.

## install

clone the public repository as your regular user:

```sh
git clone https://github.com/larptoo/nue-desk
cd nue-desk
sudo ./install.sh
```

emerge asks once before it builds labwc, waybar, foot, swaylock, grim and the rest. say yes. afterwards sign in on
tty1 (ctrl+alt+f1) and the desktop opens by itself. super+shift+e → leave desktop comes back to the shell.

the installer:

- puts the desktop under `/usr/local` and records each file in `/usr/local/share/nue/desk-install.list`
- copies nue's labwc and foot configs into your account only where you have none
- adds a marked block to `~/.bash_profile` that opens the desktop on tty1, and one to `~/.bashrc` that gives you the
  `nue%` prompt, f7 for random words and `fastfetch` showing the nue logo (`~/.zprofile` and `~/.zshrc` for zsh)
- sets the anime background, unless you already chose one in settings
- turns on elogind if it is installed and off
- installs [lodis](https://github.com/larptoo/lodis), the decompiler studio, to `/opt/lodis` with `lodis` on the path
  and a launcher entry. it is a pinned release whose sha256 is checked before it is unpacked, downloaded only
  when the pin changes (about 75 MB). `--skip-lodis` leaves it out. if `emerge lodis-bin` already put it in
  `/opt/lodis`, that one is left alone. lodis 0.1.0 opens its studio in your web browser

`sudo ./install.sh --dry-run` shows all of that without changing anything. `sudo ./install.sh --remove` takes the
files and the shell blocks back out. packages stay.

## keys

super+/ lists every key, read from your labwc config. the main ones:

| key | does |
| --- | --- |
| super+enter, super+f, super+b | terminal, files, browser |
| super+space | launcher: a small text list, your installed apps first, then terminal, files and settings. type to search, arrows move, enter opens. helpers like foot client, printing and the qt tools only show when you search |
| super+v | clipboard history (kept in memory until you sign out) |
| super+n | wifi networks. clicking NET on the status line opens the same list. needs networkmanager |
| super+shift+n | bluetooth devices: enter connects or disconnects, pairing first, s searches, delete forgets, p switches it on or off. clicking BT on the status line opens it too. needs bluez |
| super+` | drop-down terminal on the top half of the screen. the same key hides it and brings it back, on every workspace |
| super+l | lock the screen. it also locks after ten idle minutes and before sleep. no ring: caps lock and a wrong password show as words |
| print, super+shift+s | screenshot of the screen or of an area, saved to ~/Pictures and copied |
| super+arrows | snap to a half. two in a row make a quarter: super+left, then super+up |
| super+alt+left/up/right, super+alt+down | thirds, and the middle of the screen |
| super+alt+shift+left/right | two thirds |
| super+x, super+shift+f, super+h, super+r | maximize, fullscreen, minimize, back to the old size |
| super+1–4, super+tab | workspaces i to iv, next workspace |
| super+c, super+m | settings, task monitor |
| super+g | game mode: GAME shows on the status line, the wallpaper and task monitor go away to free memory, and gamemode (if installed) sets the processor and an nvidia card to full speed. the same key turns it off. also in settings |
| super+shift+e | power menu: lock, suspend, leave the desktop, restart, shut down |
| super+shift+backspace | panic: wifi, bluetooth and the network go off, the clipboard and its history are wiped, the wifi card gets a new mac (see below) and the screen locks. "radios back on" in the power menu, or `nue-panic off`, undoes the radios |

the laptop's volume, mute, brightness and media keys work, and the status line shows volume, brightness,
battery and wifi. the main menu (super+escape, or MENU on a window) has a security tools submenu with the installed
tools in pentoo's groups, each opening in a terminal. on a real graphics chip the desktop draws with the gpu; only a vm without one falls back to software.

`macchange` gives the wifi card (or the first wired one) a random mac address. `macchange reset` puts its own back,
`macchange show` prints both, and `macchange eth0 02:11:22:33:44:55` sets a chosen one. it asks for sudo or doas,
and wifi drops for a moment while the card restarts.

the panic key can't ask for a password, so it changes the mac only where sudo or doas allow `macchange random`
without one. to allow that, run `sudo visudo -f /etc/sudoers.d/macchange` and add
`yourname ALL=(root) NOPASSWD: /usr/local/bin/macchange random`. without it, panic does everything else. drag a window to an edge or corner to snap it, or hold super while dragging to drop it on a third.

## updates

`desk update` pulls the newest version and installs it. If an earlier update downloaded the files and stopped
before installation completed, run `desk update` again to finish it. The first release with this behavior can
be applied manually from the clone with `git pull --ff-only && sudo ./install.sh`.
Labwc and foot configs you never changed are updated too. Ones you changed are kept.

## picture palettes

nine palettes come with a picture, upscaled to 2560 pixels wide with real-esrgan's anime model: scarlet, sumi, bloodmoon, crescent, tengu, moonbat, playroom, feather and ruin.
choosing one under super+c → Palette also makes its picture the wallpaper, shown as drawn. each palette shows a
small preview of its window on its picture, and the Pictures row lists every picture, so any of them can go with any
palette. **Choose…** opens any other file.

gtk apps (firefox, file dialogs) started in desk follow the palette through a generated `nue` gtk theme. set
`GTK_THEME` yourself to keep another one.

## cursor themes

super+c → Cursor lists the Xcursor themes installed on your machine, and win95: `desk` imports the optional
RW Designer Windows 95/98 set from this clone each time it starts, so it is there after `desk update`. To import
and select it by hand instead, run as your regular user:

```sh
cd ~/nue-desk && git pull --ff-only && sh ./win95
```

Exit and restart `desk` to apply a new cursor to the compositor and new terminals. To switch back,
choose another theme under **Cursor** or use `nue-theme cursor NAME`. The import reads the ZIP locally and creates a theme
in your user icon directory. The two cursors that invert the display in Windows use a black
stroke with a white outline under Xcursor.

## what it leaves alone

nue's firewall, boot, login, vm and inspection tools stay in nue. your bootloader, network and services are not
touched, apart from adding elogind to the boot runlevel when it is installed but off.

## credits

by k1ily. the directory and desktop icons are from nautilus 1.0.6 and gnome-core 1.4.0.1 under the gpl version 2,
with notices in `files/share/nue/period-icons`. the nue logo, font and cursors are nue's own.
the default background and the nine palette pictures are third-party artwork supplied by the owner.
