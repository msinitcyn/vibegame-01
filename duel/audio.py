"""Музыка, звуки выстрелов и артефактов."""

import array
import json
import random
import time
from .platform import MP3, OGG, WEB, media, media_mask
from pathlib import Path

import pygame

from .config import (
    DEATH_SOUND,
    HIT_SOUND,
    ITEM_SOUNDS,
    LOOP_FADE_MS,
    LOOP_SOUNDS,
    MUSIC,
    MUSIC_DIR,
    MUSIC_FADE_MS,
    MUSIC_GAIN,
    MUSIC_VOLUME,
    SFX_VOLUME,
    SHOOT_VOLUME,
    SOUNDS_DIR,
)

def music_files(mask):
    """Треки по маске в assets/music. В браузере лежат .ogg (их делает сборка), на компьютере — .mp3:
    пробуем маску для этой платформы, потом и .ogg, и .mp3 — что найдётся (в браузере перевод маски
    однажды не сработал, и ролик остался без музыки)."""
    for m in dict.fromkeys([media_mask(mask), mask.replace(MP3, OGG), mask.replace(OGG, MP3)]):
        files = sorted(MUSIC_DIR.glob(m))
        if files:
            return files
    return []


MUSIC_END = pygame.USEREVENT + 1     # событие «трек закончился»


def _edit(snd, spec, fmt):
    """Правка звука по спецификации из edits.json: обрезка, склейка кусочков, усиление, плавность.
    Работает с 16-битным звуком (так микшер запускается всегда); иначе звук как есть."""
    freq, size, ch = fmt
    if not spec or size != -16:
        return snd
    a = array.array("h", snd.get_raw())
    frames = len(a) // ch

    def part(start, length=None):
        i = max(0, int(start * freq)) * ch
        j = frames * ch if length is None else min(frames * ch, i + int(length * freq) * ch)
        return a[i:j]

    if spec.get("cuts"):                          # шаги: кусочки через every секунд, по кругу
        every = int(float(spec.get("every", 0.3)) * freq) * ch
        out = array.array("h", bytes(2 * every * len(spec["cuts"])))
        for k, (start, length) in enumerate(spec["cuts"]):
            piece = part(float(start), float(length))[:every]
            out[k * every:k * every + len(piece)] = piece
        a = out
    else:
        start = float(spec.get("start", 0.0))
        end = spec.get("end")
        a = part(start, None if end is None else float(end) - start)
    gain = float(spec.get("gain", 1.0))
    if gain != 1.0:
        a = array.array("h", (max(-32768, min(32767, int(v * gain))) for v in a))
    n = len(a) // ch
    for key, rising in (("fade_in", True), ("fade_out", False)):
        m = min(n, int(float(spec.get(key, 0)) * freq))
        for f in range(m):
            k = f / m if rising else (m - f) / m
            base = (f if rising else n - m + f) * ch
            for c in range(ch):
                a[base + c] = int(a[base + c] * k)
    return pygame.mixer.Sound(buffer=a.tobytes())


