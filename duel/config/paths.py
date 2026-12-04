"""Пути к файлам игры: проект, ресурсы, шрифты, иконки, музыка, спрайты."""
import sys
from pathlib import Path

def resource_root():
    """Где лежат файлы игры: папка проекта или, внутри готовой сборки, папка распаковки."""
    unpacked = getattr(sys, "_MEIPASS", None)
    return Path(unpacked) if unpacked else Path(__file__).resolve().parents[2]


ASSETS = resource_root() / "assets"
FONTS_DIR = ASSETS / "fonts"          # шрифт внутри игры: одинаковые буквы и значки на Linux и Windows
FONT_FILES = {False: "DejaVuSansCondensed.ttf", True: "DejaVuSansCondensed-Bold.ttf"}
ICON_FILE = ASSETS / "icon.png"
ICON_ART_DIR = ASSETS / "icons"      # редактируемые PNG-иконки 32×32
MUSIC_DIR = ASSETS / "music"
SOUNDS_DIR = ASSETS / "sounds"
SPRITES_DIR = ASSETS / "sprites"

__all__ = [n for n in list(globals()) if n.isupper() or n in {"resource_root", "sys", "Path"}]
