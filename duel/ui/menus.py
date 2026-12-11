"""Экраны меню: главное меню, обновление, выбор героев, настройки, клавиши, справка.

A11 close: вынесено из `screens_menus.py`; `MenuScreens` получает `ScreenContext`.
"""
"""Экраны меню: главное меню, обновление, выбор героев, настройки, клавиши, справка.

Подмешивается в ScreensMixin (duel/screens.py)."""
import pygame

from ..platform import WEB
def bot_level_name(level):
    """Как назвать бота в настройках: «обычный» или «ИИ fire-v2»."""
    return tr("bot_level.ai", name=level[3:]) if level.startswith("ai:") else tr("bot_level." + level)


from ..config import (
    SPELL_TEXT,
    SHOT_COOLDOWN,
    HELP_BASICS,
    ARENA_DPS,
    ARTIFACT_LIFETIME,
    FOE_LAND_DPS,
    AMMO_PACK,
    BAD_TEXT,
    BG,
    BLUE,
    GREY,
    HEIGHT,
    HELP_LANDS,
    HELP_TABS,
    HERO_LAND,
    HERO_COLOR,
    HERO_SPRITE,
    MELEE_COOLDOWN,
    MELEE_DAMAGE,
    MOB_EVERY,
    MOB_TOTAL_SLOTS,
    MOB_RANGE,
    MOB_RANGED_EVERY,
    QUEUE_SHOWN,
    START_AMMO,
    WEAPON_MAX,
    WEAPON_TIME,
    WHITE,
    WIDTH,
)
from ..i18n import t as tr
from ..demos import Demo, has_demo, load as load_demo
from ..icons import draw_icon
from ..items import item_help, item_name


from ..sprites import draw_unit, has_tile, sprite_image, sprite_size, tiled_image





