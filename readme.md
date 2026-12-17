# nue desk

the graphical desktop from nue, a terminal-first gentoo workstation, for an existing gentoo or pentoo install: a
templeos-style workbench on labwc with a blue status line, white windows with blue frames, an original 8×8 pixel
font, 1-bit cursors, fifteen palettes and `fetch`, which answers as `fastfetch` and draws the nue logo.

## install

clone the public repository as your regular user:

```sh
git clone https://github.com/larptoo/nue-desk
cd nue-desk
sudo ./install.sh
```

emerge asks once before it builds labwc, waybar, foot, swaylock, grim and the rest. say yes. afterwards sign in on
tty1 (ctrl+alt+f1) and the desktop opens by itself. super+shift+e comes back to the shell.

the installer:

- puts the desktop under `/usr/local` and records each file in `/usr/local/share/nue/desk-install.list`
- copies nue's labwc and foot configs into your account only where you have none
- adds a marked block to `~/.bash_profile` that opens the desktop on tty1, and one to `~/.bashrc` that gives you the
  `nue%` prompt, f7 for random words and `fastfetch` showing the nue logo (`~/.zprofile` and `~/.zshrc` for zsh)
- sets the anime background, unless you already chose one in settings
- turns on elogind if it is installed and off

`sudo ./install.sh --dry-run` shows all of that without changing anything. `sudo ./install.sh --remove` takes the
files and the shell blocks back out. packages stay.

## keys

super+/ lists every key, read from your labwc config. the main ones:

| key | does |
| --- | --- |
| super+enter, super+f, super+b | terminal, files, browser |
| super+space | launcher |
| super+v | clipboard history (kept in memory until you sign out) |
| super+l | lock the screen. it also locks after ten idle minutes and before sleep. no ring: caps lock and a wrong password show as words |
| print, super+shift+s | screenshot of the screen or of an area, saved to ~/Pictures and copied |
| super+arrows | snap to a half. two in a row make a quarter: super+left, then super+up |
| super+alt+left/up/right, super+alt+down | thirds, and the middle of the screen |
| super+alt+shift+left/right | two thirds |
| super+x, super+shift+f, super+h, super+r | maximize, fullscreen, minimize, back to the old size |
| super+1–4, super+tab | workspaces i to iv, next workspace |
| super+c, super+m | settings, task monitor |
| super+shift+e | leave the desktop |

the laptop's volume, mute, brightness and media keys work, and the status line shows volume, brightness,
battery and wifi. drag a window to an edge or corner to snap it, or hold super while dragging to drop it on a third.

## updates

`desk update` pulls the newest version and installs it. If an earlier update downloaded the files and stopped
before installation completed, run `desk update` again to finish it. The first release with this behavior can
be applied manually from the clone with `git pull --ff-only && sudo ./install.sh`.
Labwc and foot configs you never changed are updated too. Ones you changed are kept.

## picture palettes

nine palettes come with a picture: scarlet, sumi, bloodmoon, crescent, tengu, moonbat, playroom, feather and ruin.
choosing one under super+c → Palette also makes its picture the wallpaper, shown as drawn. **Choose…** opens the
pictures folder, so any of them can go with any palette.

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
