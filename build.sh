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
install -Dm644 -t "$root/usr/share/metainfo" packaging/*.metainfo.xml
install -Dm644 packaging/nitrochill.svg "$root/usr/share/icons/hicolor/scalable/apps/nitrochill.svg"
install -Dm644 -t "$root/usr/lib/nitrochill/" app/chill.py app/gui.py app/graphs.py
install -Dm644 -t "$root/usr/src/nitrochill-0.3.0/" driver/nitrochill.c driver/fan_commands.h driver/Makefile driver/dkms.conf
install -Dm644 LICENSE "$root/usr/share/doc/nitrochill/copyright"
install -Dm644 -t "$root/usr/share/doc/nitrochill/" README.md docs/GUIDE.md docs/REVIEW.md
dpkg-deb --root-owner-group -Zxz -z4 --build "$root" dist/nitrochill_0.3.0_amd64.deb
# Small standalone observer. Works with older services during a live workload.
mkdir "$root/monitor"
install -m644 app/chill.py app/gui.py app/graphs.py "$root/monitor/"
printf '%s\n' 'import gui' 'raise SystemExit(gui.run(False, observe=True))' > "$root/monitor/__main__.py"
python3 -m zipapp "$root/monitor" -p '/usr/bin/python3' -c -o dist/NitroChill-Monitor.pyz
