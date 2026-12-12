"""Собрать пакет содержимого для тонких клиентов (duel/content_pack.py).

    python tools/content_pack.py [папка]     # по умолчанию build/content
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from duel.content_pack import build  # noqa: E402

if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "content"
    print("пакет", build(out), "->", out)
