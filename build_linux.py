"""Builds deskpets.deb for Linux Mint, Ubuntu and Debian: python3 build_linux.py [version]. Needs dpkg-deb.
Also draws icon.png, which the Mac build uses: python3 build_linux.py icon"""
import os, re, shutil, struct, subprocess, sys, tempfile, zlib
import pets


def icon(path, zoom):
    """Braid as a PNG with clear space around, written by hand so building needs nothing extra."""
    rows, edge = pets.template("Cat")["front"], 2
    clear = [["."] * (pets.N + 2 * edge)] * edge
    rows = clear + [["."] * edge + r + ["."] * edge for r in rows] + clear
    raw = b"".join((b"\0" + b"".join((b"\0" * 4 if c == "." else bytes((*pets.rgb(c), 255))) * zoom for c in r)) * zoom for r in rows)
    def chunk(kind, data): return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    size = len(rows) * zoom
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


FILES = {
    "DEBIAN/control": """Package: deskpets
Version: {version}
Section: games
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-tk, python3-pil, libx11-6, libxext6, libxinerama1
Recommends: pulseaudio-utils | pipewire-bin | alsa-utils, pkexec | policykit-1
Maintainer: DeskPets <noreply@github.com>
Homepage: https://github.com/carteraspear/DeskPets
Description: Pixel pets for your desktop
 Pets that wander along your panel, and can relay questions from
 AI assistants in a speech bubble. Draw your own or start with Braid.
""",
    "usr/bin/deskpets": """#!/bin/sh
exec /usr/bin/python3 /usr/share/deskpets/pets.py "$@"
""",
    "usr/share/applications/deskpets.desktop": """[Desktop Entry]
Type=Application
Name=DeskPets
Comment=Pixel pets for your desktop
Exec=/usr/bin/deskpets
Icon=deskpets
Categories=Game;Amusement;
StartupWMClass=DeskPets
""",
}


def build(version):
    here, root = os.path.dirname(os.path.abspath(__file__)), tempfile.mkdtemp()
    at = lambda p: os.path.join(root, p)
    os.chmod(root, 0o755)
    for folder in ("DEBIAN", "usr/bin", "usr/share/applications", "usr/share/deskpets", "usr/share/doc/deskpets", "usr/share/icons/hicolor/192x192/apps"):
        os.makedirs(at(folder), exist_ok=True)
    for name, text in FILES.items():
        with open(at(name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text.replace("{version}", version))
    shutil.copyfile(os.path.join(here, "pets.py"), at("usr/share/deskpets/pets.py"))
    shutil.copyfile(os.path.join(here, "LICENSE"), at("usr/share/doc/deskpets/copyright"))
    icon(at("usr/share/icons/hicolor/192x192/apps/deskpets.png"), 8)
    for folder, folders, files in os.walk(root):
        for n in folders: os.chmod(os.path.join(folder, n), 0o755)
        for n in files: os.chmod(os.path.join(folder, n), 0o755 if folder.endswith("bin") else 0o644)
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", root, os.path.join(here, "deskpets.deb")], check=True)
    shutil.rmtree(root)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "0.0"
    if what == "icon":
        icon("icon.png", 40)
    else:
        build(what.lstrip("v") if re.fullmatch(r"v?\d+(\.\d+)*", what) else "0.0")
