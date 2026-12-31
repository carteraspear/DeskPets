# Two programs sharing one folder: DeskPets (the pets) and DeskPets-ask (relays questions for AI assistants).
import os, sys
mac = sys.platform == "darwin"
python_license = next(p for p in (os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(os.path.dirname(os.__file__), "LICENSE.txt")) if os.path.exists(p))
a = Analysis(["pets.py"], datas=[(python_license, "licenses"), ("LICENSE", "licenses/DeskPets")], excludes=["numpy"] if mac else ["PIL", "numpy"])
pyz = PYZ(a.pure)
pets = EXE(pyz, a.scripts, exclude_binaries=True, name="DeskPets", console=False, upx=False)
ask = EXE(pyz, a.scripts, exclude_binaries=True, name="DeskPets-ask", console=True, upx=False)
both = COLLECT(pets, ask, a.binaries, a.datas, name="DeskPets", upx=False)
if mac:
    version = os.environ.get("VERSION") or "0.0"
    BUNDLE(both, name="DeskPets.app", icon="icon.png", bundle_identifier="org.deskpets.DeskPets", version=version,
           info_plist={"CFBundleExecutable": "DeskPets", "LSBackgroundOnly": False, "CFBundleVersion": version, "NSHighResolutionCapable": True,
                       "NSHumanReadableCopyright": "MIT License"})
