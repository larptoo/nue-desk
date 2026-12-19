#!/bin/sh
# put nue's desktop on an existing gentoo or pentoo system: sudo ./install.sh
# leaves the system's firewall, boot loader and network alone: only the desktop and your shell setup come across.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
mode=apply user=${SUDO_USER:-${DOAS_USER:-}} force=0 packages=1 lodis=1
usage() {
    echo "usage: sudo ./install.sh [--dry-run | --remove] [--user NAME] [--force] [--skip-packages] [--skip-lodis]"
    echo "  (none)           install. emerge asks once before it builds anything"
    echo "  --dry-run        show what would happen, change nothing"
    echo "  --remove         take the desktop back out. packages stay"
    echo "  --user NAME      the account that gets the desktop (default: the one that ran sudo or doas)"
    echo "  --force          replace /usr/local files this installer did not put there"
    echo "  --skip-packages  you manage the packages yourself"
    echo "  --skip-lodis     leave out lodis, the decompiler studio (a 75 MB download)"
    exit 2
}
while [ $# -gt 0 ]; do
    case $1 in
        --apply) mode=apply ;;
        --dry-run) mode=dry ;;
        --remove) mode=remove ;;
        --user) [ $# -gt 1 ] || usage; user=$2; shift ;;
        --force) force=1 ;;
        --skip-packages) packages=0 ;;
        --skip-lodis) lodis=0 ;;
        *) usage ;;
    esac
    shift
done
say() { printf '%s\n' "$*"; }
fail() { printf 'nue desk: %s\n' "$*" >&2; exit 1; }
manifest=/usr/local/share/nue/desk-install.list
receipt=/usr/local/share/nue/desk-revision
mark='# >>> nue desk'
if [ "$mode" != dry ] && [ "$(id -u)" != 0 ]; then
    [ "$mode" = apply ] || fail 'run --remove with sudo or doas'
    say 'run it with sudo or doas. showing what it would do instead:'
    mode=dry
fi
[ "$user" != root ] || user=
[ -n "$user" ] || [ "$(id -u)" = 0 ] || user=$(id -un)
if [ -z "$user" ]; then
    # run straight from root: take the one regular account if there is exactly one
    people=$(awk -F: '$3 >= 1000 && $3 < 60000 && $7 !~ /(nologin|false)$/ {print $1}' /etc/passwd)
    [ "$(printf '%s\n' "$people" | grep -c .)" != 1 ] || user=$people
fi

# the marked blocks this installer adds to the account's shell files
unblock() { if [ -f "$1" ] && grep -qxF "$mark" "$1"; then sed -i "/^$mark\$/,/^# <<< nue desk\$/d" "$1"; fi; }
block() {   # FILE TEXT: append TEXT between the marks, replacing an older block
    if [ "$mode" = dry ]; then say "  would add to $1:"; printf '%s\n' "$2" | sed 's/^/    /'; return; fi
    unblock "$1"
    [ -e "$1" ] || install -m 644 -o "$user" -g "$group" /dev/null "$1"
    printf '%s\n%s\n# <<< nue desk\n' "$mark" "$2" >>"$1"
    say "  $1"
}

