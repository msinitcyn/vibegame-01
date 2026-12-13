"""Ролик для клиента на Godot — видеофайлом, снятым pygame-клиентом: кадр и звук ровно как в старой игре
(надпись сквозь бой, экран выбора героя, монеты, магазин, звуки и музыка). Субтитры в видео не вжигаются —
их рисует клиент на языке игрока (assets/movies/<ролик>/subs.*.srt).

    .venv/bin/python tools/movie_video.py            # assets/video/intro.ogv (после правок ролика — заново)
    .venv/bin/python tools/movie_video.py intro      # имя ролика

Как: игра идёт в реальном времени без окна (SDL dummy), звук — драйвером SDL «disk» в файл; каждый кадр экрана
уходит в ffmpeg по своему времени (кадр 1/30 с), затем ffmpeg склеивает кадры и звук в .ogv (Theora + Vorbis).
Нужен ffmpeg. Идёт столько, сколько длится ролик (~45 с).
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="movie_video_"))
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "disk"
os.environ["SDL_DISKAUDIOFILE"] = str(TMP / "audio.raw")

import pygame  # noqa: E402

RATE, CHANNELS = 44100, 2
pygame.mixer.pre_init(RATE, -16, CHANNELS, 1024)

from duel import movie as movie_mod  # noqa: E402
from duel.config import HEIGHT, WIDTH  # noqa: E402

FPS = 30
OUT = ROOT / "assets" / "video"


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "intro"
    movie_mod.Movie.draw_subtitles = lambda self, game, surf: None     # субтитры — клиент, на своём языке
    from duel.game import Game
    audio_t0 = time.monotonic()                                          # звук пишется с запуска микшера
    game = Game(movie=name)
    raw_video = TMP / "video.rgb"
    frames = 0
    t0 = None
    with open(raw_video, "wb") as out:
        while game.state == "movie":
            if not game.frame():
                break
            now = time.monotonic()
            if t0 is None:
                t0 = now
            due = int((now - t0) * FPS) + 1                              # сколько кадров уже должно быть
            img = pygame.image.tobytes(game.app.screen, "RGB")
            while frames < due:                                          # отстали — повторить кадр
                out.write(img)
                frames += 1
    pygame.mixer.quit()
    offset = max(0.0, t0 - audio_t0)
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"{name}.ogv"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", str(raw_video),
        "-f", "s16le", "-ar", str(RATE), "-ac", str(CHANNELS), "-ss", f"{offset:.3f}", "-i", str(TMP / "audio.raw"),
        "-c:v", "libtheora", "-q:v", "7", "-c:a", "libvorbis", "-q:a", "4", "-shortest", str(target)], check=True)
    for f in TMP.iterdir():
        f.unlink()
    TMP.rmdir()
    print(f"{target.relative_to(ROOT)}: {frames} кадров ({frames / FPS:.1f} с), {target.stat().st_size // 1024} КБ")


if __name__ == "__main__":
    main()
