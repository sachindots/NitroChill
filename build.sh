#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p dist
root=$(mktemp -d "$PWD/dist/stage.XXXXXXXX")
trap 'rm -rf -- "$root"' EXIT
chmod 755 "$root"
for script in preinst postinst prerm postrm nitrochill; do
    sh -n "packaging/$script"
done
install -Dm644 packaging/control "$root/DEBIAN/control"
install -m755 packaging/preinst packaging/postinst packaging/prerm packaging/postrm "$root/DEBIAN/"
install -Dm755 packaging/nitrochill "$root/usr/bin/nitrochill"
install -Dm644 packaging/nitrochill.service "$root/usr/lib/systemd/system/nitrochill.service"
install -Dm644 packaging/nitrochill.desktop "$root/usr/share/applications/io.github.sachindots.NitroChill.desktop"
install -Dm644 packaging/nitrochill-widget.desktop "$root/usr/share/applications/io.github.sachindots.NitroChill.Widget.desktop"
install -Dm644 -t "$root/usr/share/metainfo" packaging/*.metainfo.xml
install -Dm644 packaging/nitrochill.svg "$root/usr/share/icons/hicolor/scalable/apps/nitrochill.svg"
install -Dm644 -t "$root/usr/lib/nitrochill/" app/chill.py app/gui.py app/graphs.py
install -Dm644 -t "$root/usr/src/nitrochill-0.4.0/" driver/nitrochill.c driver/fan_commands.h driver/Makefile driver/dkms.conf
install -Dm644 LICENSE "$root/usr/share/doc/nitrochill/copyright"
install -Dm644 -t "$root/usr/share/doc/nitrochill/" README.md docs/GUIDE.md docs/REVIEW.md
dpkg-deb --root-owner-group -Zxz -z4 --build "$root" dist/nitrochill_0.4.0_amd64.deb
# Both portable clients use the installed service. Neither runs a daemon.
mkdir "$root/client"
install -m644 app/chill.py app/gui.py app/graphs.py packaging/nitrochill.svg "$root/client/"
printf '%s\n' 'import sys, gui' 'raise SystemExit(gui.run(observe=True, widget="--widget" in sys.argv))' > "$root/client/__main__.py"
python3 -m zipapp "$root/client" -p '/usr/bin/python3' -c -o dist/NitroChill-Monitor.pyz
printf '%s\n' 'import sys, gui' 'raise SystemExit(gui.run("--preview" in sys.argv, "--observe" in sys.argv, "--widget" in sys.argv))' > "$root/client/__main__.py"
python3 -m zipapp "$root/client" -p '/usr/bin/python3' -c -o dist/NitroChill.pyz
