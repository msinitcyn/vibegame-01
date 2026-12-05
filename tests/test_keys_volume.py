"""Назначение клавиш и громкость в настройках."""
import pygame

from duel import keys, settings
from tests.conftest import DT


def test_labels():
    assert keys.label(pygame.KSCAN_W) == "W" and keys.label(pygame.KSCAN_SPACE) == "Space"
    assert keys.label(pygame.KSCAN_LEFT) == "←" and keys.label(pygame.KSCAN_KP_5) == "Num 5"
    assert keys.label(pygame.KSCAN_F1) == "F1"


def test_assign_swaps_and_keeps_only_changes():
    custom = keys.assign({}, "blue", "up", 0, pygame.KSCAN_S)      # S занята «вниз» — обмен
    cur = keys.current(custom)
    assert cur["blue"]["up"][0] == pygame.KSCAN_S and cur["blue"]["down"][0] == pygame.KSCAN_W
    custom = keys.assign(custom, "blue", "up", 0, pygame.KSCAN_W)  # обратно — изменений нет
    assert custom == {}
    custom = keys.assign({}, "blue", "fire", 0, pygame.KSCAN_RETURN)   # Enter правого — меняются
    cur = keys.current(custom)
    assert cur["blue"]["fire"][0] == pygame.KSCAN_RETURN and cur["red"]["fire"][0] == pygame.KSCAN_SPACE


def test_bad_saved_keys_ignored_and_old_format_read():
    cur = keys.current({"blue": {"fire": "x", "up": pygame.KSCAN_ESCAPE, "nope": 5}, "green": {}})
    assert cur == {g: {a: list(p) for a, p in acts.items()} for g, acts in keys.DEFAULT_KEYS.items()}
    cur = keys.current({"blue": {"fire": pygame.KSCAN_F}})        # старый вид — одно число: основная
    assert cur["blue"]["fire"] == [pygame.KSCAN_F, keys.M_LEFT]


def test_keys_screen_assigns_and_game_uses_it(game):
    game.state = "settings"
    game.settings_view.index = game.settings_view.rows.index("keys")
    game.on_key(pygame.KSCAN_RETURN)
    assert game.state == "keys"
    game.draw_keys()
    game.keys_view.row = keys.ACTIONS.index("fire")
    game.on_key(pygame.KSCAN_RETURN)              # ждём клавишу
    assert game.keys_view.wait == ("blue", "fire", 0)
    game.draw_keys()
    game.on_key(pygame.KSCAN_ESCAPE)              # служебную нельзя — отмена
    assert game.keys_view.wait is None
    game.on_key(pygame.KSCAN_RETURN)
    game.on_key(pygame.KSCAN_F5)
    assert game.keys_view.wait and game.keys_view.msg
    game.on_key(pygame.KSCAN_F)                   # выстрел — F
    assert settings.load()["keys"] == {"blue": {"fire": [pygame.KSCAN_F, keys.M_LEFT]}}
    game.start()
    game.match.start()                            # старт: посохи заряжены
    b = game.match.blue
    game.state = "play"
    game.on_key(pygame.KSCAN_SPACE)               # Пробел больше не стреляет
    game.update(DT)
    assert not game.match.bullets
    game.on_key(pygame.KSCAN_F)
    game.update(DT)
    assert [x.owner for x in game.match.bullets] == [b]
    game.settings["keys"] = {}
    game.apply_keys()


def test_slot_labels_follow_keys(game):
    game.settings["keys"] = keys.assign({}, "blue", "item1", 0, pygame.KSCAN_Z)
    game.apply_keys()
    assert game.slot_key("blue", 0) == "Z" and game.slot_key("red", 0) == "9"
    game.draw()
    game.keys_pick(0, game.KEY_ROWS + 1)              # «Сбросить по умолчанию»
    assert game.settings["keys"] == {} and game.slot_key("blue", 0) == "1"


def test_volume_rows(game, monkeypatch):
    calls = []
    monkeypatch.setattr(game.app.audio, "set_volumes", lambda music=None, sfx=None: calls.append((music, sfx)))
    played = []
    monkeypatch.setattr(game.app.audio, "melee", lambda: played.append(1))
    game.state = "settings"
    game.settings_view.index = game.settings_view.rows.index("music")
    for _ in range(3):
        game.on_key(pygame.KSCAN_LEFT)
    assert settings.load()["music_volume"] == 2 and calls[-1] == (2, 5)
    game.settings_view.index = game.settings_view.rows.index("sfx")
    for _ in range(9):
        game.on_key(pygame.KSCAN_RIGHT)
    assert settings.load()["sfx_volume"] == 10 and played    # больше 10 не бывает, пробный звук звучал
    game.draw_settings()
    game.settings["music_volume"] = game.settings["sfx_volume"] = 5
    settings.save(game.settings)


def test_audio_scales_volumes():
    from duel.audio import Audio
    from duel.config import SFX_VOLUME
    a = Audio()
    if not a.enabled or not a.shots:
        return
    snd = a.shots["blue"]
    base = a.base[snd]
    a.set_volumes(0, 0)
    assert a.volume_of(snd) == 0 and pygame.mixer.music.get_volume() == 0
    a.set_volumes(5, 10)
    assert abs(a.volume_of(snd) - min(1.0, base * SFX_VOLUME * 2)) < 0.02
    a.set_volumes(5, 5)                                       # обычный уровень — заметно тише своей громкости
    assert SFX_VOLUME < 0.5 and abs(a.volume_of(snd) - base * SFX_VOLUME) < 0.02
    ch = a.play(snd)                                          # громкость — на канале (в браузере звук её не помнит)
    if ch is not None:
        assert abs(ch.get_volume() - a.volume_of(snd)) < 0.02 and snd.get_volume() == 1.0
