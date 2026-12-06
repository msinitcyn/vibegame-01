"""Отрисовка партии: поле, HUD, магазины, пауза, предпросмотр артефактов, выбор на поле.

A12-2: код вынесен из `duel/screens.py`; `PlayUI` получает `ScreenContext` и не знает `Game`.
Порядок слоёв и `ui.hit` сохранены дословно — сторож кадров `tests/test_ui_frames.py`."""
import math

import pygame

from .. import field
from ..field import F
from ..config import (
    BEAM_LENGTH,
    FIRE_RING_R,
    FIRE_RING_RANGE,
    LASSO_R,
    LASSO_RANGE,
    ACID_R,
    ACID_RANGE,
    WATER_R,
    WATER_RANGE,
    SENTRY_R,
    SENTRY_PLACE_RANGE,
    WALL_H,
    WALL_MIN,
    WALL_RANGE,
    SPIRIT_TIME,
    GEAR_ITEMS,
    BOTTOM,
    GREY,
    HEIGHT,
    HERO_EDGE,
    HERO_LAND,
    LANDSWAP_FADE,
    HUD_CENTER,
    HUD_H,
    ITEM_PRICES,
    MONEY_COLOR,
    SHOP_PAD,
    SHOP_ROW_H,
    SHOP_WIDTH,
    MOB_IDLE_COLOR,
    TOP,
    WHITE,
    WIDTH,
)
from ..gamepad import PAD_ITEM_COLORS, PAD_ITEM_LABELS
from ..i18n import t as tr
from ..fx import earth as fx_earth
from ..fx import mage as fx_mage
from ..icons import draw_ammo_icon, draw_coin, draw_icon
from ..items import ALLY, FOE, ITEM_RANGE, ITEM_TARGETS, LAND, MOB
from ..config import HERO_SPRITE, TARGET_RADIUS
from ..items import ITEMS, item_help, item_name, need_level
from .. import range_overlay
from ..render import draw_field
from ..snapshot import player as snap_player
from ..commands import REACH_FAR
from ..match import ALLY_PICK
from ..sprites import draw_unit, sprite_image
from .layout import CHIP_R, LayoutMetrics, build_layout, chip_rects, chips_for
from .layout import inventory_rects as layout_inventory_rects




