#!/bin/sh
# lodis, the decompiler studio, for nue-desk: the release pinned below from github.com/larptoo/lodis, checked against
# its sha256 before anything is unpacked. install.sh runs it as root: sh lodis.sh [apply | dry | remove]
# a new lodis version is a new pin here (from the release's SHA256SUMS.txt), picked up by the next desk update.
set -eu
version=0.1.0
case $(uname -m) in
    x86_64) arch=x86_64 sum=a387cb602c9d11ed6730616dd7b11fa2bf57cd7de8e60e5cea65fc0e0994ed22 ;;
    aarch64|arm64) arch=aarch64 sum=88faf54452182fe42d7295ceae3aaa89fb065c94cf1dfadf6166933062f87299 ;;
    *) echo "  no lodis download for $(uname -m)"; exit 0 ;;
esac
url=https://github.com/larptoo/lodis/releases/download/v$version/LoDis-$version-linux-$arch.tar.gz
opt=/opt/lodis
bin=/usr/local/bin/lodis
menu=/usr/local/share/applications/lodis.desktop
icon=/usr/local/share/icons/hicolor/512x512/apps/lodis.png
mode=${1:-apply}
ours() { [ -f "$opt/.nue-desk" ]; }   # an /opt/lodis without this mark came from elsewhere, such as emerge lodis-bin

if [ "$mode" = remove ]; then
    ours || exit 0
    rm -rf "$opt"
    [ "$(readlink "$bin" 2>/dev/null)" != "$opt/lodis" ] || rm -f "$bin"
    rm -f "$menu" "$icon"
    echo '  lodis removed. your scans in ~/LoDis stay'
    exit 0
fi
if [ -e "$opt" ] && ! ours; then
    echo "  $opt came from another install (emerge lodis-bin?), left alone"
    exit 0
fi
if [ "$(cat "$opt/.nue-desk" 2>/dev/null)" = "$version" ]; then
    echo "  lodis $version: installed"
    exit 0
fi
if [ "$mode" = dry ]; then
    echo "  would download lodis $version for $arch (about 75 MB) to $opt"
    exit 0
fi

work=$(mktemp -d /var/tmp/nue-lodis.XXXXXX)
trap 'rm -rf "$work"' 0
cd "$work"
if ! { curl -fsSL -o lodis.tar.gz "$url" 2>/dev/null || wget -q -O lodis.tar.gz "$url"; }; then
    echo "  could not download lodis $version (offline?). desk update tries again"
    exit 0
fi
if ! printf '%s  lodis.tar.gz\n' "$sum" | sha256sum -c --status -; then
    echo "  the lodis download does not match its checksum, so it was not installed" >&2
    exit 1
fi
tar --no-same-owner -xzf lodis.tar.gz
if [ ! -x LoDis/lodis ]; then
    echo '  the lodis download has no LoDis/lodis, so it was not installed' >&2
    exit 1
fi
rm -f LoDis/install.sh   # its own installer puts it in one home. this one installs it for every account
printf '%s\n' "$version" >LoDis/.nue-desk
rm -rf "$opt.new"
cp -a LoDis "$opt.new"
rm -rf "$opt"
mv "$opt.new" "$opt"
if [ -e "$bin" ] && [ "$(readlink "$bin")" != "$opt/lodis" ]; then
    echo "  $bin is someone else's, left alone. run $opt/lodis"
else
    ln -sfn "$opt/lodis" "$bin"
fi
mkdir -p "${menu%/*}"
if [ -f "$opt/lodis.desktop" ]; then
    cp "$opt/lodis.desktop" "$menu"
else   # 0.1.0 is a single program that opens the studio in the web browser, without a menu entry of its own
    printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=LoDis' 'GenericName=Decompiler' \
        'Comment=Decompile and review Java, Android, .NET, native and WebAssembly files' 'Exec=lodis' \
        'Terminal=false' 'Categories=Development;Debugger;' >"$menu"
fi
[ ! -f "$opt/lodis.png" ] || install -D -m 644 "$opt/lodis.png" "$icon"
echo "  lodis $version in $opt. open it from the launcher or run: lodis"
