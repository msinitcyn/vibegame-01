"""Хеши кадров отрисовки партии: HUD, магазин, пауза и предпросмотр — до и после A12-2.

Время замораживается, мышь и снимок заданы явно; кадр рисуется в dummy-видео. Если меняется
отрисовка намеренно — пересохранить: UI_FRAMES_SAVE=1 pytest -q tests/test_ui_frames.py
"""
import hashlib
import json
import os
from pathlib import Path

import pygame
import pytest

from duel.i18n import set_lang
import duel.config


@pytest.fixture(autouse=True)
def forest(monkeypatch):
    """Кадры — с лесом, как в игре."""
    monkeypatch.setattr(duel.config, "FOREST", True)

FRAMES = Path(__file__).resolve().parent / "data" / "ui_frames.json"
TICKS = 123456


def _freeze(monkeypatch):
    monkeypatch.setattr(pygame.time, "get_ticks", lambda: TICKS)


def _base(game, mode="1v1"):
    game.start(mode=mode)
    game.restart()
    game.state = "play"
    game.session.paused = False
    game.play_view.countdown = 0.0
    game.play_view.go_flash = 0.0
    game.play_view.popups = []
    game.play_view.win_time = 0
    game.mouse_captured = False
    game.ui_mouse = None
    game.mouse_pos = None
    game.chat.reset()
    game.layout = None


def _hud_1v1(game):
    _base(game)


def _hud_2v2(game):
    _base(game, mode="2v2")


def _shop(game):
    _base(game)
    m = game.session.match
    shop = next(s for s in m.shops if s.kind == m.blue.team)
    m.blue.x, m.blue.y = shop.x, shop.y
    game.refresh_snap()
    game.layout = game.build_frame_layout()
    rows = list(game.layout.shops)
    assert rows
    game.ui_mouse = rows[0]["rect"].center


def _pause(game):
    _base(game)
    game.session.paused = True
    game.pause_index = 0


def _preview(game):
    _base(game)
    game.session.match.blue.items[0] = "firering"
    game.refresh_snap()
    game.armed["blue"] = (0, "firering")
    game.mouse_pos = (500, 350)


SCENES = {
    "hud_1v1": _hud_1v1,
    "hud_2v2": _hud_2v2,
    "shop": _shop,
    "pause": _pause,
    "preview": _preview,
}


def _hash(surface):
    return hashlib.sha256(pygame.image.tobytes(surface, "RGB")).hexdigest()


@pytest.mark.parametrize("name", sorted(SCENES))
def test_ui_frame_hashes(game, monkeypatch, name):
    set_lang("en")                    # кадры сняты по-английски; прошлые тесты могли сменить язык
    _freeze(monkeypatch)
    SCENES[name](game)
    game.draw()
    got = _hash(game.app.screen)
    if os.environ.get("UI_FRAMES_SAVE"):
        saved = json.loads(FRAMES.read_text()) if FRAMES.exists() else {}
        saved[name] = got
        FRAMES.parent.mkdir(parents=True, exist_ok=True)
        FRAMES.write_text(json.dumps(saved, indent=1, sort_keys=True))
        return
    assert got == json.loads(FRAMES.read_text())[name]