class Audio:
    """Фоновая музыка и звуки выстрелов. Без звуковой карты игра работает молча."""

    def __init__(self):
        self.shots = {}
        self.items = {}               # артефакт -> звук применения
        self.base = {}                # звук -> громкость при уровне 5
        self.music_level = self.sfx_level = 5
        self.music_fade = 1.0                 # множитель громкости музыки (ролик: нарастает, пока летит надпись)
        self.enabled = False
        self.kind = None              # какая музыка сейчас: menu / game
        self.loop_sounds = {}         # звук-цикл (шаги, чужая земля, ледяная тропа) -> Sound
        self.loops = {}               # (кто, звук) -> Channel: что сейчас звучит циклом
        self.fading = {}              # Channel -> до какого времени (monotonic) он затухает сам; потом — заглушить
        self.channels = []            # все каналы микшера: циклы занимают их явно
        self.hit_sound = None
        self.death_sound = None
        self.track = None
        try:
            pygame.mixer.init()
        except pygame.error as e:
            print("Звук отключён:", e)
            return
        self.enabled = True
        self.tracks = {k: music_files(mask) for k, mask in MUSIC.items()}
        for k, files in self.tracks.items():
            if not files:
                print(f"Нет музыки «{k}» ({MUSIC[k]})")
        pygame.mixer.music.set_volume(MUSIC_VOLUME)
        pygame.mixer.music.set_endevent(MUSIC_END)
        pygame.mixer.set_num_channels(32)         # шаги магов и двойников, огонь, выстрелы — одновременно
        self.channels = [pygame.mixer.Channel(i) for i in range(pygame.mixer.get_num_channels())]
        try:
            self.edits = json.loads((SOUNDS_DIR / "edits.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.edits = {}
        fmt = pygame.mixer.get_init()
        # у каждого игрока свой звук выстрела; shoot03.mp3 — звук ближнего удара
        for who, fname in (("blue", "shoot01.mp3"), ("red", "shoot02.mp3"), ("melee", "shoot03.mp3")):
            try:
                snd = pygame.mixer.Sound(str(media(SOUNDS_DIR / fname)))
                self.shots[who] = snd             # громкость — на канале при проигрывании (play)
                self.base[snd] = SHOOT_VOLUME
            except (pygame.error, FileNotFoundError) as e:
                print(f"Не загрузился {fname}:", e)
        for kind, (fname, volume) in ITEM_SOUNDS.items():
            snd = self.load(fname, volume, fmt)
            if snd:
                self.items[kind] = snd
        for kind, (fname, volume) in LOOP_SOUNDS.items():
            snd = self.load(fname, volume, fmt)
            if snd:
                self.loop_sounds[kind] = snd
        self.hit_sound = self.load(*HIT_SOUND, fmt)
        self.death_sound = self.load(*DEATH_SOUND, fmt)

    def load(self, fname, volume, fmt):
        """Звук из assets/sounds с правкой из edits.json (по имени файла без .mp3). Нет файла — None."""
        try:
            snd = _edit(pygame.mixer.Sound(str(media(SOUNDS_DIR / fname))), self.edits.get(Path(fname).stem), fmt)
        except (pygame.error, FileNotFoundError) as e:
            print(f"Не загрузился {fname}:", e)
            return None
        self.base[snd] = volume               # громкость — на канале при проигрывании (play)
        return snd

    def set_volumes(self, music=None, sfx=None):
        """Громкость из настроек: 0–10, 5 — как задумано (MUSIC_VOLUME; звуки — свои громкости × SFX_VOLUME), 0 — тишина."""
        if music is not None:
            self.music_level = max(0, min(10, music))
        if sfx is not None:
            self.sfx_level = max(0, min(10, sfx))
        if not self.enabled:
            return
        self.apply_music_volume()
        if self.sfx_level <= 0:                   # тишина: циклы не дожидаются fade-in
            for key, channel in list(self.loops.items()):
                snd = self.loop_sounds.get(key[-1])
                if snd is not None and channel.get_sound() is snd:
                    channel.stop()
            self.loops.clear()
        else:
            for key, channel in list(self.loops.items()):   # звучащие циклы — сразу с новой громкостью
                snd = self.loop_sounds.get(key[-1])
                if snd is None or channel.get_sound() is not snd:
                    self.loops.pop(key)                      # канал занял другой звук — заведём заново
                else:
                    self._set_channel_volume(channel, snd)

    def apply_music_volume(self):
        """Громкость музыки: уровень из настроек × MUSIC_VOLUME × громкость этого трека (MUSIC_GAIN)."""
        gain = MUSIC_GAIN.get(Path(self.track).stem, 1.0) if self.track else 1.0
        pygame.mixer.music.set_volume(min(1.0, MUSIC_VOLUME * gain * self.music_fade * self.music_level / 5))

    def set_music_fade(self, k):
        """Множитель громкости музыки 0..1 (ролик); меняется заметно — сразу на музыку."""
        k = max(0.0, min(1.0, float(k)))
        if abs(k - self.music_fade) >= 0.01 or (k in (0.0, 1.0) and k != self.music_fade):
            self.music_fade = k
            if self.enabled:
                self.apply_music_volume()

    def movie_music(self, mask):
        """Музыка ролика: файлы по маске в assets/music (нет маски или файлов — тишина)."""
        mask = str(mask) if mask else None        # всегда обычная строка (в браузере пришло нечто «как строка»)
        same = next((k for k, m in MUSIC.items() if media_mask(m) == media_mask(mask) and self.tracks.get(k)), None)
        # та же маска, что у музыки игры (фоновые) — те же треки, что нашлись при запуске
        files = list(self.tracks[same]) if same else (music_files(mask) if (self.enabled and mask) else [])
        if not files:
            self.music("quiet")
            return
        if self.tracks.get("movie") != files:
            self.tracks["movie"] = files
            self.kind = None                  # другой ролик — начать заново
        self.music("movie")

    def music(self, kind):
        """Включить музыку нужного вида (menu / game; quiet — плавно выключить); если она уже играет — ничего не делать."""
        if not self.enabled or kind == self.kind:
            return
        self.kind = kind
        self.track = None
        self.play_next()

    def play_next(self):
        if self.kind == "quiet":              # тишина (сценки в справке — слышны их звуки): плавно гасим
            if WEB:
                pygame.mixer.music.stop()     # в браузере затухание не срабатывает — музыка играла бы дальше
            else:
                pygame.mixer.music.fadeout(MUSIC_FADE_MS)
            return
        files = self.tracks.get(self.kind) or []
        if not files:
            pygame.mixer.music.stop()
            return
        # следующий трек — случайный, но не тот же самый, если есть выбор
        choices = [f for f in files if f != self.track] or files
        self.track = random.choice(choices)
        try:
            pygame.mixer.music.load(self.track)
            self.apply_music_volume()             # у трека может быть своя громкость
            # в игре и в ролике — по одному треку, потом следующий (вперемешку); в меню — один по кругу.
            # В браузере без плавного начала: там нарастание уводит громкость на полную
            loops = 0 if self.kind in ("game", "movie") else -1
            if WEB:
                pygame.mixer.music.play(loops)
            else:
                pygame.mixer.music.play(loops, fade_ms=MUSIC_FADE_MS)
            self.apply_music_volume()             # и после начала: браузер громкость до play() не помнит
        except pygame.error as e:
            print(f"Не играет {self.track.name}:", e)

    def on_music_end(self):
        # событие приходит и когда мы сами меняем трек — тогда музыка уже снова играет
        if self.enabled and self.kind in ("game", "movie") and not pygame.mixer.music.get_busy():
            self.play_next()

    def volume_of(self, snd):
        """Громкость звука сейчас: его громкость × SFX_VOLUME × уровень из настроек."""
        return min(1.0, self.base.get(snd, 1.0) * SFX_VOLUME * self.sfx_level / 5)

    def _set_channel_volume(self, channel, snd):
        """Громкость на канале: в браузере громкость самого звука не действует."""
        try:
            channel.set_volume(self.volume_of(snd))
        except (pygame.error, AttributeError):
            pass

    def _free_channel(self):
        """Свободный канал для цикла; None — все заняты, попробуем в следующем кадре."""
        for channel in self.channels:
            if not channel.get_busy():
                return channel
        return None

    def _start_loop(self, snd):
        """Начать цикл на свободном канале. Канал хранится только у этого цикла, поэтому
        звук выстрела/артефакта его не займёт, пока цикл играет."""
        channel = self._free_channel()
        if channel is None:
            return None
        self.fading.pop(channel, None)
        # громкость — ДО запуска: плавное нарастание SDL_mixer идёт к громкости канала на момент play
        # (поставленная после — затиралась нарастанием, и шаги звучали громкостью прошлого звука канала)
        self._set_channel_volume(channel, snd)
        try:
            channel.play(snd, loops=-1, fade_ms=0 if WEB else LOOP_FADE_MS)
        except pygame.error:
            return None
        self._set_channel_volume(channel, snd)
        return channel

    def _fade_loop(self, channel):
        """Плавно погасить цикл. SDL_mixer не гасит канал, у которого громкость ещё 0 (только начал нарастать), —
        поэтому запоминаем срок: не затих к сроку — заглушит уборка в set_loops."""
        channel.fadeout(LOOP_FADE_MS)
        self.fading[channel] = time.monotonic() + LOOP_FADE_MS / 1000 + 0.1

    def _sweep_loops(self):
        """Уборка: канал играет звук-цикл, но ни одному ключу не принадлежит и не затухает — заглушить.
        Так цикл не может «застрять» до конца игры (горение на чужой земле, шаги)."""
        owned = {id(ch) for ch in self.loops.values()}
        loop_snds = {id(s) for s in self.loop_sounds.values()}
        now = time.monotonic()
        for channel in self.channels:
            if not channel.get_busy():
                self.fading.pop(channel, None)
                continue
            if id(channel) in owned:
                continue
            snd = channel.get_sound()
            if snd is None or id(snd) not in loop_snds:
                continue
            until = self.fading.get(channel)
            if until is not None and now < until:
                continue
            channel.stop()
            self.fading.pop(channel, None)

    def play(self, snd, **kw):
        """Проиграть звук с нужной громкостью. Громкость ставится и на канал: в браузере громкость
        самого звука не действует — без этого всё звучало на полную. При нулевой громкости звук
        вообще не запускается: иначе fade-in успевает дать слышимый щелчок/шаг."""
        if self.sfx_level <= 0:
            return None
        channel = snd.play(**kw)
        if channel is not None:
            self._set_channel_volume(channel, snd)
        return channel

    def item(self, kind):
        """Звук применённого артефакта (если у него есть свой)."""
        snd = self.items.get(kind)
        if snd:
            self.play(snd)

    def hit(self):
        """Пуля (или луч) попала в мага."""
        if self.hit_sound:
            self.play(self.hit_sound)

    def death(self):
        """Маг погиб."""
        if getattr(self, "death_sound", None):
            self.play(self.death_sound)

    def set_loops(self, wanted):
        """Звуки-циклы: wanted — {(откуда, кто, звук)}; новые — включить, пропавшие — плавно выключить.

        Цикл жив, только пока на его канале звучит его же Sound: канал могли остановить или занять
        другим звуком, и одного `get_busy()` для этого мало. Поэтому каждый кадр сверяем пару
        «канал — звук», а не только «канал занят»."""
        if not self.enabled:
            return
        if self.sfx_level <= 0:                  # тишина: новые циклы не начинаем, старые глушим
            for key, channel in list(self.loops.items()):
                snd = self.loop_sounds.get(key[-1])
                if snd is not None and channel.get_sound() is snd:
                    channel.stop()
            self.loops.clear()
            return
        for key, channel in list(self.loops.items()):
            snd = self.loop_sounds.get(key[-1])
            if key not in wanted:
                self.loops.pop(key)
                if snd is not None and channel.get_sound() is snd:
                    self._fade_loop(channel)
            elif snd is None or channel.get_sound() is not snd:
                self.loops.pop(key)              # канал занял другой звук — не глушим его
            elif not channel.get_busy():
                self.loops.pop(key)              # звук кончился/остановлен — заведём заново
        for key in wanted:
            snd = self.loop_sounds.get(key[-1])
            if snd is not None and key not in self.loops:
                channel = self._start_loop(snd)
                if channel is not None:
                    self.loops[key] = channel
        self._sweep_loops()

    def stop_sounds(self):
        """Тишина: все звуки и циклы (музыка — своя). Сменили сценку в справке — старая не звучит."""
        if self.enabled:
            pygame.mixer.stop()
        self.loops = {}
        self.fading = {}

    def melee(self):
        self.shoot("melee")

    def shoot(self, who):
        snd = self.shots.get(who)
        if snd:
            self.play(snd)
