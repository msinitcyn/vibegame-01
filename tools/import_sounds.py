"""Звуки с Pixabay: raw/<оригинальное имя>.<назначение>.mp3 -> assets/sounds/<назначение>.mp3.

    .venv/bin/python tools/import_sounds.py              # новые звуки из raw/
    .venv/bin/python tools/import_sounds.py --compress   # сжать то, что уже лежит в assets (звуки и музыку)

Сжимает (нужен ffmpeg): клиент качает пакет при первом запуске, а с Pixabay файлы приходят по 256 кбит/с.
Звук — моно, VBR около 50–70 кбит/с, громкость как у исходного; музыка — стерео, около 130 кбит/с.
Сжатое второй раз не трогает. Проверка — tests/test_sound_files.py. Записывает источники в assets/sounds/SOURCES.md:
назначение, оригинальное имя (в нём автор) и номер на Pixabay. Папка raw/ — черновая,
в git не идёт. Обрезка, склейка шагов, громкость — числа в assets/sounds/edits.json и duel/config/visual.py.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
OUT = ROOT / "assets" / "sounds"
SOURCES = OUT / "SOURCES.md"
MUSIC = re.compile(r"^(background|backgound|menu)")     # такие назначения — музыка, не звуки
HEAD = ("# Источники звуков\n\nВсе звуки — с [Pixabay](https://pixabay.com/sound-effects/) по Pixabay Content License "
        "(можно в игре, указывать автора не обязательно). Оригинальное имя файла содержит автора и номер звука.\n\n"
        "| Файл в игре | Оригинальное имя | Номер |\n|---|---|---|\n")


def ffmpeg(*args):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])
    return r.stderr


def levels(path, *flt):
    """(средняя, пиковая) громкость файла, дБ; flt — фильтры перед замером."""
    log = ffmpeg("-i", path, "-af", ",".join([*flt, "volumedetect"]), "-f", "null", "-")
    return tuple(float(re.search(rf"{k}_volume: (-?[\d.]+) dB", log).group(1)) for k in ("mean", "max"))


MONO = "pan=mono|c0=0.5*c0+0.5*c1"


def is_compressed(path, music=False):
    """Уже сжат нами: звук — моно, музыка и звук — не больше своего битрейта."""
    log = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels,bit_rate:format=bit_rate", "-of",
                          "default=nw=1", str(path)], capture_output=True, text=True, check=True).stdout
    rate = int(re.findall(r"bit_rate=(\d+)", log)[-1])
    channels = int(re.search(r"channels=(\d+)", log).group(1))
    return rate <= 190_000 if music else (channels == 1 and rate <= 110_000)


def compress(src, dst, music=False):
    """Сжать src в dst. Пишем рядом и подменяем: на старый файл могут быть жёсткие ссылки из собранных пакетов."""
    tmp = dst.with_name(dst.name + ".tmp.mp3")
    if music:
        ffmpeg("-i", src, "-map", "0:a", "-map_metadata", "-1", "-codec:a", "libmp3lame", "-q:a", "5", tmp)
    else:
        stereo = "channels=2" in subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=channels", "-of",
                                                 "default=nw=1", str(src)], capture_output=True, text=True).stdout
        flt = [MONO] if stereo else []
        mean, _ = levels(src)
        mono_mean, mono_peak = levels(src, *flt)
        gain = min(mean - mono_mean, max(0.0, -0.5 - mono_peak))     # сведение в моно тише — вернуть, но без хрипа
        ffmpeg("-i", src, "-map", "0:a", "-map_metadata", "-1", "-af", ",".join([*flt, f"volume={gain:.2f}dB"]),
               "-codec:a", "libmp3lame", "-q:a", "5", tmp)
    os.replace(tmp, dst)


def compress_assets():
    for folder, music in ((OUT, False), (OUT.parent / "music", True)):
        for f in sorted(folder.glob("*.mp3")):
            if is_compressed(f, music):
                continue
            was = f.stat().st_size
            compress(f, f, music)
            print(f"{folder.name}/{f.name}: {was // 1024} -> {f.stat().st_size // 1024} КБ")


def parse(name):
    """«author-title-123.purpose.mp3» -> (purpose, original, number)."""
    stem, purpose, _ = name.rsplit(".", 2)
    m = re.search(r"-(\d{4,})$", stem)          # номер Pixabay — длинный; «take-1» — свой звук
    return purpose, stem + ".mp3", m.group(1) if m else ""


def read_rows():
    rows = {}
    if SOURCES.exists():
        for line in SOURCES.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 3 and cells[0].endswith(".mp3") and not cells[0].startswith("-"):
                rows[cells[0]] = cells
    return rows


def main():
    if not shutil.which("ffmpeg"):
        raise SystemExit("нужен ffmpeg: sudo apt install ffmpeg")
    if "--compress" in sys.argv:
        compress_assets()
        return
    rows = read_rows()
    for f in sorted(RAW.glob("*.*.mp3")):
        purpose, original, number = parse(f.name)
        if MUSIC.match(purpose):              # музыка (фоновая, меню) — не звук: в assets/music руками
            print(f"{f.name}: музыка — пропускаю (кладётся в assets/music, источник — assets/music/SOURCES.md)")
            continue
        target = f"{purpose}.mp3"
        compress(f, OUT / target)
        rows[target] = [target, original, number]
        print(f"{f.name} -> assets/sounds/{target}")
        if not number:                        # без номера Pixabay — свой звук (сгенерирован автором игры)
            rows[target] = [target, "свой (сгенерирован автором игры)", "—"]
    rows = {k: r for k, r in rows.items() if (OUT / k).exists()}    # файл удалили — и строку
    SOURCES.write_text(HEAD + "".join(f"| {' | '.join(r)} |\n" for _, r in sorted(rows.items())), encoding="utf-8")
    print("источники:", SOURCES.relative_to(ROOT))


if __name__ == "__main__":
    main()
