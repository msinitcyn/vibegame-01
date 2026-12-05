"""Мышь в меню: наведение выбирает пункт, левая кнопка нажимает, правая — назад."""
import pygame

from duel import i18n
from duel.config import WIDTH
from tests.test_heroes import pick_lineup


def redraw(game, draw):
    game.hits = []
    draw()


def point(game, i=None, pred=None):
    """Центр отмеченного места: по номеру или первого, подходящего под условие (по Rect)."""
    hits = [h for h in game.hits if pred is None or pred(h[0])]
    return hits[i or 0][0].center


def click(game, pos, button=1):
    game.on_mouse_move(pos)
    game.on_mouse_button(button)


def test_menu_hover_and_click(game):
    game.state = "menu"
    game.menu_index = 0
    redraw(game, game.draw_menu)
    help_i = game.menu.index("help")
    pos = game.hits[help_i][0].center
    game.on_mouse_move(pos)
    assert game.menu_index == help_i                  # наведение выбирает
    game.on_mouse_button(1)
    assert game.state == "help"
    click(game, (10, 400), button=3)                  # правая — назад
    assert game.state == "menu"
    click(game, (10, 400), button=3)                  # в главном меню правая ничего не делает (Esc — выход!)
    assert game.state == "menu"
    redraw(game, game.draw_menu)
    pygame.event.clear(pygame.QUIT)
    click(game, (70, game.app.screen.get_height() - 30))  # «Выход»
    assert pygame.event.get(pygame.QUIT)


def test_help_tabs_list_and_back_button(game):
    game.state, game.help_page, game.help_index, game.help_full = "help", 0, 0, False
    redraw(game, game.draw_help)
    tabs = sorted((h for h in game.hits if h[0].h == 34), key=lambda h: h[0].x)
    click(game, tabs[1][0].center)                    # вкладка первого героя
    assert game.help_page == 1
    redraw(game, game.draw_help)
    rows = [h for h in game.hits if h[0].w == 300]
    game.on_mouse_move(rows[1][0].center)             # наведение — выбрать
    assert game.help_index == 1
    click(game, rows[1][0].center)                    # щелчок по выбранному — подробнее
    assert game.help_full
    redraw(game, game.draw_help)
    click(game, (500, 400))                           # щелчок — назад к списку
    assert not game.help_full
    redraw(game, game.draw_help)
    click(game, (44, 30))                             # «←»
    assert game.state == "menu"


def test_settings_arrows_by_half(game):
    game.state, game.settings_view.index = "settings", 0
    redraw(game, game.draw_settings)
    lang = game.hits[game.settings_view.rows.index("lang")][0]
    click(game, (lang.right - 20, lang.centery))      # правая половина — «▶» (язык пока один)
    assert i18n.get_lang() == "en"
    redraw(game, game.draw_settings)
    click(game, (lang.left + 20, lang.centery))       # левая — «◀»
    assert i18n.get_lang() == "en"
    redraw(game, game.draw_settings)
    back = game.hits[game.settings_view.rows.index("back")][0]
    click(game, back.center)
    assert game.state == "menu"