class MenuScreens:

    def __init__(self, ctx):
        object.__setattr__(self, "ctx", ctx)

    def __getattr__(self, name):
        return getattr(self.ctx, name)

    def __setattr__(self, name, value):
        setattr(self.ctx, name, value)
    def draw_menu(self):
        self.sync_menu()
        if WEB and not getattr(self, "web_tried", False):     # браузер: сразу к своему серверу
            self.web_tried = True
            self.connect_web()
        s = self.app.screen
        s.fill(BG)
        img = self.app.big.render(tr("title"), True, WHITE)
        s.blit(img, img.get_rect(center=(WIDTH // 2, 100)))
        for i in range(len(self.menu)):
            sel = i == self.menu_index
            rect = pygame.Rect(0, 0, 460, 40)
            rect.center = (WIDTH // 2, 190 + i * (47 if len(self.menu) <= 6 else 40))
            pygame.draw.rect(s, (40, 46, 66) if sel else (26, 29, 40), rect, border_radius=10)
            pygame.draw.rect(s, BLUE if sel else GREY, rect, 2, border_radius=10)
            txt = self.app.font.render(f"{i + 1}.  {self.menu_label(i)}", True, WHITE if sel else GREY)
            s.blit(txt, txt.get_rect(center=rect.center))
            self.ui.hit(rect, lambda i=i: (setattr(self, "menu_index", i), self.menu_select()),
                     lambda i=i: setattr(self, "menu_index", i))
        if not WEB:                               # в браузере выходить некуда — закрывают вкладку
            self.ui.button((70, HEIGHT - 30), tr("menu.quit"), lambda: pygame.event.post(pygame.event.Event(pygame.QUIT)),
                        w=120)
        message = self.menu_message or (getattr(self.net_session, "join_error", None) if WEB else None)
        if message:
            img = self.app.font.render(message, True, BAD_TEXT)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 528)))
        u = self.app.updater
        if u.available and not u.can_install:       # из исходников: только сообщить
            img = self.app.small.render(tr("update.source", v=u.latest), True, (120, 220, 140))
            s.blit(img, img.get_rect(center=(WIDTH // 2, 40)))
        text = f"v{u.version}" if WEB else f"v{u.version}  ·  {self.update_status_text(short=True)}"
        rect = pygame.Rect((0, 0), self.app.tiny_text.size(text))
        rect.bottomright = (WIDTH - 8, HEIGHT - 6)
        img = self.app.tiny_text.render(text, True, WHITE if self.ui.hovered(rect) and not WEB else GREY)
        s.blit(img, rect)
        if not WEB:                               # в браузере обновлять нечего
            self.ui.hit(rect.inflate(8, 8), self.check_updates_now)         # щелчок — проверить сейчас
        hints = [(tr("menu.hint", n=len(self.menu)), GREY)]
        n = len(self.pads.pads)
        if n:
            roles = [tr("pads.blue"), tr("pads.red")]
            names = ",  ".join(f"{c.name} — {roles[i] if i < 2 else tr('pads.spare')}"
                               for i, (_, c) in enumerate(self.pads.pads))
            hints += [(tr("pads.list", list=names), WHITE), (tr("pads.hint"), GREY)]
        else:
            hints.append((tr("pads.none"), GREY))
        for i, (text, color) in enumerate(hints):
            img = self.app.small.render(text, True, color)
            s.blit(img, img.get_rect(center=(WIDTH // 2, 560 + i * 25)))
        pygame.display.flip()

    def draw_update(self):
        """Делегат: экран обновления — в duel/screen_update.py."""
        from ..screen_update import draw
        draw(self.context, self.app.updater)

    def draw_pick(self):
        """Выбор героев за одним компьютером — общий экран duel/screen_pick.py; сверху — кто играет."""
        from .. import screen_pick
        ctl = self.pick_ctl
        ses = ctl.session

        def top():
            self.ui.back_button()
            self.seat_ctl.draw_seats_row({side: HERO_COLOR[ses.current(side)] for side in ses.sides})

        screen_pick.draw(self.context, ctl, top)
        pygame.display.flip()

    def draw_replays(self):
        """Делегат: экран повторов — в duel/screen_replays.py."""
        from ..screen_replays import draw
        draw(self.context)

    def draw_replay_row(self, r, rect, sel):
        """Делегат: строка повтора — в duel/screen_replays.py (нужна и «Последним играм»)."""
        from ..screen_replays import draw_row
        draw_row(self.context, r, rect, sel)

    def draw_settings(self):
        """Делегат: экран настроек — в duel/screen_settings.py."""
        from ..screen_settings import draw
        draw(self.context, self.settings_view)

    def draw_lang_pick(self):
        """Делегат: выбор языка — в duel/screen_lang_pick.py."""
        from ..screen_lang_pick import draw
        draw(self.context, self.lang_pick)

    def draw_crash_ask(self):
        """Делегат: сам экран — в duel/screen_crash_ask.py (A5b/B3c)."""
        from ..screen_crash_ask import draw
        draw(self.context)

    def settings_click(self, i, rect):
        """Делегат: щелчок по строке настроек — в duel/screen_settings.py."""
        from ..screen_settings import click
        click(self.context, self.settings_view, i, rect)

    def draw_keys(self):
        """Делегат: экран клавиш — в duel/screen_keys.py."""
        from ..screen_keys import draw
        draw(self.context, self.keys_view)

    def draw_help(self):
        """Справка: вкладки (общие, герои, правила); слева список артефактов вкладки, справа — сценка
        выбранного и описание; «Подробнее» — сценка во весь экран."""
        s = self.app.screen
        s.fill(BG)
        kind = self.help_kind()
        if self.help_full and kind:
            self.draw_help_full(kind)
            pygame.display.flip()
            return
        tab = HELP_TABS[self.help_page]
        land = getattr(self, "help_land", None) if tab == "artifacts" else None
        title = tr("help.title") + (f"  ·  {self.shop_title(land)}" if land else "")
        img = self.app.font.render(title, True, WHITE if not land else self.land_color(land))
        s.blit(img, img.get_rect(center=(WIDTH // 2, 24)))
        self.draw_help_tabs()
        if tab == "rules":
            self.draw_help_rules()
        elif tab == "about":
            self.draw_help_about()
        elif tab == "artifacts" and land is None:
            self.draw_lands()
        else:
            self.draw_help_list()
            self.draw_help_focus(kind)
            note = ("" if tab == "mages" else tr("help.levels") if land == "neutral" else
                    tr("help.gear_note") if land == "arena" else tr("help.hero_note"))
            for j, line in enumerate(self.ui.wrap(note, WIDTH - 80, self.app.small) if note else []):
                img = self.app.small.render(line, True, GREY)
                s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 58 + j * 19)))
        if not (tab == "artifacts" and land is None):      # на квадратиках земель своя подсказка
            hint = self.app.small.render(tr("help.keys_land" if land else "help.keys"), True, GREY)
            s.blit(hint, hint.get_rect(center=(WIDTH // 2, HEIGHT - 16)))
        self.ui.back_button()
        pygame.display.flip()

    # что в справке: артефакт или умение мага (вкладка «Маги»)
    BASIC_FRAME = {"walk": "walk1", "shoot": "shoot", "melee": "melee_hit", "foe_land": "idle"}

    def help_name(self, kind):
        return tr(f"basic.{kind}") if kind in HELP_BASICS else item_name(kind)

    def help_text(self, kind):
        if kind in HELP_BASICS:
            return tr(f"basic.{kind}_help", cd=f"{SHOT_COOLDOWN:g}".replace(".", tr("decimal")),
                      melee=MELEE_DAMAGE, melee_cd=f"{MELEE_COOLDOWN:g}".replace(".", tr("decimal")), dps=FOE_LAND_DPS, arena_dps=ARENA_DPS)
        return item_help(kind)

    def help_color(self, kind):
        return (225, 230, 245) if kind in HELP_BASICS else SPELL_TEXT

    def help_icon(self, kind, center, r):
        if kind in HELP_BASICS:                    # умение — сам маг в нужном кадре
            draw_unit(self.app.screen, HERO_SPRITE["frost"], center, r * 0.9, 1, frame=self.BASIC_FRAME[kind])
        else:
            draw_icon(self.app.screen, kind, center, r)

    def help_tab_label(self, tab):
        if tab == "about":
            return tr("help.tab_about"), (255, 230, 140)
        if tab == "mages":
            return tr("help.tab_mages"), (225, 230, 245)
        if tab == "artifacts":
            return tr("help.tab_artifacts"), (230, 205, 120)
        return tr("help.rules"), (200, 205, 220)

    @staticmethod
    def shop_title(land):
        """Подпись магазина в «Артефактах»: нейтральный, центральный или магазин героя."""
        if land in ("neutral", "arena"):
            return tr("helpshop." + land)
        return tr("helpshop.hero", hero=tr("hero." + land))

    @staticmethod
    def land_color(land):
        return HERO_COLOR[land] if land in HERO_COLOR else (230, 205, 120) if land == "arena" else (200, 205, 220)

    def land_picture(self, land, size):
        """Кусок текстуры земли для квадратика: земля героя, арена мобов или камень нейтральной полосы."""
        cache = self.memo.setdefault("_land_pics", {})
        key = (land, size)
        if key not in cache:
            w, h = size
            ground = "neutral" if land == "neutral" else "arena" if land == "arena" else \
                HERO_LAND[land][0].removeprefix("bg_") if land in HERO_LAND else None
            if ground and has_tile(ground):           # новый бесшовный тайл — как на поле
                img = tiled_image(ground, size).copy()
            elif land == "neutral":                  # нейтральная полоса — серые плиты кладкой, как на поле
                img = pygame.Surface(size)
                img.fill((58, 58, 66))
                for yy in range(0, h, 24):
                    off = 0 if (yy // 24) % 2 == 0 else 24
                    pygame.draw.line(img, (46, 46, 54), (0, yy), (w, yy), 2)
                    for xx in range(-off, w, 48):
                        pygame.draw.line(img, (46, 46, 54), (xx, yy), (xx, yy + 24), 2)
            else:
                name = "bg_arena" if land == "arena" else HERO_LAND[land][0]
                bw, bh = sprite_size(name)                  # по пропорциям картинки: ширина — во весь квадратик
                sh = max(h, round(w * bh / bw))
                src = sprite_image(name, (w, sh))
                img = src.subsurface(pygame.Rect(0, (sh - h) // 2, w, h)).copy()
            cache[key] = img
        return cache[key]

    def draw_lands(self):
        """«Артефакты»: квадратики земель (текстура, название, значки её артефактов); щелчок — артефакты земли."""
        s = self.app.screen
        cols, gap = self.LAND_COLS, 18
        w, h = 214, 200
        x0 = (WIDTH - cols * w - (cols - 1) * gap) // 2
        for i, land in enumerate(HELP_LANDS):
            rect = pygame.Rect(x0 + (i % cols) * (w + gap), 104 + (i // cols) * (h + gap), w, h)
            self.ui.hit(rect, lambda land=land: self.open_land(land), lambda i=i: setattr(self, "land_index", i))
            sel = i == getattr(self, "land_index", 0)
            s.blit(self.land_picture(land, rect.size), rect)
            shade = pygame.Surface((w, 64), pygame.SRCALPHA)
            shade.fill((10, 10, 16, 190))
            s.blit(shade, (rect.x, rect.bottom - 64))
            color = self.land_color(land)
            name = self.shop_title(land)
            font = self.app.font if self.app.font.size(name)[0] <= w - 20 else self.app.small
            img = font.render(name, True, color)
            s.blit(img, img.get_rect(midleft=(rect.x + 12, rect.bottom - 44)))
            kinds = self.land_items(land)
            r = 11 if len(kinds) <= 8 else 8
            for j, kind in enumerate(kinds[:12]):          # значки артефактов земли
                draw_icon(s, kind, (rect.x + 20 + j * (2 * r + 4), rect.bottom - 17), r)
            pygame.draw.rect(s, color if sel else (60, 64, 80), rect, 4 if sel else 1, border_radius=6)
        note = tr("help.lands_note")
        for j, line in enumerate(self.ui.wrap(note, WIDTH - 80, self.app.small)):
            img = self.app.small.render(line, True, GREY)
            s.blit(img, img.get_rect(center=(WIDTH // 2, HEIGHT - 58 + j * 19)))

    def draw_help_tabs(self):
        """Вкладки сверху: щелчок — открыть."""
        s = self.app.screen
        n, gap, x0 = len(HELP_TABS), 6, 90
        # ширина вкладки — по надписи (длинные «Артефакты мобов» шире), всё вместе — во всю строку
        widths = [self.app.small.size(self.help_tab_label(tab)[0])[0] + 14 for tab in HELP_TABS]
        room = WIDTH - 24 - x0 - gap * (n - 1)
        widths = [w * room / sum(widths) for w in widths]
        x = float(x0)
        for i, tab in enumerate(HELP_TABS):
            rect = pygame.Rect(round(x), 48, round(widths[i]), 34)
            x += widths[i] + gap
            sel = i == self.help_page
            label, color = self.help_tab_label(tab)
            on = sel or self.ui.hovered(rect)
            pygame.draw.rect(s, (40, 46, 66) if on else (26, 29, 40), rect, border_radius=8)
            pygame.draw.rect(s, color if sel else (60, 64, 80), rect, 3 if sel else 1, border_radius=8)
            img = self.app.small.render(label, True, color if on else GREY)
            s.blit(img, img.get_rect(center=rect.center))
            self.ui.hit(rect, lambda i=i: self.help_tab(i))

    def draw_help_list(self):
        """Список артефактов вкладки: значок и название; наведение — выбрать, щелчок по выбранному — подробнее."""
        s = self.app.screen
        kinds = self.help_kinds()
        x0, y0, w = 24, 100, 300
        row = min(44, 545 // max(1, len(kinds)))          # длинный список (общие + снаряжение) — плотнее
        for i, kind in enumerate(kinds):
            rect = pygame.Rect(x0, y0 + i * row, w, row - 4)
            sel = i == min(self.help_index, len(self.help_kinds()) - 1)
            pygame.draw.rect(s, (40, 46, 66) if sel else (22, 25, 34), rect, border_radius=8)
            if sel:
                pygame.draw.rect(s, self.help_color(kind), rect, 2, border_radius=8)
            self.help_icon(kind, (rect.x + 22, rect.centery), min(15, row // 2 - 5))
            name = self.help_name(kind)
            font = self.app.font if self.app.font.size(name)[0] <= w - 52 else self.app.small
            img = font.render(name, True, self.help_color(kind) if sel else (200, 205, 220))
            s.blit(img, img.get_rect(midleft=(rect.x + 46, rect.centery)))
            self.ui.hit(rect, lambda i=i: (setattr(self, "help_index", i), setattr(self, "help_full", True)),
                     lambda i=i: setattr(self, "help_index", i))

    def help_demo_box(self):
        x0 = 344
        w = WIDTH - 24 - x0
        return pygame.Rect(x0, 100, w, w // 2)

    def draw_help_focus(self, kind):
        """Справа: сценка выбранного артефакта (или крупный значок), название, описание, «Подробнее»."""
        if kind is None:
            return
        s = self.app.screen
        box = self.help_demo_box()
        if getattr(self, "_help_focus", None) != kind:      # выбрали другой — его сценка с начала
            self._help_focus = kind
            self.memo.get("_demos", {}).pop(kind, None)
        if has_demo(kind):
            self.draw_demo(kind, box)
        else:
            pygame.draw.rect(s, (22, 25, 34), box, border_radius=8)
            pygame.draw.rect(s, (60, 64, 80), box, 1, border_radius=8)
            self.help_icon(kind, (box.centerx, box.centery - 14), 54)
            img = self.app.small.render(tr("help.no_demo"), True, GREY)
            s.blit(img, img.get_rect(center=(box.centerx, box.bottom - 26)))
        self.ui.hit(box, lambda: setattr(self, "help_full", True))
        y = box.bottom + 14
        img = self.app.font.render(self.help_name(kind), True, self.help_color(kind))
        s.blit(img, (box.x, y))
        y += 32
        for line in self.ui.wrap(self.help_text(kind), box.w, self.app.small):
            s.blit(self.app.small.render(line, True, WHITE), (box.x, y))
            y += 20
        self.ui.button((box.right - 90, y + 26), tr("help.more"), lambda: setattr(self, "help_full", True), w=180)

    def draw_help_full(self, kind):
        """«Подробнее»: сценка во весь экран (или крупный значок), под ней название и описание."""
        s = self.app.screen
        lines = self.ui.wrap(self.help_text(kind), WIDTH - 80, self.app.small)
        bottom = HEIGHT - 60 - 32 - 20 * len(lines)
        w = min(WIDTH - 40, (bottom - 20) * 2)
        box = pygame.Rect(0, 0, w, w // 2)
        box.midtop = (WIDTH // 2, 16)
        if has_demo(kind):
            self.draw_demo(kind, box)
        else:
            self.help_icon(kind, box.center, 120)
        y = box.bottom + 14
        img = self.app.font.render(self.help_name(kind), True, self.help_color(kind))
        s.blit(img, img.get_rect(midtop=(WIDTH // 2, y)))
        y += 32
        for line in lines:
            img = self.app.small.render(line, True, WHITE)
            s.blit(img, img.get_rect(midtop=(WIDTH // 2, y)))
            y += 20
        hint = self.app.small.render(tr("help.keys_full"), True, GREY)
        s.blit(hint, hint.get_rect(center=(WIDTH // 2, HEIGHT - 16)))
        self.ui.hit((0, 0, WIDTH, HEIGHT), lambda: setattr(self, "help_full", False))

    def draw_demo(self, kind, box):
        """Окошко сценки артефакта: своя маленькая партия по сценарию (assets/demos/<kind>.json)."""
        demos = self.memo.setdefault("_demos", {})
        demo = demos.get(kind)
        if demo is None:
            demo = demos[kind] = Demo(load_demo(kind))
            demo.clock = pygame.time.get_ticks()
        now = pygame.time.get_ticks()
        demo.update(min(0.1, (now - demo.clock) / 1000))
        demo.clock = now
        self.event_sounds(demo.take_events())     # сценка звучит: выстрелы, удары, артефакты
        snap = demo.snapshot()
        self.demo_snap = snap                     # для звуков-циклов сценки (шаги, огонь)
        img = self.scene_frame(snap, demo.lands_pair(), demo.cam, box.size)   # участок 2:1 — без искажений
        self.app.screen.blit(img, box)
        pygame.draw.rect(self.app.screen, (90, 96, 120), box.inflate(4, 4), 2, border_radius=6)

    def draw_help_about(self):
        """«Об игре»: что это за игра и кнопка — пересмотреть ролик первого запуска."""
        s = self.app.screen
        img = self.app.big.render("Spellgunners", True, (255, 230, 140))
        s.blit(img, img.get_rect(center=(WIDTH // 2, 190)))
        y = 260
        for line in self.ui.wrap(tr("help.about_text"), WIDTH - 260, self.app.font):
            img = self.app.font.render(line, True, WHITE)
            s.blit(img, img.get_rect(center=(WIDTH // 2, y)))
            y += 30
        row = getattr(self, "about_row", 0)
        self.ui.button((WIDTH // 2, y + 50), tr("help.watch_intro"), self.watch_intro, w=320,
                    color=(255, 230, 140) if row == 0 else None)
        # галка «Показывать при старте»: щелчок или ↓ и Enter
        on = self.app.settings.get("intro_on_start", True)
        label = self.app.font.render(tr("help.intro_on_start"), True, WHITE if row == 1 else (200, 205, 220))
        box = pygame.Rect(0, 0, 24, 24)
        total = box.w + 12 + label.get_width()
        box.topleft = (WIDTH // 2 - total // 2, y + 100)
        area = pygame.Rect(box.x - 10, box.y - 8, total + 20, box.h + 16)
        self.ui.hit(area, self.toggle_intro_on_start, lambda: setattr(self, "about_row", 1))
        if row == 1 or self.ui.hovered(area):
            pygame.draw.rect(s, (40, 46, 66), area, border_radius=8)
            pygame.draw.rect(s, (255, 230, 140), area, 2, border_radius=8)
        pygame.draw.rect(s, (20, 22, 30), box, border_radius=4)
        pygame.draw.rect(s, (200, 205, 220), box, 2, border_radius=4)
        if on:
            pygame.draw.lines(s, (120, 220, 140), False,
                              [(box.x + 5, box.centery), (box.x + 10, box.bottom - 6), (box.right - 5, box.y + 5)], 4)
        s.blit(label, label.get_rect(midleft=(box.right + 12, box.centery)))

    def draw_help_rules(self):
        s = self.app.screen
        numbers = dict(art_life=f"{ARTIFACT_LIFETIME:g}", queue=QUEUE_SHOWN, weapon=f"{WEAPON_TIME:.0f}", wmax=WEAPON_MAX,
                       ammo=START_AMMO, pack=AMMO_PACK, every=f"{MOB_EVERY:.0f}",
                       mmax=MOB_TOTAL_SLOTS, ranged=MOB_RANGED_EVERY, range=MOB_RANGE,
                       melee=MELEE_DAMAGE, melee_cd=f"{MELEE_COOLDOWN:g}".replace(".", tr("decimal")), dps=FOE_LAND_DPS, arena_dps=ARENA_DPS)
        x0, y, width = 80, 100, WIDTH - 160
        for i in range(1, 11):
            lines = self.ui.wrap(tr(f"note.{i}", **numbers), width, self.app.small)
            for j, line in enumerate(lines):
                prefix = "•  " if j == 0 else "    "
                s.blit(self.app.small.render(prefix + line, True, WHITE), (x0, y))
                y += 22
            y += 14