if [ "$mode" = remove ]; then
    [ -f "$manifest" ] || fail "nothing to remove: $manifest is missing"
    while IFS= read -r path; do
        case $path in /usr/local/*) rm -f -- "$path" ;; esac
    done <"$manifest"
    rm -f -- "$manifest"
    sh "$here/lodis.sh" remove || :
    for dir in /usr/local/share/nue/skel/.config/labwc /usr/local/share/nue/skel/.config/foot \
               /usr/local/share/nue/skel/.config /usr/local/share/nue/skel /usr/local/share/nue/period-icons \
               /usr/local/share/nue/bitmaps /usr/local/share/nue /usr/local/share/fonts/nue \
               /usr/local/share/themes/nue/labwc /usr/local/share/themes/nue; do
        rmdir -- "$dir" 2>/dev/null || :
    done
    if [ -n "$user" ] && home=$(getent passwd "$user" | cut -d: -f6) && [ -n "$home" ]; then
        for file in .bash_profile .bashrc .zprofile .zshrc; do unblock "$home/$file"; done
    fi
    say 'removed the nue desktop and its lines in your shell files. packages and your labwc and foot configs stay.'
    exit 0
fi

[ -f /etc/gentoo-release ] || fail 'this installer is for gentoo and gentoo-based systems such as pentoo'
say "nue desktop for $(cat /etc/gentoo-release)$([ "$mode" = dry ] && echo ', dry run: nothing changes')"
[ -n "$user" ] || fail 'which account gets the desktop? run it with sudo from that account, or add --user NAME.
  desk does not run as root. to make an account: useradd -m -G wheel,video,input,audio NAME && passwd NAME'
entry=$(getent passwd "$user") || fail "no account named $user"
home=$(printf '%s' "$entry" | cut -d: -f6) shell=$(printf '%s' "$entry" | cut -d: -f7)
group=$(id -g "$user")

revision=
if [ "$mode" = apply ]; then
    if [ -d "$here/.git" ]; then
        revision=$(git -c "safe.directory=$here" -C "$here" rev-parse --verify HEAD) ||
            fail 'cannot read the desktop revision'
    fi
    rm -f -- "$receipt"
fi

# 1. packages. gtk needs wayland, gtk-layer-shell and pygobject need their python bindings
say '1. packages'
uses='gui-libs/gtk-layer-shell introspection
dev-python/pygobject cairo
x11-libs/gtk+:3 wayland'
atoms='gui-wm/labwc gui-apps/waybar gui-terms/foot gui-libs/gtk-layer-shell dev-python/pygobject dev-python/pycairo
x11-libs/gtk+:3 sys-apps/dbus gui-apps/grim gui-apps/slurp gui-apps/swaylock gui-apps/swayidle gui-apps/wl-clipboard
media-sound/playerctl net-wireless/iw'
if [ "$packages" = 1 ]; then
    if [ -d /etc/portage/package.use ]; then
        if [ "$(cat /etc/portage/package.use/nue-desk 2>/dev/null)" != "$uses" ]; then
            say '  /etc/portage/package.use/nue-desk:'
            printf '%s\n' "$uses" | sed 's/^/    /'
            [ "$mode" = dry ] || printf '%s\n' "$uses" >/etc/portage/package.use/nue-desk
        fi
    else
        say '  /etc/portage/package.use is a file. add these lines to it yourself, then run this again:'
        printf '%s\n' "$uses" | sed 's/^/    /'
        [ "$mode" = dry ] || exit 1
    fi
    if [ "$mode" = dry ]; then
        # shellcheck disable=SC2086
        emerge --pretend --quiet --noreplace --changed-use $atoms 2>&1 | sed 's/^/    /' || :
    else
        # --autounmask-continue: on a stable system, accept the testing keywords labwc may need
        # shellcheck disable=SC2086
        emerge --ask --verbose --noreplace --changed-use --autounmask --autounmask-continue $atoms
    fi
    for atom in $atoms; do
        portageq has_version / "$atom" || [ "$mode" = dry ] || fail "$atom is still missing"
    done
else
    say '  skipped. needs: '"$(printf '%s' "$atoms" | tr '\n' ' ')"
fi

# configs the account still has exactly as an earlier install left them are updated with the rest
unchanged=
for config in .config/labwc/rc.xml .config/labwc/menu.xml .config/foot/foot.ini; do
    if [ -f "$home/$config" ] && cmp -s "$home/$config" "/usr/local/share/nue/skel/$config" &&
       ! cmp -s "$home/$config" "$here/files/share/nue/skel/$config"; then
        unchanged="$unchanged $config"
    fi
done

# 2. files under /usr/local, recorded so --remove can take them out again
say '2. files under /usr/local'
conflicts=
while IFS=' ' read -r perms path; do
    target=/usr/local/$path
    if [ -e "$target" ] && ! cmp -s "$here/files/$path" "$target" && ! grep -qxF "$target" "$manifest" 2>/dev/null; then
        conflicts="$conflicts $target"
    fi
done <"$here/files.list"
if [ -n "$conflicts" ] && [ "$force" = 0 ]; then
    say '  these exist and did not come from this installer:'
    for target in $conflicts; do say "    $target"; done
    fail 'move them aside or run again with --force'
fi
count=0
while IFS=' ' read -r perms path; do
    [ "$mode" = dry ] || install -D -m "$perms" -o root -g root "$here/files/$path" "/usr/local/$path"
    count=$((count + 1))
done <"$here/files.list"
say "  $count files$([ "$mode" = dry ] && echo ' would be') installed: desk, fetch, nue-workbench and what they use"
if [ "$mode" = apply ]; then
    sed 's|^[0-7]* |/usr/local/|' "$here/files.list" >"$manifest"
    printf '%s\n' "$here" >/usr/local/share/nue/desk-source   # where desk update pulls from
    echo /usr/local/share/nue/desk-source >>"$manifest"
    fc-cache -f >/dev/null 2>&1 || :
fi

# 3. lodis, the decompiler studio: a pinned, checksummed release in /opt/lodis, downloaded only when it changes
say '3. lodis'
if [ "$lodis" = 0 ]; then
    say '  skipped'
else
    sh "$here/lodis.sh" "$mode" || say '  lodis was not installed. the desktop is unaffected'
fi

# 3. the account's labwc and foot configs: copied only where the account has none
say "4. desktop configs for $user"
for config in .config/labwc/rc.xml .config/labwc/menu.xml .config/foot/foot.ini; do
    if [ -e "$home/$config" ] && case " $unchanged " in *" $config "*) true ;; *) false ;; esac; then
        say "  $home/$config: updated (you had not changed it)"
        [ "$mode" = dry ] || install -m 644 -o "$user" -g "$group" "$here/files/share/nue/skel/$config" "$home/$config"
    elif [ -e "$home/$config" ]; then
        say "  kept your $home/$config. nue's is /usr/local/share/nue/skel/$config"
    else
        say "  $home/$config"
        if [ "$mode" = apply ]; then
            for dir in .config "$(dirname "$config")"; do
                [ -d "$home/$dir" ] || install -d -m 755 -o "$user" -g "$group" "$home/$dir"
            done
            install -m 644 -o "$user" -g "$group" "$here/files/share/nue/skel/$config" "$home/$config"
        fi
    fi
done

# the background picture, unless the account already chose one
wallpaper=/usr/local/share/nue/wallpaper.png
if [ -f "$here/files/share/nue/wallpaper.png" ]; then
    if [ "$mode" = dry ]; then
        say "  would set the background to $wallpaper unless $user already chose one"
    else
        # shellcheck disable=SC2016
        su "$user" -s /bin/sh -c 'unset XDG_CONFIG_HOME; HOME=$1; cd "$HOME" || exit
            nue-preferences status 2>/dev/null | grep -q "\"wallpaper\": \"\"" || exit 0
            f=$(mktemp) && printf "{\"schema\":1,\"preferences\":{\"wallpaper\":\"%s\"}}" "$2" >"$f" &&
            nue-preferences apply "$f" >/dev/null && echo "  background: $2"; rm -f "$f"' sh "$home" "$wallpaper" || :
    fi
fi

# 4. the shell: the desktop opens when you sign in on tty1, and nue's prompt and fetch answer as fastfetch
say "5. shell setup for $user"
# shellcheck disable=SC2016
start='if [ "$(tty)" = /dev/tty1 ] && [ -z "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] && command -v desk >/dev/null; then
    desk
fi'
case $shell in
    */zsh)
        block "$home/.zprofile" "$start"
        block "$home/.zshrc" "PROMPT='nue%% '