def test_pick_heroes_with_mouse(game):
    game.settings["aim_mode"] = "move"
    game.open_pick(10)
    from duel.screen_pick import BUTTON_H, BUTTON_W, grid_layout
    size = grid_layout(6, WIDTH // 2)[2]
    redraw(game, game.draw_pick)
    heroes = [h[0] for h in game.hits if h[0].w == size and h[0].h == size and h[0].x < WIDTH // 2]
    click(game, heroes[1].center)                  # смотреть второго героя
    ses = game.pick_ctl.session
    assert ses.current("blue") == ses.pool[1]
    pick_lineup(game, "red", ["frost"])            # правый уже готов
    redraw(game, game.draw_pick)
    ready = next(h[0] for h in game.hits if h[0].w == BUTTON_W and h[0].h == BUTTON_H and h[0].x < WIDTH // 2)
    click(game, ready.center)                      # «Ready» левого — оба готовы, партия
    assert game.state == "play" and game.match.blue.hero == ses.pool[1]


def test_own_server_lobby_buttons_and_pick(game):
    from tests.test_net_menu import frames
    game.state = "menu"
    redraw(game, game.draw_menu)
    click(game, game.hits[game.menu.index("net")][0].center)
    assert game.state == "join"
    redraw(game, game.draw_join)
    create = next(h[0] for h in game.hits if h[0].w == 640 and h[0].y > 500)
    click(game, create.center)                        # «Создать свой сервер»
    assert game.net_session.host_server and game.state == "entry"
    game.entry_name = "Тест"
    redraw(game, game.draw_entry)
    guest = next(h for h in game.hits if h[0].w == 460 and h[0].h == 40)
    click(game, guest[0].center)                      # «Играть как гость»
    assert game.state == "lobby"
    frames(game, lambda: game.net_session.lobby_you)
    redraw(game, game.draw_lobby_screen)
    buttons = [h for h in game.hits if h[0].h == 40 and h[0].w == 200]   # Ищу, С ботом, 2×2, Последние игры
    assert len(buttons) == 4
    click(game, buttons[1][0].center)                 # Играть с ботом
    frames(game, lambda: game.net and game.net_session.net_pick)
    from duel.screen_pick import BUTTON_H, BUTTON_W, grid_layout
    size = grid_layout(6, WIDTH // 2)[2]
    redraw(game, game.draw_lobby)
    heroes = [h for h in game.hits if h[0].w == size and h[0].h == size and h[0].x < WIDTH // 2]
    light = game.net_pick_control().session.pool.index("light")
    click(game, heroes[light][0].center)              # смотреть Свет
    frames(game, lambda: game.net_session.net_pick["sides"]["blue"]["preview"] == "light")

    def press(where):
        redraw(game, game.draw_lobby)
        btns = [h for h in game.hits if h[0].w == BUTTON_W and h[0].h == BUTTON_H and where(h[0].x)]
        click(game, btns[0][0].center)

    press(lambda x: x < WIDTH // 2)                   # «Lock in»
    frames(game, lambda: game.net_session.net_pick["sides"]["blue"]["stage"] == 1)
    redraw(game, game.draw_lobby)
    bot_heroes = [h for h in game.hits if h[0].w == size and h[0].h == size and h[0].x >= WIDTH // 2]
    click(game, bot_heroes[game.net_pick_control().session.pool.index("dark")][0].center)   # за бота — Тьма
    frames(game, lambda: game.net_session.net_pick["sides"]["red"]["preview"] == "dark")
    press(lambda x: x >= WIDTH // 2)                  # «Pick for bot»
    frames(game, lambda: game.net_session.net_pick["sides"]["red"]["hero"] == "dark")
    press(lambda x: x < WIDTH // 2)                   # «Ready»
    frames(game, lambda: not game.net_session.net_waiting)
    assert {p.id: p.hero for p in game.net_session.host_server.room.match.players} == {"blue": "light", "red": "dark"}
    assert game.net_session.host_server.room.started


def test_win_screen_click_restarts(game):
    game.start()
    game.match.red.hp = 0
    game.update(1 / 60)
    game.play_view.win_time = pygame.time.get_ticks() - 2000
    redraw(game, game.draw)
    click(game, (500, 400))
    assert not game.snap["winner"]


def test_hover_draws_highlight_without_crash(game):
    game.state = "update"
    game.app.updater.state, game.app.updater.error = "error", "download"
    redraw(game, game.draw_update)
    retry = game.hits[0][0]
    game.on_mouse_move(retry.center)
    redraw(game, game.draw_update)                    # кнопка под курсором — подсвечена
    click(game, game.hits[1][0].center)               # «В меню»
    assert game.state == "menu"
