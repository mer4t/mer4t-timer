"""Exe'yi derler: dist/mer4t-timer.exe ve SHA-256 özeti.

    py -3.14 -m pip install -r requirements-dev.txt
    py -3.14 tools/build.py            # normal (konsolsuz)
    py -3.14 tools/build.py --console  # hata ayıklama için konsollu

Antivirüs yanlış alarmlarını azaltmak için: exe'ye sürüm bilgisi gömülür
(adı, sürümü, yayıncısı görünür), UPX sıkıştırması kullanılmaz ve yayınla
birlikte SHA-256 özeti verilir (indirilen dosyanın değişmediği doğrulanabilir).
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from mer4t_timer import __version__  # noqa: E402

NAME = "mer4t-timer"
BUILD_DIR = os.path.join(ROOT, "build")
DIST_DIR = os.path.join(ROOT, "dist")

VERSION_TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041F04B0', [
      StringStruct('CompanyName', 'mer4t'),
      StringStruct('FileDescription', 'mer4t-timer - AFK sayacı'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', '{name}'),
      StringStruct('LegalCopyright', 'MIT Lisansı - github.com/mer4t/mer4t-timer'),
      StringStruct('OriginalFilename', '{name}.exe'),
      StringStruct('ProductName', '{name}'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [0x041F, 1200])])
  ]
)
"""


def write_version_file():
    parts = [int(p) for p in __version__.split(".")] + [0, 0, 0, 0]
    os.makedirs(BUILD_DIR, exist_ok=True)
    path = os.path.join(BUILD_DIR, "version_info.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(VERSION_TEMPLATE.format(nums=tuple(parts[:4]), version=__version__, name=NAME))
    return path


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    console = "--console" in sys.argv
    assets = os.path.join(ROOT, "mer4t_timer", "assets")
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
        "--console" if console else "--noconsole",
        "--noupx",
        "--name", NAME,
        "--icon", os.path.join(assets, "icon.ico"),
        "--add-data", f"{assets}{os.pathsep}mer4t_timer/assets",
        "--version-file", write_version_file(),
        "--distpath", DIST_DIR,
        "--workpath", BUILD_DIR,
        "--specpath", BUILD_DIR,
        os.path.join(ROOT, "main.py"),
    ]
    subprocess.run(command, check=True)
    exe = os.path.join(DIST_DIR, f"{NAME}.exe")
    checksum = sha256(exe)
    with open(exe + ".sha256", "w", encoding="ascii") as f:
        f.write(f"{checksum}  {NAME}.exe\n")
    print(f"\n{exe}\nSHA-256: {checksum}")


if __name__ == "__main__":
    main()
