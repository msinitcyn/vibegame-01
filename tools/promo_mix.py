"""Промо-ролик для YouTube: запись ролика игры без музыки + музыка поверх (ffmpeg) — менять трек и громкость
можно за секунды, не перезаписывая ролик.

1. Записать ролик (только звуки, без музыки и подсказки; окно 16:9) — один раз, ~10 мин:
       cd client && printf '[display]\\n\\nwindow/size/window_width_override=1600\\nwindow/size/window_height_override=900\\n' > override.cfg
       flatpak run --command=godot org.godotengine.Godot --path . --audio-driver Dummy --fixed-fps 30 \\
           --write-movie ../logs/promo/f.png -- --movie intro --clean ; rm override.cfg
2. Свести (видео кодируется один раз — logs/promo/video.mp4; дальше только звук):
       .venv/bin/python tools/promo_mix.py                                  # трек ролика, музыка −3 дБ, звуки −6 дБ
       .venv/bin/python tools/promo_mix.py --music-db 0 --sfx-db -18 --track background-epic-02.mp3
Итог: logs/itch/spellgunners-intro-1080p.mp4 (1920×1080, громкость −11 LUFS, пики до −1 дБ).
Начало музыки — как в игре: в первой сцене («zoom») нарастает с MUSIC_FROM до полной за zoom_time.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "logs" / "promo"
OUT = ROOT / "logs" / "itch" / "spellgunners-intro-1080p.mp4"
FPS = 30
MUSIC_FROM = 0.12                 # как client/scripts/scene/scene_player.gd
END_FADE = 1.2                    # музыка затихает к концу, с


def run(argv):
    subprocess.run(argv, check=True)


def movie_frames(movie):
    """Сколько кадров у ролика: сумма длин сцен и ~0.4 с на последний переход (дальше в записи — меню)."""
    return round((sum(float(s.get("length", 4.0)) for s in movie["scenes"]) + 0.37) * FPS)


def main():
    movie = json.loads((ROOT / "assets" / "movies" / "intro" / "movie.json").read_text(encoding="utf-8"))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--track", default=movie.get("music", "background-epic-01.mp3"), help="файл в assets/music")
    ap.add_argument("--music-db", type=float, default=-3.0, help="громкость музыки, дБ")
    ap.add_argument("--sfx-db", type=float, default=-6.0, help="громкость звуков игры, дБ")
    ap.add_argument("--loudness", type=float, default=-11.0, help="итоговая громкость, LUFS")
    ap.add_argument("--reencode", action="store_true", help="перекодировать видео (новая запись кадров)")
    a = ap.parse_args()

    frames = movie_frames(movie)
    length = frames / FPS
    video = SRC / "video.mp4"
    if a.reencode or not video.exists():
        print(f"видео: {frames} кадров → {video}", flush=True)
        run(["nice", "ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", str(SRC / "f%08d.png"),
             "-frames:v", str(frames), "-vf", "scale=1920:1080:flags=lanczos,format=yuv420p", "-c:v", "libx264",
             "-preset", "slow", "-crf", "18", "-profile:v", "high", "-r", str(FPS), "-an", str(video)])
    track = ROOT / "assets" / "music" / a.track
    zoom = movie["scenes"][0]
    rise = float(zoom.get("zoom_time", 4.3)) if zoom.get("title") == "zoom" else 0.0
    # нарастание музыки как в игре: MUSIC_FROM + (1 − MUSIC_FROM)·(t/rise)^1.6, затем полная
    gain = (f"if(lt(t,{rise}),{MUSIC_FROM}+{1 - MUSIC_FROM}*pow(t/{rise},1.6),1)" if rise > 0 else "1")
    mix = (f"[1:a]atrim=0:{length:.3f},asetpts=PTS-STARTPTS,volume={a.sfx_db}dB[s];"
           f"[2:a]atrim=0:{length:.3f},asetpts=PTS-STARTPTS,volume='{gain}':eval=frame,volume={a.music_db}dB[m];"
           f"[s][m]amix=inputs=2:normalize=0:duration=longest,"
           f"loudnorm=I={a.loudness}:TP=-1.5:LRA=11,aresample=192000,alimiter=limit=0.84:level=false,"
           f"aresample=48000,afade=t=out:st={length - END_FADE:.2f}:d={END_FADE}[a]")
    run(["nice", "ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(SRC / "f.wav"), "-i", str(track),
         "-filter_complex", mix, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-t", f"{length:.3f}", "-movflags", "+faststart", str(OUT)])
    print(f"готово: {OUT} ({length:.1f} с; музыка {a.track} {a.music_db:+g} дБ, звуки {a.sfx_db:+g} дБ)")


if __name__ == "__main__":
    sys.exit(main())
