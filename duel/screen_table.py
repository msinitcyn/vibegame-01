"""Экраны приложения вне партии — таблица вместо цепочек «if self.state == …» в каждом обработчике.

У экрана (Game.state) — чем рисуется кадр, как разбираются клавиши, как геймпад превращается в клавиши и что нужно
сделать за кадр до рисования (слушать лобби, искать серверы…). Ввод (on_key, pad_keys) и кадр (screen_frame)
берут это отсюда; новый экран — новая строка таблицы и его методы у Game.
"""
from dataclasses import dataclass

import pygame

from .gamepad import PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_UP


@dataclass(frozen=True)
class Screen:
    draw: str = None              # метод Game: нарисовать кадр; None — кадр рисует не screen_frame
    key: str = None               # метод Game: клавиша (scancode); None — клавиши разбирает не таблица
    pad: str = None               # раскладка геймпада (PAD_LAYOUTS); None — геймпад разбирает on_pad
    prep: str = None              # метод Game (dt): что сделать за кадр до рисования
    draw_dt: bool = False         # draw принимает dt (ролик)


SCREENS = {
    "menu": Screen("draw_menu", "menu_key", "menu"),
    "update": Screen(None, "update_key", "ok_back"),
    "movie": Screen("movie_frame", None, "back", draw_dt=True),
    "crash_ask": Screen("draw_crash_ask", "crash_ask_key"),
    "lang_pick": Screen("draw_lang_pick", "lang_pick_key", "up_ok"),
    "help": Screen("draw_help", "help_key", "full"),
    "settings": Screen("draw_settings", "settings_key", "full", "prep_settings"),
    "keys": Screen("draw_keys", "keys_key", "full", "prep_settings"),
    "replays": Screen("draw_replays", "replays_key", "list"),
    "addons": Screen("draw_addons", "addons_key", "full"),
    "addon": Screen("draw_addon", "addon_key", "full"),
    "admin": Screen("draw_admin", "admin_key", "full", "prep_lobby"),
    "pick": Screen("draw_pick", "pick_key"),
    "join": Screen("draw_join", "join_key", "list", "prep_join"),
    "lobby": Screen("draw_lobby_screen", "lobby_key", "lobby", "prep_lobby"),
    "recent": Screen("draw_recent", "recent_key", "full", "prep_lobby"),
    "entry": Screen("draw_entry", "entry_key", "list", "prep_lobby"),
    "entering": Screen("draw_entering", "entering_key", "list", "prep_lobby"),
    "account": Screen("draw_account", "account_key", "back", "prep_lobby"),
}


def pad_layouts():
    """Раскладки геймпада меню-экранов: кнопка -> клавиша."""
    B = pygame
    up = {B.CONTROLLER_BUTTON_DPAD_UP: B.KSCAN_UP, PAD_UP: B.KSCAN_UP,
          B.CONTROLLER_BUTTON_DPAD_DOWN: B.KSCAN_DOWN, PAD_DOWN: B.KSCAN_DOWN}
    sides = {B.CONTROLLER_BUTTON_DPAD_LEFT: B.KSCAN_LEFT, PAD_LEFT: B.KSCAN_LEFT,
             B.CONTROLLER_BUTTON_DPAD_RIGHT: B.KSCAN_RIGHT, PAD_RIGHT: B.KSCAN_RIGHT}
    ok = {B.CONTROLLER_BUTTON_A: B.KSCAN_RETURN}
    back = {b: B.KSCAN_ESCAPE for b in (B.CONTROLLER_BUTTON_X, B.CONTROLLER_BUTTON_B,   # □, ○, Start — назад
                                        B.CONTROLLER_BUTTON_START)}
    return {
        "menu": {**up, **ok, B.CONTROLLER_BUTTON_START: B.KSCAN_RETURN},
        "ok_back": {**ok, **back},
        "back": back,                                  # ролик, ввод имени и пароля: только «назад»
        "up_ok": {**up, **ok},
        "full": {**up, **sides, **ok, **back},
        "list": {**up, **ok, **back},
        "lobby": {**up, **ok, **back, B.CONTROLLER_BUTTON_Y: B.KSCAN_F},     # △ — ищу соперника
        "pause": {**up, **ok, **back},
    }
