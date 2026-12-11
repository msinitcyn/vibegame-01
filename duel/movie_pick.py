"""Сцена ролика «выбор героя»: настоящий экран выбора (duel/screen_pick.py, draw_half), по которому сами
листаются герои — левый вправо, правый влево, — потом оба выбирают.

В сценарии ролика:

    {"length": 3.6, "pick": {"blue": "fire", "red": "frost",   // кого выберут в конце
                             "every": 0.32,                    // шаг листания, с
                             "lock": [2.3, 2.6]}}              // когда выбирает левый и правый
"""
from types import SimpleNamespace

import pygame

from .config import BG, HEIGHT, WIDTH
from .pick import ADVANCE, PREVIEW, make_session, pool_of

CROP = (48, HEIGHT - 58)              # по высоте: без строк с клавишами сверху и подсказок снизу


class PickStage:
    """Сцена для ролика (update, take_events, snapshot → None) + render_frame — свой кадр вместо поля."""

    def __init__(self, data, aspect=16 / 9):
        pick = data.get("pick") or {}
        self.length = float(data.get("length", 3.6))
        self.final = {"blue": pick.get("blue", "fire"), "red": pick.get("red", "frost")}
        self.every = float(pick.get("every", 0.32))
        self.lock = [float(x) for x in pick.get("lock", (self.length * 0.62, self.length * 0.72))]
        self.t = 0.0
        self.cam = None

    def update(self, dt):
        self.t += dt

    def take_events(self):
        return []

    def snapshot(self):
        return None

    def lands_pair(self):
        return None

    def shake_offset(self):
        return (0, 0)

    def pool(self):
        """Основные герои, если оба финальных среди них, иначе все."""
        main = pool_of("main")
        return "main" if all(h in main for h in self.final.values()) else "all"

    def session(self):
        """Выбор в момент t: листание заканчивается на финальном герое, после lock — он закреплён."""
        ses = make_session("local", self.pool())
        heroes = ses.pool
        for k, (side, step) in enumerate((("blue", 1), ("red", -1))):
            lock = self.lock[k]
            final = heroes.index(self.final[side])
            steps_left = max(0, int((lock - self.t) / self.every) + (0 if self.t >= lock else 1))
            ses.sides[side].owners = frozenset({"movie"})
            ses.act("movie", side, PREVIEW, heroes[(final - step * steps_left) % len(heroes)])
            if self.t >= lock:
                ses.act("movie", side, ADVANCE)
        return ses

    def render_frame(self, game, size):
        """Экран выбора — на своём холсте (не на экране игры), обрезан и вписан в кадр ролика."""
        from . import screen_pick
        canvas = game.__dict__.get("_movie_pick_canvas")
        if canvas is None:
            canvas = game._movie_pick_canvas = pygame.Surface((WIDTH, HEIGHT))
        saved = (game.app.screen, getattr(game, "pick_spell", None), list(game.ui.hits))
        ctl = SimpleNamespace(session=self.session(), actor=None)   # ничьё — кнопок и щелчков нет
        try:
            game.app.screen = canvas
            game.pick_spell = {"blue": None, "red": None}
            canvas.fill(BG)
            screen_pick.draw_backgrounds(game.context, ctl.session)   # фоны земель героев, как на настоящем экране
            half = WIDTH // 2
            pygame.draw.line(canvas, (50, 54, 70), (half, 16), (half, HEIGHT - 60), 2)
            for k, side in enumerate(("blue", "red")):
                screen_pick.draw_half(game.context, ctl, side, pygame.Rect(k * half, CROP[0] + 6, half,
                                                                           CROP[1] - CROP[0] - 6), interactive=False)
        finally:
            game.app.screen, game.pick_spell, game.ui.hits = saved
            if saved[1] is None:
                del game.pick_spell
        part = canvas.subsurface(pygame.Rect(0, CROP[0], WIDTH, CROP[1] - CROP[0]))
        w, h = size
        k = min(w / part.get_width(), h / part.get_height())
        img = pygame.Surface(size)
        img.fill((0, 0, 0))
        scaled = pygame.transform.smoothscale(part, (round(part.get_width() * k), round(part.get_height() * k)))
        img.blit(scaled, scaled.get_rect(center=(w // 2, h // 2)))
        return img