alias fastfetch=fetch"
        ;;
    *)
        if [ ! -e "$home/.bash_profile" ]; then   # a new one must still read the files bash read before
            start='[ -f ~/.profile ] && . ~/.profile
[ -f ~/.bashrc ] && . ~/.bashrc
'"$start"
        fi
        block "$home/.bash_profile" "$start"
        block "$home/.bashrc" '[ -r /usr/local/share/nue/shell.bash ] && . /usr/local/share/nue/shell.bash'
        ;;
esac

# 5. what desk needs at run time
say '6. checks'
if [ -x /etc/init.d/elogind ]; then
    if rc-update show 2>/dev/null | grep -q '^ *elogind '; then
        say '  elogind: on'
    elif [ "$mode" = dry ]; then
        say '  would: rc-update add elogind boot'
    else
        rc-update add elogind boot && rc-service elogind start || :
    fi
elif command -v seatd >/dev/null 2>&1; then
    say "  seatd: found. $user needs to be in the seat group"
else
    say '  no elogind or seatd yet. emerge sys-auth/elogind and run this again, or labwc cannot open the screen'
fi
if rc-update show default 2>/dev/null | grep -q '^ *display-manager '; then
    say '  a login screen (display-manager) also starts. tty1 still works. to boot straight to the console:'
    say '    rc-update del display-manager default'
fi
say ''
if [ "$mode" = dry ]; then
    say 'run it with sudo to install.'
else
    if [ -n "$revision" ]; then
        [ "$(git -c "safe.directory=$here" -C "$here" rev-parse --verify HEAD)" = "$revision" ] ||
            fail 'the checkout changed during installation. run the installer again.'
        printf '%s\n' "$receipt" >>"$manifest"
        pending=$(mktemp "$receipt.XXXXXX")
        trap 'rm -f -- "$pending"' 0
        printf '%s\n' "$revision" >"$pending"
        chmod 644 "$pending"
        mv -f -- "$pending" "$receipt"
        trap - 0
    fi
    say "done. sign in as $user on tty1 (ctrl+alt+f1) and the desktop opens. super+shift+e comes back to the shell."
    say 'fastfetch shows the nue logo in a new shell. super+/ lists every key. desk update gets new versions.'
    say 'sudo ./install.sh --remove takes it all back out.'
fi
