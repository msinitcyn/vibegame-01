"""Сборка Spellgunners в один файл со всем внутри (PyInstaller): Python, pygame, картинки, звуки, шрифты.

    .venv/bin/python tools/build.py           # Linux: dist/spellgunners-linux, install.sh, spellgunners.png, spellgunners-linux.tar.gz
    python tools\\build.py                     # Windows: dist\\spellgunners-windows.exe (+ spellgunners-setup.exe, если есть Inno Setup)
    .venv/bin/python tools/build.py --icon    # только перерисовать assets/icon.png
    .venv/bin/python tools/build.py --server  # сервер без pygame: dist/spellgunners-server-linux (Windows — .exe)
    .venv/bin/python tools/build.py --package # выпуск Godot-клиента: dist/spellgunners-linux.tar.gz
                                              # (Windows — dist\\spellgunners-setup.exe); нужны экспорт Godot
                                              # (dist/spellgunners-godot.x86_64 или .exe) и сервер (--server)

Нужны только для сборки: pip install pyinstaller pillow (Pillow — значок .ico для Windows).
Версия — из переменной DUEL_VERSION (на GitHub — из метки v*), иначе из pyproject.toml.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# на Windows вывод в журнал по умолчанию в cp1252 — русские сообщения уронили бы сборку
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
WORK = ROOT / "build"
ICON = ROOT / "assets" / "icon.png"
WINDOWS = os.name == "nt"
NAME = "spellgunners-windows" if WINDOWS else "spellgunners-linux"
SERVER_NAME = "spellgunners-server-windows" if WINDOWS else "spellgunners-server-linux"


def version():
    v = os.environ.get("DUEL_VERSION", "").lstrip("v")
    if v:
        return v
    m = re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "0.0.0"


def make_icon(path=ICON, size=256):
    """Значок: синий маг на тёмном скруглённом квадрате (тот же спрайт, что в игре)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    sys.path.insert(0, str(ROOT))
    import pygame
    from duel.sprites import sprite
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(surf, (24, 28, 44, 255), surf.get_rect(), border_radius=size // 5)
    pygame.draw.rect(surf, (120, 190, 255, 255), surf.get_rect(), width=max(2, size // 40),
                     border_radius=size // 5)
    mage = sprite("mage_blue", int(size * 0.86))
    surf.blit(mage, mage.get_rect(center=(size // 2, size // 2 + size // 40)))
    path.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surf, str(path))
    return path


def make_ico(png, ico):
    from PIL import Image
    Image.open(png).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def find_iscc():
    """Компилятор Inno Setup (установщик Windows), если установлен."""
    for p in (shutil.which("iscc"), r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
              r"C:\Program Files\Inno Setup 6\ISCC.exe"):
        if p and Path(p).exists():
            return p
    return None


def write_version():
    """Вшить версию в игру: duel/_version.py (в git не хранится) — по ней игра ищет обновления."""
    path = ROOT / "duel" / "_version.py"
    path.write_text(f'VERSION = "{version()}"\n', encoding="utf-8")
    return path


def build():
    if not ICON.exists():
        make_icon()
    write_version()
    WORK.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    sep = ";" if WINDOWS else ":"
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
            "--name", NAME, "--distpath", str(DIST), "--workpath", str(WORK / "pyinstaller"),
            "--specpath", str(WORK), "--add-data", f"{ROOT / 'assets'}{sep}assets",
            "--hidden-import", "duel._version"]
    if WINDOWS:
        args += ["--windowed", "--icon", str(make_ico(ICON, WORK / "icon.ico"))]
    try:
        subprocess.check_call(args + [str(ROOT / "main.py")], cwd=ROOT)
    finally:
        (ROOT / "duel" / "_version.py").unlink(missing_ok=True)   # нужен только сборке — из исходников
                                                                  # версия берётся из pyproject.toml
    out = [DIST / (NAME + (".exe" if WINDOWS else ""))]
    if WINDOWS:
        iscc = find_iscc()
        if iscc:
            subprocess.check_call([iscc, f"/DAppVersion={version()}",
                                   str(ROOT / "packaging" / "windows" / "spellgunners.iss")], cwd=ROOT)
            out.append(DIST / "spellgunners-setup.exe")
        else:
            print("Inno Setup не найден — установщик не собран (только spellgunners-windows.exe)")
    else:
        for src, dst in ((ROOT / "packaging" / "linux" / "install.sh", DIST / "install.sh"),
                         (ICON, DIST / "spellgunners.png")):
            shutil.copy2(src, dst)
        os.chmod(DIST / "install.sh", 0o755)
        # архив сохраняет права на запуск (отдельные файлы из браузера их теряют)
        import tarfile
        with tarfile.open(DIST / "spellgunners-linux.tar.gz", "w:gz") as tar:
            for name in ("spellgunners-linux", "install.sh", "spellgunners.png"):
                tar.add(DIST / name, arcname=f"spellgunners/{name}")
        out += [DIST / "install.sh", DIST / "spellgunners.png", DIST / "spellgunners-linux.tar.gz"]
    print("готово, версия", version())
    for p in out:
        print(f"  {p.relative_to(ROOT)}  ({p.stat().st_size / 1e6:.1f} МБ)")


def build_server():
    """Сервер одним файлом: без pygame и окна; внутри — assets (из них сервер собирает пакет содержимого
    для клиентов). Проверка сборки: spellgunners-server-linux --selftest."""
    write_version()
    WORK.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    sep = ";" if WINDOWS else ":"
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console",
            "--name", SERVER_NAME, "--distpath", str(DIST), "--workpath", str(WORK / "pyinstaller-server"),
            "--specpath", str(WORK), "--add-data", f"{ROOT / 'assets'}{sep}assets",
            "--hidden-import", "duel._version", "--exclude-module", "pygame",
            "--paths", str(ROOT)]
    try:
        subprocess.check_call(args + [str(ROOT / "packaging" / "server_main.py")], cwd=ROOT)
    finally:
        (ROOT / "duel" / "_version.py").unlink(missing_ok=True)
    out = DIST / (SERVER_NAME + (".exe" if WINDOWS else ""))
    print("сервер готов, версия", version())
    print(f"  {out.relative_to(ROOT)}  ({out.stat().st_size / 1e6:.1f} МБ)")
    return out


def package():
    """Выпуск Godot-клиента под прежними именами файлов — по ним обновляется и старый pygame-клиент
    (duel/update.py), и сам Godot-клиент (client/scripts/app/updater.gd):
      Linux:   spellgunners-linux.tar.gz — spellgunners/spellgunners-linux (игра), spellgunners/spellgunners-server
               (сервер своих партий), install.sh, spellgunners.png;
      Windows: spellgunners-setup.exe — игра и сервер (packaging/windows/spellgunners.iss)."""
    server = DIST / (SERVER_NAME + (".exe" if WINDOWS else ""))
    game = DIST / ("spellgunners-godot.exe" if WINDOWS else "spellgunners-godot.x86_64")
    for f in (server, game):
        if not f.exists():
            sys.exit(f"нет {f.relative_to(ROOT)} — сначала экспорт Godot и сборка сервера (--server)")
    if WINDOWS:
        WORK.mkdir(exist_ok=True)
        make_ico(ICON, WORK / "icon.ico")
        iscc = find_iscc()
        if not iscc:
            sys.exit("Inno Setup не найден — установщик не собрать")
        subprocess.check_call([iscc, f"/DAppVersion={version()}",
                               str(ROOT / "packaging" / "windows" / "spellgunners.iss")], cwd=ROOT)
        out = DIST / "spellgunners-setup.exe"
    else:
        import tarfile
        shutil.copy2(ROOT / "packaging" / "linux" / "install.sh", DIST / "install.sh")
        os.chmod(DIST / "install.sh", 0o755)
        shutil.copy2(ICON, DIST / "spellgunners.png")
        os.chmod(game, 0o755)
        os.chmod(server, 0o755)
        out = DIST / "spellgunners-linux.tar.gz"
        with tarfile.open(out, "w:gz") as tar:           # архив сохраняет права на запуск
            for src, name in ((game, "spellgunners-linux"), (server, "spellgunners-server"),
                              (DIST / "install.sh", "install.sh"), (DIST / "spellgunners.png", "spellgunners.png")):
                tar.add(src, arcname=f"spellgunners/{name}")
    print("выпуск готов, версия", version())
    print(f"  {out}  ({out.stat().st_size / 1e6:.1f} МБ)")
    return out


if __name__ == "__main__":
    if "--server" in sys.argv:
        build_server()
    elif "--package" in sys.argv:
        package()
    elif "--icon" in sys.argv:
        print("значок:", make_icon())
    else:
        build()