class PlayUI:
    """Отрисовка партии поверх `ScreenContext`; неизвестные поля читаются из контекста."""

    def __init__(self, ctx):
        object.__setattr__(self, "ctx", ctx)

    def __getattr__(self, name):
        return getattr(self.ctx, name)

    def __setattr__(self, name, value):
        setattr(self.ctx, name, value)

    def slot_key(self, pid, i):
        """Подпись клавиши под ячейкой. В сети и в разминке своим магом управляют обе раскладки —
        подписываем 1–4 (рядом с WASD) у себя, у соперника и у зрителя — ничего."""
        if self.net_session.net:
            return self.key_names["blue"][i] if pid == self.net_session.me else ""
        layout = self.pid_layout(pid)
        return self.key_names[layout][i] if layout else ""

    def draw_countdown(self):
        """Отсчёт перед партией: крупная цифра 3 – 2 – 1 по центру поля, потом «В бой!»."""
        left = self.countdown_left()
        if left > 0:
            text, k = str(math.ceil(left - 1e-9)), left % 1 or 1.0
        elif self.play_view.go_flash > 0:
            text, k = tr("countdown.go"), 1.0
        else:
            return
        s = self.app.screen
        cy = (TOP + BOTTOM) // 2
        size = 1.0 + 0.35 * k                 # цифра «выпрыгивает» и уменьшается к следующей
        img = self.app.big.render(text, True, WHITE)
        img = pygame.transform.smoothscale(img, (int(img.get_width() * size), int(img.get_height() * size)))
        back = pygame.Surface((img.get_width() + 60, img.get_height() + 24), pygame.SRCALPHA)
        pygame.draw.rect(back, (16, 12, 20, 170), back.get_rect(), border_radius=24)
        s.blit(back, back.get_rect(center=(WIDTH // 2, cy)))
        shadow = self.app.big.render(text, True, (16, 12, 20))
        shadow = pygame.transform.smoothscale(shadow, img.get_size())
        s.blit(shadow, shadow.get_rect(center=(WIDTH // 2 + 3, cy + 3)))
        s.blit(img, img.get_rect(center=(WIDTH // 2, cy)))

    def inventory_rects(self, left, pad):
        """Ячейки инвентаря: ромбом, как кнопки геймпада, или в ряд для клавиатуры.

        Инвентарь стоит у центра статуса (посередине — таймер волн).
        Возвращает (прямоугольники, x начала блока, ширина блока).
        """
        return layout_inventory_rects((WIDTH, HEIGHT), left, pad)

    def layout_metrics(self):
        """Измерение текста для layout — те же шрифты, что и у отрисовки."""
        return LayoutMetrics(small=self.app.small.size, font=self.app.measure_font.size)

    def build_frame_layout(self):
        """Собрать геометрию кадра по снимку: до отрисовки, без изменения игры."""
        players = self.session.snap.get("players", [])
        labels = {p["id"]: self.player_label(p["id"]) for p in players}
        pad_pids = [p["id"] for p in players if self.pad_of(p["id"]) is not None]
        shop_pids = self.my_pids() if self.shops_visible() else ()
        return build_layout(
            self.session.snap, self.app.settings, (WIDTH, HEIGHT),
            metrics=self.layout_metrics(), labels=labels, pad_pids=pad_pids,
            shop_pids=shop_pids, picks=not getattr(self.session, "replay", None),
        )

    def ensure_layout(self):
        """Последний построенный layout; если кадр ещё не строил его — построить сейчас."""
        layout = getattr(self, "layout", None)
        if layout is None or layout.snap_id != id(self.session.snap):
            layout = self.layout = self.build_frame_layout()
        return layout

    def draw_wave_timer(self):
        """В центре статуса: номер волны мобов и сколько секунд до следующей."""
        s = self.app.screen
        box = pygame.Rect(0, 0, 2 * HUD_CENTER - 12, HUD_H - 16)
        box.center = (WIDTH // 2, HUD_H // 2)
        pygame.draw.rect(s, (20, 18, 30), box, border_radius=6)
        pygame.draw.rect(s, (90, 80, 120), box, 1, border_radius=6)
        snap = self.session.snap
        left = max(0.0, snap["next_wave"] - snap["time"])
        title = tr("wave.title", n=max(1, snap["wave"]))
        draw_unit(s, "mob", (box.centerx, box.top + 16), 11, 1)
        t1 = self.app.small.render(title, True, MOB_IDLE_COLOR)
        when = tr("wave.in", s=f"{left:.0f}") if snap["wave"] == 0 else tr("wave.next", s=f"{left:.0f}")
        t2 = self.app.small.render(when, True, WHITE)
        s.blit(t1, t1.get_rect(midtop=(box.centerx, box.top + 30)))
        s.blit(t2, t2.get_rect(midtop=(box.centerx, box.top + 47)))

    def shops_visible(self):
        """Магазины — в партии 1×1: локально, в разминке и по сети (если сервер умеет покупку)."""
        players = self.session.snap.get("players", [])
        if (self.state != "play" or getattr(self.session, "replay", None) or getattr(self, "watching", False)
                or len(players) not in (2, 4) or self.session.snap.get("winner") or self.session.paused
                or self.countdown_left() > 0 or (self.net_session.net and self.net_session.net_waiting)
                or (self.net_session.net and not self.server_can("shop"))):
            return False
        mine = [p for p in players if p.get("id") in self.my_pids()]
        return any(p.get("in_shop") for p in mine)

    def item_at(self, pos):
        """Ячейка инвентаря под точкой — по текущей геометрии кадра (не прошлого)."""
        return self.ensure_layout().item_at(pos)

    def status_at(self, pos):
        """Значок статус-бара под точкой — по текущей геометрии кадра."""
        return self.ensure_layout().status_at(pos)

    def hud_mouse(self):
        """Координаты мыши для HUD: в бою курсор скрыт/захвачен — спрашиваем SDL напрямую."""
        if getattr(self, "mouse_captured", False):
            return getattr(self, "mouse_pos", None)
        return getattr(self, "ui_mouse", None)

    def draw_hud_tooltips(self):
        """Подсказки HUD: артефакт под курсором (с задержкой) и значок статуса."""
        if getattr(self, "drag_item", None):
            if self.hud_mouse():
                draw_icon(self.app.screen, self.drag_item["kind"], self.hud_mouse(), 20)
            return
        pos = self.hud_mouse()
        now = pygame.time.get_ticks()
        hit = self.item_at(pos)
        if hit and hit.get("kind"):
            key = (hit["side"], hit["slot"], hit["kind"])
            hov = getattr(self, "item_hover", None)
            if not hov or hov.get("key") != key:
                self.item_hover = {"key": key, "since": now}
            elif now - hov["since"] >= 420:
                self.draw_hit_tooltip(pos, hit["kind"], hit["rect"])
        else:
            self.item_hover = None
        sh = self.status_at(pos)
        if sh and sh.get("kind") not in (None, "+", "|", "money", "ammo"):
            kind = sh["kind"][6:] if sh["kind"].startswith("queue:") else sh["kind"]
            if kind in ITEMS:
                self.draw_hit_tooltip(pos, kind, sh["rect"])

    def draw_hit_tooltip(self, pos, kind, anchor=None):
        """Карточка подсказки, привязанная к значку в HUD (а не к центру поля)."""
        if pos is None or kind not in ITEMS:
            return
        title = self.app.small.render(item_name(kind), True, ITEMS[kind][1])
        lines = self.ui.wrap(item_help(kind), 250, self.app.tiny_text)[:5]
        body = [self.app.tiny_text.render(line, True, WHITE) for line in lines]
        w = 270
        h = 12 + title.get_height() + 5 + len(body) * 15 + 8
        if anchor is not None:
            x = anchor.right + 6
            if x + w > WIDTH - 6:
                x = anchor.left - w - 6
            y = anchor.bottom + 4
            if y + h > HEIGHT - 6:
                y = anchor.top - h - 4
        else:
            x = pos[0] + 14
            y = pos[1] + 14
        x = min(WIDTH - w - 6, max(6, x))
        y = min(HEIGHT - h - 6, max(6, y))
        box = pygame.Rect(x, y, w, h)
        back = pygame.Surface(box.size, pygame.SRCALPHA)
        back.fill((8, 10, 17, 245))
        self.app.screen.blit(back, box)
        pygame.draw.rect(self.app.screen, ITEMS[kind][1], box, 2, border_radius=6)
        self.app.screen.blit(title, (box.x + 8, box.y + 7))
        yy = box.y + 8 + title.get_height()
        for img in body:
            self.app.screen.blit(img, (box.x + 8, yy))
            yy += 15

    def shop_cursor(self):
        """Где сейчас перекрестие/курсор в координатах окна (для наведения на магазин)."""
        if self.mouse_captured and self.mouse_pos:
            return self.pointer().field_to_screen(self.mouse_pos)
        return getattr(self, "ui_mouse", None) or getattr(self, "mouse_pos", None)

    def shop_at(self, pos):
        """Артефакт магазина под точкой окна: {"side", "kind", "price", "rect"} или None."""
        return self.ensure_layout().shop_at(pos)

    def draw_shops(self):
        """Компактная панель покупок у верхнего угла игрока, пока он стоит на магазине.

        Левому игроку — верхний левый угол, правому — верхний правый. Внутри только значок
        и цена, вертикальным списком, без заголовка и пустых полей. Доступность по деньгам
        не подсвечивается, при наведении на предмет видна стрелка курсора."""
        s = self.app.screen
        layout = self.ensure_layout()
        self.shop_hover = None
        players = {p["id"]: p for p in self.session.snap.get("players", [])}
        cursor = self.shop_cursor() or (-1, -1)
        for panel_info in layout.panels:
            side = panel_info["side"]
            p = players.get(side)
            if p is None:
                continue
            accent = pygame.Color(self.side_color(side))
            panel_rect = panel_info["rect"]
            panel = pygame.Surface(panel_rect.size, pygame.SRCALPHA)
            panel.fill((8, 9, 15, 255))
            pygame.draw.rect(panel, accent, panel.get_rect(), 2)
            rows = [hit for hit in layout.shops if hit["side"] == side]
            for i in range(1, len(rows)):
                y = SHOP_PAD + i * SHOP_ROW_H - 1
                pygame.draw.line(panel, (34, 32, 44), (3, y), (SHOP_WIDTH - 4, y), 1)
            s.blit(panel, panel_rect.topleft)
            for hit in rows:
                kind = hit["kind"]
                rect = hit["rect"]
                cy = rect.centery
                hovered = rect.collidepoint(cursor)
                if hovered:
                    pygame.draw.rect(s, (42, 48, 68), rect, border_radius=3)
                    pygame.draw.rect(s, accent, rect, 1, border_radius=3)
                    self.shop_hover = {"side": side, "kind": kind}
                draw_icon(s, kind, (panel_rect.x + 26, cy), 18, level=False)
                price = hit["price"]
                need = need_level(kind)
                if p.get("level", 1) < need:      # герой ещё слаб: вместо цены — нужный уровень, значок притушен
                    pygame.draw.circle(s, (8, 9, 15), (panel_rect.x + 26, cy), 20)
                    draw_icon(s, kind, (panel_rect.x + 26, cy), 14, level=False)
                    txt = self.app.small.render(f"Lv{need}", True, GREY)
                else:
                    txt = self.app.small.render(str(price), True, WHITE if hovered else MONEY_COLOR)
                s.blit(txt, txt.get_rect(midleft=(panel_rect.x + 48, cy)))
        if self.shop_hover:
            self.draw_shop_tooltip(cursor, self.shop_hover["kind"])
        if self.mouse_captured and self.shop_at(cursor):
            self.draw_shop_cursor(cursor)

    def draw_shop_tooltip(self, cursor, kind):
        """Подсказка к товару: имя, описание каста и цена; следует за курсором."""
        s = self.app.screen
        title = self.app.small.render(item_name(kind), True, ITEMS[kind][1])
        lines = self.ui.wrap(item_help(kind), 260, self.app.tiny_text)[:5]
        body = [self.app.tiny_text.render(line, True, WHITE) for line in lines]
        price = self.app.tiny_text.render(f"{ITEM_PRICES[kind]}", True, MONEY_COLOR)
        w = 280
        h = 12 + title.get_height() + 6 + len(body) * 15 + 8 + price.get_height() + 10
        x = min(WIDTH - w - 6, max(6, cursor[0] + 16))
        y = min(HEIGHT - h - 6, max(TOP + 4, cursor[1] + 14))
        box = pygame.Rect(x, y, w, h)
        back = pygame.Surface(box.size, pygame.SRCALPHA)
        back.fill((8, 10, 17, 245))
        s.blit(back, box)
        pygame.draw.rect(s, ITEMS[kind][1], box, 2, border_radius=6)
        s.blit(title, (box.x + 10, box.y + 8))
        yy = box.y + 10 + title.get_height() + 4
        for img in body:
            s.blit(img, (box.x + 10, yy))
            yy += 15
        s.blit(price, (box.x + 10, yy + 2))


    def draw_shop_cursor(self, pos):
        """Обычная стрелка мыши поверх магазина: в партии системный курсор спрятан."""
        x, y = int(pos[0]), int(pos[1])
        pts = [(x, y), (x, y + 17), (x + 5, y + 13), (x + 9, y + 21),
               (x + 12, y + 19), (x + 8, y + 12), (x + 14, y + 11)]
        pygame.draw.polygon(self.app.screen, (16, 12, 20), pts)
        pygame.draw.polygon(self.app.screen, (245, 245, 245), pts, 2)

    def draw_hud(self):
        s = self.app.screen
        layout = self.ensure_layout()
        pygame.draw.rect(s, (30, 33, 45), (0, 0, WIDTH, HUD_H))
        pygame.draw.line(s, GREY, (0, HUD_H), (WIDTH, HUD_H), 2)
        self.draw_wave_timer()
        if len(self.session.snap["players"]) > 2:
            self.draw_team_hud()
            return
        cells = {}
        for hit in layout.items:
            cells[(hit["side"], hit["slot"])] = hit["rect"]
        for p in self.session.snap["players"]:
            pid = p["id"]
            color = self.side_color(pid)
            has_pad = self.pad_of(pid) is not None      # ромб кнопок — у того, у кого геймпад
            armed = self.armed_slot(pid) if pid in self.my_pids() else None
            for i, kind in enumerate(p["items"]):
                rect = cells[(pid, i)]
                pygame.draw.rect(s, (22, 24, 34), rect, border_radius=6)
                pygame.draw.rect(s, color if kind else GREY, rect, 1, border_radius=6)
                if i == armed:                    # выбран (первое нажатие) — золотая мигающая рамка
                    k = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 120)
                    gold = (255, int(200 + 40 * k), 80)
                    pygame.draw.rect(s, gold, rect.inflate(4, 4), 3, border_radius=8)
                if kind:
                    draw_icon(s, kind, rect.center, rect.w // 2 - 4)
                    charge = (p.get("charges") or [])[i] if i < len(p.get("charges") or []) else 0
                    if charge:
                        num = self.app.tiny.render(str(charge), True, (255, 235, 140))
                        s.blit(num, (rect.left + 2, rect.top + 1))
                    count = (p.get("counts") or [])[i] if i < len(p.get("counts") or []) else 0
                    if count > 1:
                        num = self.app.tiny.render(f"×{count}", True, (255, 235, 140))
                        s.blit(num, (rect.right - num.get_width() - 2, rect.top + 1))
                    cds = p.get("item_cd") or []
                    if i < len(cds) and cds[i]:            # кулдаун — тёмная шторка
                        fx_mage.draw_slot_cooldown(s, rect, cds[i])
                    if "noitems" in p["effects"] and kind != "cleanse":
                        pygame.draw.line(s, ITEMS["foe_noitems"][1], rect.bottomleft, rect.topright, 2)
                if has_pad:
                    pad_color = PAD_ITEM_COLORS[i]
                    if kind:              # значок кнопки в углу
                        key = self.app.tiny.render(PAD_ITEM_LABELS[i], True, pad_color)
                        s.blit(key, (rect.right - key.get_width() - 2, rect.bottom - key.get_height()))
                    else:                 # пустая ячейка — крупный значок кнопки по центру
                        key = self.app.font.render(PAD_ITEM_LABELS[i], True, pad_color)
                        key.set_alpha(140)
                        s.blit(key, key.get_rect(center=rect.center))
                else:
                    label = self.slot_key(pid, i)
                    if label:
                        key = self.app.tiny.render(label, True, WHITE)
                        s.blit(key, (rect.right - key.get_width() - 3, rect.bottom - key.get_height() - 1))
            # имя и снаряжение; ниже — патроны, всё, что действует (с таймерами), и очередь артефактов.
            # Жизни — только полоской над магом.
            block = layout.status_blocks.get(pid)
            if block is None:
                continue
            for line, key in ((self.name_line(p, color), "name"),
                              (self.status_chips(p, self.session.snap), "chips")):
                part = block[key]
                if part["scaled"]:
                    line = pygame.transform.smoothscale(line, (part["rect"].w, line.get_height()))
                s.blit(line, part["rect"].topleft)

    def field_background(self, heroes=None):
        """Поле: земли игроков — фонами их героев по половинам (кромками к центральной линии),
        в центре — круглая арена мобов с кромкой цветами обоих героев.
        Рисуется заново, только когда сменились герои. heroes — (левый, правый), иначе — текущие
        (сценки справки рисуют своё поле — у них свой кэш)."""
        own = heroes is None
        heroes = tuple(heroes) if heroes else (self.side_hero("blue"), self.side_hero("red"))
        if not own:
            cache = self.ctx.memo.setdefault("_demo_bg", {})
            if heroes not in cache:
                saved = getattr(self, "_field_bg", None)
                self._field_bg = None
                cache[heroes] = self.field_background_draw(heroes)
                self._field_bg = saved
            return cache[heroes]
        return self.field_background_draw(heroes)

    def field_background_draw(self, heroes):
        cached = getattr(self, "_field_bg", None)
        if cached is None or cached[0] != heroes or cached[1].get_size() != (F().width, F().bottom - TOP):
            h = F().bottom - TOP
            bg = pygame.Surface((F().width, h))
            bg.fill((26, 29, 40))
            half = (F().right - F().left) // 2
            spans = ((F().left, half, "left"), (F().left + half, F().right - F().left - half, "right"))
            for (x, w, side), hero in zip(spans, heroes):
                name, drawn_for = HERO_LAND[hero]
                img = sprite_image(name, (w, h))
                if drawn_for != side:
                    img = pygame.transform.flip(img, True, False)
                bg.blit(img, (x, 0))
            # нейтральная полоса над и под ареной: серый камень, по краям — тонкие швы
            nx0 = int(F().arena[0] - F().neutral_half)
            strip = pygame.Surface((int(2 * F().neutral_half), h))
            strip.fill((58, 58, 66))
            for yy in range(0, h, 24):                  # кладка: ряды плит со сдвигом
                off = 0 if (yy // 24) % 2 == 0 else 24
                pygame.draw.line(strip, (46, 46, 54), (0, yy), (strip.get_width(), yy), 2)
                for xx in range(-off, strip.get_width(), 48):
                    pygame.draw.line(strip, (46, 46, 54), (xx, yy), (xx, yy + 24), 2)
            bg.blit(strip, (nx0, 0))
            for x in (nx0, nx0 + strip.get_width()):
                pygame.draw.line(bg, (90, 90, 100), (x, 0), (x, h), 2)
            # арена — овал: текстура (квадрат по ширине, без растяжки) по маске овала, потом кромка — левая дуга
            # цветом левого героя, правая — правого
            r, ry = int(F().arena_r), int(F().ry)
            cx, cy = int(F().arena[0]), int(F().arena[1] - TOP)
            d = 2 * r
            tex = sprite_image("bg_arena", (d, d))
            arena = pygame.Surface((d, 2 * ry), pygame.SRCALPHA)
            arena.blit(tex, (0, ry - r))
            mask = pygame.Surface((d, 2 * ry), pygame.SRCALPHA)
            pygame.draw.ellipse(mask, (255, 255, 255, 255), mask.get_rect())
            arena.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            bg.blit(arena, (cx - r, cy - ry))
            ring = pygame.Rect(cx - r - 3, cy - ry - 3, 2 * r + 6, 2 * ry + 6)
            for hero, start, stop in ((heroes[0], math.pi / 2, 3 * math.pi / 2),
                                      (heroes[1], -math.pi / 2, math.pi / 2)):
                light, dark = HERO_EDGE[hero]
                pygame.draw.arc(bg, dark, ring.inflate(4, 4), start, stop, 5)
                pygame.draw.arc(bg, light, ring, start, stop, 3)
            # дорожки мобов и срезанные углы — тоже арена: та же текстура с той же раскладкой (шва нет),
            # бортики — снаружи овала; у внутренней стенки дорожки бортик переходит в косую среза
            def tiled(rect):
                surf = pygame.Surface(rect.size, pygame.SRCALPHA)
                ox, oy = (cx - r - rect.x) % d - d, (cy - r - rect.y) % d - d
                for tx in range(ox, rect.w, d):
                    for ty in range(oy, rect.h, d):
                        surf.blit(tex, (tx, ty))
                return surf

            def rim(a, b):
                pygame.draw.line(bg, (30, 20, 44), a, b, 4)
                pygame.draw.line(bg, (150, 110, 210), a, b, 2)

            chamfers = F().chamfers
            for i, (x0, y0, x1, y1) in enumerate(F().lanes):
                rect = pygame.Rect(int(x0), int(y0 - TOP), int(x1 - x0), int(y1 - y0))
                bg.blit(tiled(rect), rect)
                poly = [(int(px), int(py - TOP)) for px, py in chamfers[i]]
                box = pygame.Rect(min(p[0] for p in poly), min(p[1] for p in poly), 1, 1)
                box.width = max(p[0] for p in poly) - box.x + 1
                box.height = max(p[1] for p in poly) - box.y + 1
                fill = tiled(box)
                mask = pygame.Surface(box.size, pygame.SRCALPHA)
                pygame.draw.polygon(mask, (255, 255, 255, 255), [(px - box.x, py - box.y) for px, py in poly])
                fill.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                bg.blit(fill, box)
                inner = rect.right - 1 if i == 1 else rect.left
                for x in (rect.left, rect.right - 1):
                    half = ry * math.sqrt(max(0.0, 1 - ((x - cx) / r) ** 2))
                    if x == inner:                     # внутренняя стенка — до начала косой
                        ya, yb = (rect.top, poly[0][1]) if i == 0 else (poly[0][1], rect.bottom)
                    else:
                        ya, yb = (rect.top, int(cy - half)) if i == 0 else (int(cy + half), rect.bottom)
                    if yb > ya:
                        rim((x, ya), (x, yb))
                rim(poly[0], poly[1])                  # косая среза
            self._field_bg = cached = (heroes, bg)
        return cached[1]

    def draw_team_hud(self):
        """2×2: у каждой стороны две строки — сверху ведущий (★), ниже напарник: имя, патроны и действующие
        артефакты, у центра — его ячейки. Свои ячейки подписаны клавишами, выбранная — в золотой рамке."""
        s = self.app.screen
        layout = self.ensure_layout()
        cells = {(hit["side"], hit["slot"]): hit["rect"] for hit in layout.items}
        size, gap = 34, 3
        mine = set(self.my_pids())
        lives = self.session.snap.get("team_lives") or {}
        for team in ("blue", "red"):
            left = team == "blue"
            for row, pid in enumerate((team, team + "2")):
                p = next((q for q in self.session.snap["players"] if q["id"] == pid), None)
                if p is None:
                    continue
                color = self.side_color(pid)
                cy = 4 + row * 40 + 18
                width = 4 * size + 3 * gap
                x0 = WIDTH // 2 - HUD_CENTER - 6 - width if left else WIDTH // 2 + HUD_CENTER + 6
                armed = self.armed_slot(pid) if pid in mine else None
                for i, kind in enumerate(p["items"]):
                    rect = cells[(pid, i)]
                    pygame.draw.rect(s, (22, 24, 34), rect, border_radius=5)
                    pygame.draw.rect(s, color if kind else GREY, rect, 1, border_radius=5)
                    if i == armed:
                        pygame.draw.rect(s, (255, 225, 80), rect.inflate(4, 4), 3, border_radius=7)
                    if kind:
                        draw_icon(s, kind, rect.center, size // 2 - 4)
                        charge = (p.get("charges") or [])[i] if i < len(p.get("charges") or []) else 0
                        if charge:
                            num = self.app.tiny.render(str(charge), True, (255, 235, 140))
                            s.blit(num, (rect.left + 2, rect.top + 1))
                        count = (p.get("counts") or [])[i] if i < len(p.get("counts") or []) else 0
                        if count > 1:
                            num = self.app.tiny.render(f"×{count}", True, (255, 235, 140))
                            s.blit(num, (rect.right - num.get_width() - 2, rect.top + 1))
                        cds = p.get("item_cd") or []
                        if i < len(cds) and cds[i]:            # кулдаун — тёмная шторка
                            fx_mage.draw_slot_cooldown(s, rect, cds[i])
                        if "noitems" in p["effects"] and kind != "cleanse":
                            pygame.draw.line(s, ITEMS["foe_noitems"][1], rect.bottomleft, rect.topright, 2)
                    label = self.slot_key(pid, i) if pid in mine else ""
                    if label:
                        key = self.app.tiny.render(label, True, WHITE)
                        s.blit(key, (rect.right - key.get_width() - 2, rect.bottom - key.get_height()))
                name = ("★ " if row == 0 else "") + self.player_label(pid)
                if row == 0 and team in lives:
                    name += f"  ♥{lives[team]}"
                if p.get("out"):
                    name += "  ✕"
                img = self.app.small.render(name, True, color)
                chips = self.status_chips(p, self.session.snap)
                chips = pygame.transform.smoothscale(chips, (round(chips.get_width() * 0.75),
                                                             round(chips.get_height() * 0.75)))
                room = (x0 - 16) if left else (WIDTH - (x0 + width) - 16)
                if img.get_width() + 8 + chips.get_width() > room:
                    w = max(10, room - img.get_width() - 8)
                    chips = pygame.transform.smoothscale(chips, (w, chips.get_height()))
                if left:
                    s.blit(img, img.get_rect(midleft=(10, cy)))
                    s.blit(chips, chips.get_rect(midleft=(18 + img.get_width(), cy)))
                else:
                    s.blit(img, img.get_rect(midright=(WIDTH - 10, cy)))
                    s.blit(chips, chips.get_rect(midright=(WIDTH - 18 - img.get_width(), cy)))

    def draw_leader_stars(self, s):
        """2×2: звезда над ведущим каждой команды."""
        for p in self.session.snap["players"]:
            if p["id"] in ("blue", "red") and p.get("dead") is None and not p.get("out"):
                img = self.app.small.render("★", True, self.side_color(p["id"]))
                s.blit(img, img.get_rect(midbottom=(int(p["x"]), int(p["y"] - p["r"] - 22))))

    def name_line(self, p, color, hits=None):
        """Первая строка статуса: имя и снаряжение (4 значка: надетое — ярко в золотой рамке, нет — бледно)."""
        label = self.player_label(p["id"])
        lives = self.session.snap.get("team_lives")
        if lives:                                     # 2×2: сколько возрождений осталось у команды
            label += f"  ♥{lives[p.get('team') or p['id']]}"
        name = self.app.font.render(label, True, color)
        r, gap = 10, 4
        have = p.get("gear", [])
        width = name.get_width() + 12 + len(GEAR_ITEMS) * (2 * r + gap)
        surf = pygame.Surface((width, max(name.get_height(), 2 * r + 2)), pygame.SRCALPHA)
        surf.blit(name, (0, (surf.get_height() - name.get_height()) // 2))
        x, cy = name.get_width() + 12, surf.get_height() // 2
        for kind in GEAR_ITEMS:
            icon = pygame.Surface((2 * r + 2, 2 * r + 2), pygame.SRCALPHA)
            if hits is not None:
                hits.append((kind, pygame.Rect(x, cy - r - 1, 2 * r + 2, 2 * r + 2)))
            draw_icon(icon, kind, (r + 1, r + 1), r, level=False)
            n = list(have).count(kind)
            if not n:
                icon.set_alpha(50)                # пустое место — бледный силуэт: что сюда встанет
            surf.blit(icon, (x, cy - r - 1))
            if n > 1:                             # стаки: число в углу
                num = self.app.tiny.render(str(n), True, (255, 230, 140))
                shade = self.app.tiny.render(str(n), True, (16, 12, 20))
                at = (x + 2 * r - num.get_width() + 2, cy + r - num.get_height() + 3)
                surf.blit(shade, (at[0] + 1, at[1] + 1))
                surf.blit(num, at)
            x += 2 * r + gap
        return surf

    def status_chips(self, p, snap, hits=None):
        """Вторая строка статуса: патроны, значки всех действующих на игрока артефактов
        с таймерами (сначала оружие, потом остальное, стены, двойники) и очередь подобранных
        артефактов (после «│», до QUEUE_SHOWN и «+N»). p — маг из снимка snap."""
        rows, width = chip_rects(chips_for(p, snap), self.app.small.size)
        r = CHIP_R
        surf = pygame.Surface((max(1, width), 2 * r + 2), pygame.SRCALPHA)
        for kind, label, color, rect in rows:
            x = rect.x
            txt = self.app.small.render(label, True, color)
            if hits is not None:
                hits.append((kind, txt, rect.copy()))
            if kind == "money":
                draw_coin(surf, (x + r, r + 1), r)
            elif kind == "ammo":
                draw_ammo_icon(surf, (x + r, r + 1), r)
            elif kind == "|":
                pygame.draw.line(surf, GREY, (x, 2), (x, 2 * r), 2)
            elif kind == "+":
                surf.blit(txt, (x, r + 1 - txt.get_height() // 2))
            elif kind.startswith("queue:"):
                draw_icon(surf, kind[6:], (x + r, r + 1), r, level=False)
            else:
                draw_icon(surf, kind, (x + r, r + 1), r, level=False)   # статус эффектов — без уровня
            if kind not in ("|", "+") and not kind.startswith("queue:"):
                surf.blit(txt, (x + 2 * r + 3, r + 1 - txt.get_height() // 2))
        return surf

    def draw_pause(self):
        """Меню поверх поля: «Продолжить», (по сети — «Пауза для всех» / «Снять паузу»), «Настройки», «Выйти».
        По сети меню своё: игра идёт, пока паузу для всех не поставили."""
        s = self.app.screen
        net = self.net_match()
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 160))
        s.blit(shade, (0, 0))
        title, color = tr("pause.title"), WHITE
        if net:
            if self.net_session.net_hold:
                title = tr("pause.title_hold", name=self.player_label(self.net_session.net_hold))
            elif self.net_session.net_countdown > 0:
                title, color = tr("pause.title_resume", s=math.ceil(self.net_session.net_countdown - 1e-9)), (255, 200, 90)
            else:
                title, color = tr("pause.title_running"), (255, 120, 100)
        t = self.app.big.render(title, True, color)
        s.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 140)))
        quit_label = ("pause.quit_warm" if getattr(self.net_session, "warmup", False) else
                      "pause.quit_net" if self.net_session.net else "pause.quit")
        labels = {"resume": tr("pause.resume_net" if net else "pause.resume"), "settings": tr("pause.settings"),
                  "quit": tr(quit_label)}
        dim = set()
        if net:
            left = self.net_session.net_pauses.get(self.net_session.me, 0)
            if self.net_session.net_hold:
                labels["hold"] = tr("pause.unhold")
            else:
                labels["hold"] = tr("pause.hold", n=left) if left else tr("pause.hold_none")
                if not self.net_session.net_can_hold.get(self.net_session.me):
                    dim.add("hold")
        for i, row in enumerate(self.pause_rows()):
            self.ui.button((WIDTH // 2, HEIGHT // 2 - 60 + i * 54), labels[row],
                        lambda row=row: self.pause_select(row), w=300, sel=i == self.pause_index,
                        **({"color": GREY} if row in dim else {}))
        notes = [tr("pause.hint", **self.chat.hint_keys())]
        if net:
            notes[0:0] = [tr("pause.net_note"), tr("chat.hint", **self.chat.hint_keys())]
        elif self.chat.can_chat():                  # тестовый режим, разминка: чат — для команд
            notes[0:0] = [tr("chat.hint", **self.chat.hint_keys())]
        for i, note in enumerate(notes):
            img = self.app.small.render(note, True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 170 + i * 22)))

    def draw_hold(self):
        """По сети, не в меню: общая пауза — надпись, кто поставил; соперник в меню — подпись."""
        if not self.net_match():
            return
        s = self.app.screen
        if self.net_session.net_hold and not self.session.paused:
            shade = pygame.Surface((WIDTH, 120), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 180))
            s.blit(shade, (0, HEIGHT // 2 - 60))
            for i, (text, font) in enumerate(((tr("pause.title_hold", name=self.player_label(self.net_session.net_hold)), self.app.big),
                                              (tr("net.hold_hint"), self.app.small))):
                img = font.render(text, True, WHITE)
                s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 18 + i * 44)))
        other = "red" if self.net_session.me == "blue" else "blue"
        if self.net_session.net_menus.get(other):
            img = self.app.small.render(tr("net.in_menu", name=self.player_label(other)), True, (255, 230, 140))
            box = img.get_rect(midtop=(WIDTH // 2, TOP + 6)).inflate(18, 6)
            pygame.draw.rect(s, (16, 12, 20), box, border_radius=8)
            s.blit(img, img.get_rect(center=box.center))

    def blit_field(self, surf, snap, heroes=None):
        """Фон поля; при «Смене земель» поверх — земли наоборот (перетекают в начале и в конце)."""
        surf.blit(self.field_background(heroes), (0, TOP))
        left = max((p.get("effects", {}).get("landswap", 0) for p in (snap or {}).get("players", [])), default=0)
        if left > 0:
            pair = tuple(heroes) if heroes else (self.side_hero("blue"), self.side_hero("red"))
            swapped = self.field_background(pair[::-1])
            alpha = fx_earth.landswap_alpha(left, LANDSWAP_FADE)
            if alpha >= 255:
                surf.blit(swapped, (0, TOP))
            elif alpha > 0:
                swapped.set_alpha(alpha)
                surf.blit(swapped, (0, TOP))
                swapped.set_alpha(None)

    def scene_frame(self, snap, lands, view, size):
        """Кадр сцены (сценки «Обучения», ролика): поле и фигуры по снимку, участок view (x, y, w, h — уже
        в пропорциях size) — картинкой size. Крупнее поля — по пикселям (чётко), мельче — сглаженно."""
        field = self.ctx.memo.get("_scene_field")
        if field is None:
            field = self._scene_field = pygame.Surface((WIDTH, HEIGHT))
        self.blit_field(field, snap, lands)
        draw_field(field, snap, self.app.tiny)
        x, y, w, h = view
        rect = pygame.Rect(round(x), round(y), max(1, round(w)), max(1, round(h))).clip(field.get_rect())
        part = field.subsurface(rect)
        return (pygame.transform.scale(part, size) if rect.w <= size[0]
                else pygame.transform.smoothscale(part, size))

    AIM_PREVIEW = {"beam": BEAM_LENGTH, "trees": 300}    # выбран артефакт по прицелу — пунктир такой длины

    def ally_under_cursor(self, pid):
        """Свой зомби или двойник под перекрестием мыши (как сервер выберет, кого лечить) или None."""
        if self.reach_for(pid) >= REACH_FAR or self.mouse_pos is None:
            return None
        mx, my = self.mouse_pos
        allies = ([m for m in self.session.snap.get("mobs", []) if m.get("zombie") == pid] +
                  [c for c in self.session.snap.get("clones", []) if c.get("owner") == pid])
        near = [u for u in allies if math.hypot(u["x"] - mx, u["y"] - my) <= u["r"] + ALLY_PICK]
        return min(near, key=lambda u: math.hypot(u["x"] - mx, u["y"] - my)) if near else None

    def lasso_spot(self, p, pid):
        """Куда упадёт лассо на экране — как Match.lasso_spot."""
        rng = min(LASSO_RANGE, self.reach_for(pid))
        x = max(F().left + LASSO_R, min(F().right - LASSO_R, p["x"] + math.cos(p["aim"] or 0.0) * rng))
        y = max(TOP + LASSO_R, min(F().bottom - LASSO_R, p["y"] + math.sin(p["aim"] or 0.0) * rng))
        return x, y

    def sentry_spot(self, p, pid):
        """Куда встанет лесной страж — как Match.sentry_spot."""
        rng = min(SENTRY_PLACE_RANGE, self.reach_for(pid))
        x = max(F().left + SENTRY_R, min(F().right - SENTRY_R, p["x"] + math.cos(p["aim"] or 0.0) * rng))
        y = max(TOP + SENTRY_R, min(F().bottom - SENTRY_R, p["y"] + math.sin(p["aim"] or 0.0) * rng))
        return x, y

    def water_spot(self, p, pid):
        """Куда упадёт водяной выстрел (и лужа) на экране — как Match.water_fire."""
        rng = min(WATER_RANGE, self.reach_for(pid))
        x = max(F().left + WATER_R, min(F().right - WATER_R, p["x"] + math.cos(p["aim"] or 0.0) * rng))
        y = max(TOP + WATER_R, min(F().bottom - WATER_R, p["y"] + math.sin(p["aim"] or 0.0) * rng))
        return x, y

    def acid_spot(self, p, pid):
        """Куда падает кислотный дождь на экране — как Match.acid_spot."""
        rng = min(ACID_RANGE, self.reach_for(pid))
        x = max(F().left + ACID_R, min(F().right - ACID_R, p["x"] + math.cos(p["aim"] or 0.0) * rng))
        y = max(TOP + ACID_R, min(F().bottom - ACID_R, p["y"] + math.sin(p["aim"] or 0.0) * rng))
        return x, y

    def target_zone(self, p, pid, kind, aim):
        """Центр зоны целевого артефакта на экране — как Match.target_center: курсор, не дальше ITEM_RANGE."""
        rng = ITEM_RANGE.get(kind)
        reach = self.reach_for(pid)
        d = reach if reach < REACH_FAR else (rng or TARGET_RADIUS * 3)
        if rng is not None:
            d = min(d, rng)
        return p["x"] + math.cos(aim) * d, p["y"] + math.sin(aim) * d

    def zone_candidates(self, p, kind):
        """Кого зона может выбрать (по снимку, как Match.find_target): маги, двойники, мобы."""
        flags = ITEM_TARGETS.get(kind, frozenset())
        team = p.get("team") or p["id"]
        out = []
        for q in self.session.snap["players"]:
            mine = (q.get("team") or q["id"]) == team
            if q.get("dead") is None and not q.get("out") and ((FOE in flags and not mine) or (ALLY in flags and mine)):
                out.append(q)
        for c in self.session.snap.get("clones", []):
            owner = next((q for q in self.session.snap["players"] if q["id"] == c.get("owner")), None)
            mine = owner is not None and (owner.get("team") or owner["id"]) == team
            if (FOE in flags and not mine) or (ALLY in flags and mine):
                out.append(c)
        if MOB in flags or ALLY in flags:
            for m in self.session.snap.get("mobs", []):
                zombie = m.get("zombie")              # чей зомби (место мага) или None
                mine = bool(zombie) and (zombie.rstrip("2") == team.rstrip("2"))
                if (MOB in flags and not mine) or (ALLY in flags and mine):
                    out.append(m)
        return out

    def draw_target_zone(self, s, p, pid, kind, aim, color, t):
        cx, cy = self.target_zone(p, pid, kind, aim)
        rng = ITEM_RANGE.get(kind)
        if rng:                                    # дальность — тонкий круг вокруг мага
            pygame.draw.circle(s, (*color, ), (int(p["x"]), int(p["y"])), int(rng), 1)
        n = 24
        for i in range(0, n, 2):                   # зона — пунктирный круг, бежит по кругу
            a0 = (i + t * 3) * 2 * math.pi / n
            a1 = a0 + 2 * math.pi / n
            pts = [(cx + math.cos(a) * TARGET_RADIUS, cy + math.sin(a) * TARGET_RADIUS) for a in (a0, (a0 + a1) / 2, a1)]
            pygame.draw.lines(s, (16, 12, 20), False, pts, 4)
            pygame.draw.lines(s, color, False, pts, 2)
        near = [u for u in self.zone_candidates(p, kind)
                if math.hypot(u["x"] - cx, u["y"] - cy) <= TARGET_RADIUS + u.get("r", 0)]
        if near:                                   # кого выберет — кольцо вокруг цели
            u = min(near, key=lambda u: math.hypot(u["x"] - cx, u["y"] - cy))
            pygame.draw.circle(s, (16, 12, 20), (int(u["x"]), int(u["y"])), int(u.get("r", 12)) + 7, 4)
            pygame.draw.circle(s, (255, 230, 120), (int(u["x"]), int(u["y"])), int(u.get("r", 12)) + 7, 2)
        elif LAND in ITEM_TARGETS.get(kind, ()):
            pygame.draw.circle(s, color, (int(cx), int(cy)), 3)

    def draw_armed_previews(self, s):
        """Выбранный (ещё не применённый) артефакт — видно только себе, куда он пойдёт: огненный круг — контур
        кольца (центр под курсором, не дальше дальности), луч и стена деревьев — пунктир по прицелу."""
        for pid in self.my_pids():
            slot = self.armed_slot(pid)
            p = snap_player(self.session.snap, pid)
            if slot is None or not p:
                continue
            kind = p["items"][slot]
            aim = p.get("aim") or 0.0
            color = self.side_color(pid)
            t = pygame.time.get_ticks() / 1000
            if kind in ITEM_TARGETS:              # целевой артефакт: зона у курсора, цель в ней, круг дальности
                self.draw_target_zone(s, p, pid, kind, aim, color, t)
            if kind == "sentries":              # страж: ренж и точка посадки
                cx, cy = self.sentry_spot(p, pid)
                pygame.draw.circle(s, (*color,), (int(p["x"]), int(p["y"])), int(SENTRY_PLACE_RANGE), 1)
                pygame.draw.circle(s, (16, 12, 20), (int(cx), int(cy)), int(SENTRY_R) + 5, 4)
                pygame.draw.circle(s, (120, 230, 120), (int(cx), int(cy)), int(SENTRY_R) + 5, 2)
            if kind == "watertrio":             # водяной выстрел: ренж и будущая лужа
                cx, cy = self.water_spot(p, pid)
                pygame.draw.circle(s, (*color,), (int(p["x"]), int(p["y"])), int(WATER_RANGE), 1)
                n = 22
                for i in range(0, n, 2):
                    a0 = (i + t * 4) * 2 * math.pi / n
                    a1 = a0 + 2 * math.pi / n
                    pts = [(cx + math.cos(a) * WATER_R, cy + math.sin(a) * WATER_R) for a in (a0, (a0 + a1) / 2, a1)]
                    pygame.draw.lines(s, (16, 12, 20), False, pts, 4)
                    pygame.draw.lines(s, (120, 225, 255), False, pts, 2)
            if kind == "firering":
                pygame.draw.circle(s, (*color,), (int(p["x"]), int(p["y"])), int(FIRE_RING_RANGE), 1)
                reach = self.reach_for(pid)
                d = min(FIRE_RING_RANGE, reach)
                x = max(FIRE_RING_R, min(F().width - FIRE_RING_R, p["x"] + math.cos(aim) * d))
                y = max(TOP + FIRE_RING_R, min(F().bottom - FIRE_RING_R, p["y"] + math.sin(aim) * d))
                n = 28
                for i in range(n):                 # пунктирный круг, бегущий по кругу
                    if i % 2:
                        continue
                    a0 = (i + t * 4) * 2 * math.pi / n
                    a1 = a0 + 2 * math.pi / n
                    pts = [(x + math.cos(a) * FIRE_RING_R, y + math.sin(a) * FIRE_RING_R) for a in (a0, (a0 + a1) / 2, a1)]
                    pygame.draw.lines(s, (16, 12, 20), False, pts, 4)
                    pygame.draw.lines(s, (255, 140, 60), False, pts, 2)
                pygame.draw.circle(s, (255, 140, 60), (int(x), int(y)), 3)
            elif kind == "wall":                  # зеркало: отрезок под курсором, лицом от мага
                d = max(WALL_MIN, min(WALL_RANGE, self.reach_for(pid)))
                cx, cy = p["x"] + math.cos(aim) * d, p["y"] + math.sin(aim) * d
                tx, ty = -math.sin(aim), math.cos(aim)
                for j in range(-int(WALL_H // 2), int(WALL_H // 2), 14):
                    a = (cx + tx * j, cy + ty * j)
                    b = (cx + tx * min(j + 8, WALL_H / 2), cy + ty * min(j + 8, WALL_H / 2))
                    pygame.draw.line(s, (16, 12, 20), a, b, 5)
                    pygame.draw.line(s, (220, 230, 255), a, b, 3)
                pygame.draw.line(s, color, (cx, cy), (cx + math.cos(aim) * 14, cy + math.sin(aim) * 14), 2)
            elif kind == "acidrain":              # кислотный дождь: ренж и область поражения
                cx, cy = self.acid_spot(p, pid)
                pygame.draw.circle(s, (*color,), (int(p["x"]), int(p["y"])), int(ACID_RANGE), 1)
                n = 26
                for i in range(0, n, 2):
                    a0 = (i - t * 3) * 2 * math.pi / n
                    a1 = a0 + 2 * math.pi / n
                    pts = [(cx + math.cos(a) * ACID_R, cy + math.sin(a) * ACID_R) for a in (a0, (a0 + a1) / 2, a1)]
                    pygame.draw.lines(s, (16, 12, 20), False, pts, 4)
                    pygame.draw.lines(s, (150, 240, 100), False, pts, 2)
                for u in self.session.snap.get("players", []) + self.session.snap.get("clones", []) + self.session.snap.get("mobs", []):
                    if u.get("dead") is None and math.hypot(u["x"] - cx, u["y"] - cy) <= ACID_R + u.get("r", 12):
                        rr = u.get("r", 12) + 7
                        pygame.draw.circle(s, (16, 12, 20), (int(u["x"]), int(u["y"])), int(rr), 4)
                        pygame.draw.circle(s, (210, 255, 120), (int(u["x"]), int(u["y"])), int(rr), 2)
            elif kind == "lasso":                 # область захвата: все враги внутри круга
                cx, cy = self.lasso_spot(p, pid)
                pygame.draw.circle(s, (*color,), (int(p["x"]), int(p["y"])), int(LASSO_RANGE), 1)
                n = 24
                for i in range(0, n, 2):           # пунктирная область захвата
                    a0 = (i + t * 4) * 2 * math.pi / n
                    a1 = a0 + 2 * math.pi / n
                    pts = [(cx + math.cos(a) * LASSO_R, cy + math.sin(a) * LASSO_R) for a in (a0, (a0 + a1) / 2, a1)]
                    pygame.draw.lines(s, (16, 12, 20), False, pts, 4)
                    pygame.draw.lines(s, (255, 150, 60), False, pts, 2)
                team = p.get("team") or pid
                units = [u for u in self.session.snap.get("players", [])
                         if (u.get("team") or u["id"]) != team and u.get("dead") is None and not u.get("out")]
                for c in self.session.snap.get("clones", []):
                    owner = next((q for q in self.session.snap.get("players", []) if q["id"] == c.get("owner")), None)
                    if owner is not None and (owner.get("team") or owner["id"]) != team:
                        units.append(c)
                for u in units:                    # кого накроет — кольцо вокруг
                    if math.hypot(u["x"] - cx, u["y"] - cy) <= LASSO_R + u.get("r", 12):
                        rr = u.get("r", 12) + 7
                        pygame.draw.circle(s, (16, 12, 20), (int(u["x"]), int(u["y"])), int(rr), 4)
                        pygame.draw.circle(s, (255, 230, 120), (int(u["x"]), int(u["y"])), int(rr), 2)
            elif kind == "heal":                  # кого вылечит: союзника под курсором (зомби, двойник) или себя
                u = self.ally_under_cursor(pid) or p
                rr = u["r"] + 10
                for i in range(0, 24, 2):
                    a0 = (i + t * 3) * 2 * math.pi / 24
                    a1 = a0 + 2 * math.pi / 24
                    pa = (u["x"] + math.cos(a0) * rr, u["y"] + math.sin(a0) * rr)
                    pb = (u["x"] + math.cos(a1) * rr, u["y"] + math.sin(a1) * rr)
                    pygame.draw.line(s, (16, 12, 20), pa, pb, 4)
                    pygame.draw.line(s, (255, 110, 140), pa, pb, 2)
            elif kind in self.AIM_PREVIEW:
                length = self.AIM_PREVIEW[kind]
                for j in range(0, int(length), 18):  # пунктир по прицелу
                    k0 = j + (t * 60) % 18
                    a = (p["x"] + math.cos(aim) * (p["r"] + k0), p["y"] + math.sin(aim) * (p["r"] + k0))
                    b = (p["x"] + math.cos(aim) * (p["r"] + k0 + 9), p["y"] + math.sin(aim) * (p["r"] + k0 + 9))
                    pygame.draw.line(s, (16, 12, 20), a, b, 4)
                    pygame.draw.line(s, color, a, b, 2)

    def death_clock(self, snap):
        """Сколько секунд назад погиб маг — по своим часам: партия встаёт через DEATH_TIME после гибели
        (итог), а дух улетает дольше (SPIRIT_TIME). Снимок с полем «dead» — для рисования."""
        seen = self.play_view.death_seen
        now = pygame.time.get_ticks()
        out = []
        for p in snap.get("players", []):
            if p.get("dead") is None:
                seen.pop(p["id"], None)           # жив (новая партия) — часы сначала
                out.append(p)
            else:
                t0 = seen.setdefault(p["id"], now)
                out.append({**p, "dead": (now - t0) / 1000})
        return {**snap, "players": out}

    def death_shown(self):
        """Анимации гибели доиграли — можно показывать, кто победил."""
        seen = self.play_view.death_seen
        now = pygame.time.get_ticks()
        return all((now - t0) / 1000 >= SPIRIT_TIME for t0 in seen.values())

    def draw(self):
        self.layout = self.build_frame_layout()      # геометрия кадра — до отрисовки
        fld = field.for_mode(self.session.snap.get("mode"))
        if self.session.snap.get("mode") == "2v2":             # 2×2: поле больше окна — рисуем целиком и уменьшаем
            real = self.app.screen
            fw, fh = (round(v) for v in fld.size())
            big = getattr(self, "_big_field", None)
            if big is None or big.get_size() != (fw, TOP + fh):
                big = self._big_field = pygame.Surface((fw, TOP + fh))
            self.app.screen = big
            try:
                with field.use(fld):
                    self.draw_play_field()
            finally:
                self.app.screen = real
            area = big.subsurface((0, TOP, fw, fh))
            real.blit(pygame.transform.smoothscale(area, (WIDTH, HEIGHT - TOP)), (0, TOP))
        else:
            self.draw_play_field()
        self.draw_play_ui()
        self.draw_pick_field()

    def draw_pick_field(self):
        """Над погибшим — выбор героя следующей фракции на время возрождения."""
        if self.session.replay:
            return
        s = self.app.screen
        cards = self.ensure_layout().picks
        for p in self.session.snap.get("players", []):
            if not p.get("picking"):
                continue
            cands = self.pick_field_candidates(p["id"])
            pairs = cards.get(p["id"])
            if not cands or not pairs:
                continue
            idx = self.play_view.pick_field.get(p["id"], 0) % len(cands)
            for i, (r, hero) in enumerate(pairs):
                pygame.draw.rect(s, (14, 14, 22), r, border_radius=7)
                draw_unit(s, HERO_SPRITE[hero], r.center, 22, 1 if p["id"] == "blue" else -1)
                pygame.draw.rect(s, self.side_color(p["id"]) if i == idx else (70, 74, 92), r,
                                 3 if i == idx else 1, border_radius=7)
            x0, y = pairs[0][0].x, pairs[0][0].y
            total = pairs[-1][0].right - x0
            label = self.app.small.render(tr("pick.after_death", hero=tr("hero." + cands[idx])), True, WHITE)
            s.blit(label, label.get_rect(center=(x0 + total // 2, y - 12)))

    def draw_play_field(self):
        """Поле партии со всем, что на нём (в координатах поля): земли, маги, слои аддонов, прицел, надписи."""
        s = self.app.screen
        self.blit_field(s, self.session.snap)
        # кто смотрит: None — за одним компьютером (видно всё), "" — зритель по сети
        viewer = (getattr(self.net_session, "me", None) or "") if (self.net_session.net or getattr(self.net_session, "warmup", False)) and not self.watching \
            else ("" if self.watching else None)
        draw_field(s, self.death_clock(self.session.snap), self.app.tiny, viewer)   # погибший — тело и вылетающий дух
        range_overlay.draw(s, self.session.snap, self.app.settings, self.app.tiny, viewer or None)   # радиусы (настройки)
        if getattr(self, "addons", None):                # слои аддонов — поверх поля, под интерфейсом
            self.addons.draw_field(s, self.session.snap, viewer or None, self.app.tiny)
        self.draw_armed_previews(s)
        if len(self.session.snap["players"]) > 2:
            self.draw_leader_stars(s)
        target = getattr(self, "walk_to", None)
        if target:                                     # «идти к курсору»: куда идёт маг — ромбик на земле
            x, y = int(target[0]), int(target[1])
            pts = [(x, y - 6), (x + 9, y), (x, y + 6), (x - 9, y)]
            pygame.draw.polygon(s, (16, 12, 20), pts, 4)
            pygame.draw.polygon(s, self.side_color(self.mouse_button_side() or "blue"), pts, 2)
        for text, x, y, t, color in self.play_view.popups:
            img = self.app.font.render(text, True, color)
            img.set_alpha(int(255 * min(1, t / 0.5)))
            rect = img.get_rect(center=(int(x), int(y)))
            rect.clamp_ip(pygame.Rect(0, TOP, F().width, F().bottom - TOP))
            s.blit(img, rect)
        dx, dy = self.shake_offset()
        if dx or dy:                                   # большое заклинание: поле дрожит (панель сверху — нет)
            area = pygame.Rect(0, TOP, F().width, F().bottom - TOP)
            shaken = s.subsurface(area).copy()
            s.fill((0, 0, 0), area)
            s.blit(shaken, (dx, TOP + dy))

    def draw_cursor(self):
        """Один перекрестие-курсор поверх всего окна, включая статус-бар."""
        if not getattr(self, "mouse_captured", False):
            return
        pos = getattr(self, "ui_mouse", None)
        if not pos:
            return
        if self.shop_at(self.shop_cursor()):
            return                                  # в магазине уже рисуется стрелка
        if not self.mouse_pos:
            return
        x, y = (int(v) for v in self.pointer().field_to_screen(self.mouse_pos))
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            return
        for color, w in (((16, 12, 20), 4), ((255, 255, 255), 2)):
            pygame.draw.circle(self.app.screen, color, (x, y), 9, w)
            pygame.draw.line(self.app.screen, color, (x - 14, y), (x - 5, y), w)
            pygame.draw.line(self.app.screen, color, (x + 5, y), (x + 14, y), w)
            pygame.draw.line(self.app.screen, color, (x, y - 14), (x, y - 5), w)
            pygame.draw.line(self.app.screen, color, (x, y + 5), (x, y + 14), w)

    def draw_hud_layer(self):
        """HUD и попапы поверх поля, в координатах окна: статус, затем подсказка. Прямо на экран — без
        полноэкранного прозрачного слоя (его выделение и наложение каждый кадр — заметная доля кадра в браузере)."""
        self.draw_hud()
        self.draw_hud_tooltips()

    def draw_play_ui(self):
        """Поверх поля — в координатах окна: панель, отсчёт, итог, пауза, чат."""
        s = self.app.screen
        if self.shops_visible():
            self.draw_shops()
        else:
            self.shop_hover = None
        self.draw_hud_layer()
        self.draw_countdown()

        if self.session.snap["winner"] and self.death_shown():   # сначала дух улетает, потом — кто победил
            shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 150))
            s.blit(shade, (0, 0))
            w = self.session.snap["winner"]
            if w == "draw":                            # погибли оба, пока улетал дух первого
                t = self.app.big.render(tr("win.draw"), True, WHITE)
            else:
                t = self.app.big.render(tr("win", name=self.player_label(w)), True, self.side_color(w))
            s.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
            hint = tr("win.hint")
            if getattr(self.net_session, "warmup", False):
                hint = tr("net.warm_again")
            elif self.watching:
                hint = tr("net.watch_over")
            elif self.net_session.net:
                other = "red" if self.net_session.me == "blue" else "blue"
                if self.my_ready():
                    hint = tr("net.rematch_wait")
                elif (self.net_session.net_seats.get(other) or {}).get("ready"):
                    hint = tr("net.rematch_other", name=self.player_label(other))
            t = self.app.font.render(hint, True, WHITE)
            s.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 40)))
            if self.net_session.net and not self.watching:      # по сети — «Реванш» и «В лобби»
                self.ui.button((WIDTH // 2 - 120, HEIGHT // 2 + 100), tr("net.rematch"),
                            lambda: self.on_key(pygame.KSCAN_R), w=210, sel=self.my_ready())
                self.ui.button((WIDTH // 2 + 120, HEIGHT // 2 + 100), tr("net.to_lobby"),
                            lambda: self.on_key(pygame.KSCAN_ESCAPE), w=210)
            else:
                # щелчок по экрану победы — «ещё раз» (через секунду, чтобы случайный щелчок не перезапустил)
                self.ui.hit((0, 0, WIDTH, HEIGHT), lambda: self.play_view.win_time and
                         pygame.time.get_ticks() - self.play_view.win_time > 1000 and self.on_key(pygame.KSCAN_R))
        if not self.session.snap["winner"]:
            self.draw_hold()
        if self.session.paused and not self.session.snap["winner"]:
            self.draw_pause()
        self.chat.draw()
        if self.net_session.net:
            self.draw_net_notice()
            self.draw_watch_banner()
        banner = (self.replay_banner() if getattr(self.session, "replay", None) else
                  tr("net.warm_banner") if getattr(self.net_session, "warmup", False) else None)
        if banner:                                 # повтор или разминка против бота — надпись внизу
            img = self.app.small.render(banner, True, (255, 230, 140))
            box = img.get_rect(midbottom=(WIDTH // 2, HEIGHT - 8)).inflate(20, 8)
            pygame.draw.rect(s, (16, 12, 20), box, border_radius=8)
            s.blit(img, img.get_rect(center=box.center))
        self.draw_cursor()
        pygame.display.flip()
