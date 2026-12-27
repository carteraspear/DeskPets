# Two programs sharing one folder: DeskPets.exe (the pets) and DeskPets-ask.exe (relays questions for AI assistants).
import os, sys
a = Analysis(["pets.py"], datas=[(os.path.join(sys.base_prefix, "LICENSE.txt"), "licenses"), ("LICENSE", "licenses/DeskPets")], excludes=["PIL", "numpy"])
pyz = PYZ(a.pure)
pets = EXE(pyz, a.scripts, exclude_binaries=True, name="DeskPets", console=False, upx=False)
ask = EXE(pyz, a.scripts, exclude_binaries=True, name="DeskPets-ask", console=True, upx=False)
COLLECT(pets, ask, a.binaries, a.datas, name="DeskPets", upx=False)
