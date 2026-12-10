"""Чистая геометрия интерфейса партии.

`build_layout` ничего не рисует и не меняет игру: он раскладывает ячейки,
строки магазина, карточки выбора героя и зоны статус-бара по снимку. Отрисовка
и ввод читают одни и те же прямоугольники (`FrameLayout`).
"""
from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from typing import Callable

import pygame

from ..config import (
    AMMO_COLOR,
    BAD_TEXT,
    GEAR_ITEMS,
    GREY,
    HEIGHT,
    HUD_CENTER,
    HUD_H,
    INVENTORY_SIZE,
    MONEY_COLOR,
    QUEUE_SHOWN,
    SHOP_PAD,
    SHOP_ROW_H,
    SHOP_WIDTH,
    TOP,
    WHITE,
    WIDTH,
)
from ..gamepad import PAD_ITEM_LAYOUT
from ..items import EFFECT_ICON, ITEMS, WEAPON_ITEMS, is_cast, item_price

Measure = Callable[[str], tuple[int, int]]


@dataclass
class LayoutMetrics:
    """Измерение текста без отрисовки: размеры шрифтов small и font."""

    small: Measure
    font: Measure


@dataclass
class FrameLayout:
    """Всё, что нужно кадру: прямоугольники поля, HUD и интерактивных зон."""

    screen: tuple[int, int]
    scale: float
    hud: pygame.Rect
    field: pygame.Rect
    snap_id: int = 0
    items: list[dict] = dc_field(default_factory=list)
    status: list[dict] = dc_field(default_factory=list)
    shops: list[dict] = dc_field(default_factory=list)
    picks: dict[str, list[tuple[pygame.Rect, str]]] = dc_field(default_factory=dict)
    panels: list[dict] = dc_field(default_factory=list)
    status_blocks: dict[str, dict] = dc_field(default_factory=dict)
    anchors: dict[tuple, pygame.Rect] = dc_field(default_factory=dict)
    burn: dict[str, pygame.Rect] = dc_field(default_factory=dict)     # кнопка «Жжение земли» игрока

    def burn_at(self, pos):
        if pos is None:
            return None
        return next((pid for pid, r in self.burn.items() if r.collidepoint(pos)), None)

    def item_at(self, pos):
        if pos is None:
            return None
        return next((h for h in self.items if h["rect"].collidepoint(pos)), None)

    def status_at(self, pos):
        if pos is None:
            return None
        return next((h for h in self.status if h["rect"].collidepoint(pos)), None)

    def shop_at(self, pos):
        if pos is None:
            return None
        return next((h for h in self.shops if h["rect"].collidepoint(pos)), None)


# ------------------------------------------------------------------ инвентарь

BURN_BUTTON, BURN_GAP = 48, 22        # кнопка «Жжение земли» рядом с ячейками


def inventory_rects(screen_size, left, pad):
    """Ячейки инвентаря 1×1: ромбом для геймпада или в ряд; (rects, x0, width)."""
    width_screen, _ = screen_size
    if pad:
        size, gap = 36, 2
        width = 3 * size + 2 * gap
        x0 = width_screen // 2 - HUD_CENTER - width if left else width_screen // 2 + HUD_CENTER
        cx, cy = x0 + width // 2, HUD_H // 2
        step_x, step_y = size + gap, (HUD_H - size) // 2 - 2
        rects = []
        for dx, dy in PAD_ITEM_LAYOUT:
            r = pygame.Rect(0, 0, size, size)
            r.center = (cx + dx * step_x, cy + dy * step_y)
            rects.append(r)
        return rects, x0, width
    size, gap = 40, 4
    width = INVENTORY_SIZE * size + (INVENTORY_SIZE - 1) * gap
    x0 = width_screen // 2 - HUD_CENTER - width if left else width_screen // 2 + HUD_CENTER
    y = (HUD_H - size) // 2
    return [pygame.Rect(x0 + i * (size + gap), y, size, size) for i in range(INVENTORY_SIZE)], x0, width


def team_inventory_rects(screen_size, left, row):
    """Ячейки инвентаря 2×2: две строки у каждой стороны."""
    width_screen, _ = screen_size
    size, gap = 34, 3
    cy = 4 + row * 40 + 18
    width = INVENTORY_SIZE * size + (INVENTORY_SIZE - 1) * gap
    x0 = width_screen // 2 - HUD_CENTER - 6 - width if left else width_screen // 2 + HUD_CENTER + 6
    return [pygame.Rect(x0 + i * (size + gap), cy - size // 2, size, size)
            for i in range(INVENTORY_SIZE)]


# ------------------------------------------------------------------ статус-бар


def chips_for(p, snap):
    """Значки второй строки статуса — тот же список, что рисует `status_chips`."""
    ammo = p["ammo"]
    chips = [("+", f"Lv{p.get('level', 1)}", MONEY_COLOR)]     # уровень героя (текст, без значка)
    if p.get("lives_total", 1) > 1:             # 1×1 на жизни: жизней осталось (xN)
        chips.append(("+", f"x{p.get('lives', 1)}", BAD_TEXT))
    chips += [
        ("money", str(p.get("money", 0)), MONEY_COLOR),
        ("ammo", str(ammo), AMMO_COLOR if ammo > 0 else BAD_TEXT),
    ]
    if p.get("max_mana"):
        chips.append(("mana", str(p.get("mana", 0)), (120, 170, 255)))
    effects = sorted(p["effects"].items(), key=lambda e: (e[0] not in WEAPON_ITEMS, -e[1]))
    for name, t in effects:
        kind = EFFECT_ICON.get(name, name)
        label = f"{p['shield_hits']}×{t:.0f}" if name == "shield" else f"{t:.0f}"
        chips.append((kind, label, ITEMS[kind][1]))
    walls = [w["life"] for w in snap["walls"] if w["owner"] == p["id"]]
    if walls:
        label = f"{max(walls):.0f}" if len(walls) == 1 else f"{len(walls)}×{max(walls):.0f}"
        chips.append(("wall", label, ITEMS["wall"][1]))
    clones = sum(1 for c in snap["clones"] if c["owner"] == p["id"])
    if clones:
        chips.append(("clones", f"×{clones}", ITEMS["clones"][1]))

    queue = p.get("queue", [])
    if queue:                                   # очередь: что встанет в ячейки следующим
        chips.append(("|", "", GREY))
        for kind in queue[:QUEUE_SHOWN]:
            chips.append(("queue:" + kind, "", WHITE))
        if len(queue) > QUEUE_SHOWN:
            chips.append(("+", f"+{len(queue) - QUEUE_SHOWN}", WHITE))
    return chips


CHIP_R, CHIP_GAP = 9, 10


def chip_width(kind, label, text_width):
    """Ширина одного значка — как в прежнем `status_chips`."""
    if kind == "|":
        return 2
    if kind == "+":
        return text_width
    if kind.startswith("queue:"):
        return 2 * CHIP_R
    return 2 * CHIP_R + 3 + text_width


def chip_rects(chips, metrics):
    """Полоса значков: [(kind, label, color, rect)] и общая ширина."""
    out, x = [], 0
    for kind, label, color in chips:
        w = chip_width(kind, label, metrics(label)[0])
        out.append((kind, label, color, pygame.Rect(x, 0, w, 2 * CHIP_R + 2)))
        x += w + CHIP_GAP
    total = max(1, x - CHIP_GAP) if out else 0
    return out, total


def name_line_geometry(p, snap, label, metrics):
    """Первая строка статуса: подпись и четыре значка снаряжения."""
    lives = snap.get("team_lives")
    if lives:                                     # 2×2: сколько возрождений осталось у команды
        label += f"  ♥{lives[p.get('team') or p['id']]}"
    name_w, name_h = metrics(label)
    r, gap = 10, 4
    width = name_w + 12 + len(GEAR_ITEMS) * (2 * r + gap)
    height = max(name_h, 2 * r + 2)
    cy = height // 2
    gear = []
    x = name_w + 12
    for kind in GEAR_ITEMS:
        gear.append((kind, pygame.Rect(x, cy - r - 1, 2 * r + 2, 2 * r + 2)))
        x += 2 * r + gap
    return {"label": label, "width": width, "height": height, "gear": gear}


def _place(width, height, cy, left, screen_w):
    """Прямоугольник строки: midleft=(10, cy) или midright=(WIDTH-10, cy)."""
    x = 10 if left else screen_w - 10 - width
    return pygame.Rect(x, cy - height // 2, width, height)


def status_block(p, snap, pid, inv_w, screen_size, metrics, labels):
    """Обе строки статуса игрока 1×1: где рисовать и какие зоны клика.

    Строка, которая не влезает в свободное место, масштабируется и зон не даёт —
    как в прежнем `draw_hud`.
    """
    width_screen, _ = screen_size
    left = (p.get("team") or pid) == "blue"
    avail = width_screen // 2 - HUD_CENTER - inv_w - 20
    label = labels.get(pid, pid)
    name = name_line_geometry(p, snap, label, metrics.font)
    name_scaled = name["width"] > avail
    name_rect = _place(avail if name_scaled else name["width"], name["height"],
                       HUD_H // 2 - 14, left, width_screen)
    name_hits = []
    if not name_scaled:
        for kind, r in name["gear"]:
            name_hits.append({"rect": r.move(name_rect.x, name_rect.y), "side": pid,
                              "kind": kind, "label": ""})
    chips = chips_for(p, snap)
    chip_rows, chip_total = chip_rects(chips, metrics.small)
    chips_scaled = chip_total > avail
    chips_rect = _place(avail if chips_scaled else chip_total, 2 * CHIP_R + 2,
                        HUD_H // 2 + 14, left, width_screen)
    chip_hits = []
    k = chips_rect.w / chip_total if chips_scaled and chip_total else 1.0   # сжаты по ширине — и места наведения
    for kind, chip_label, _color, r in chip_rows:
        rect = pygame.Rect(chips_rect.x + round(r.x * k), chips_rect.y + r.y, max(1, round(r.w * k)), r.h)
        chip_hits.append({"rect": rect, "side": pid, "kind": kind, "label": chip_label})
    block = {
        "name": {"rect": name_rect, "scaled": name_scaled, "hits": name_hits},
        "chips": {"rect": chips_rect, "scaled": chips_scaled, "hits": chip_hits},
    }
    return block, name_hits + chip_hits


# ------------------------------------------------------------------ магазин и выбор


def shop_panels(snap, shop_pids, screen_size):
    """Панели и строки магазина для своих игроков, стоящих на магазине."""
    width_screen, _ = screen_size
    players = {p["id"]: p for p in snap.get("players", [])}
    shops = {shop["kind"]: shop for shop in snap.get("shops", [])}
    panels, rows = [], []
    for side in shop_pids:
        p = players.get(side)
        if p is None or not p.get("in_shop"):
            continue
        shop = shops.get(p.get("shop"))
        if shop is None:
            continue
        team = p.get("team", side)
        mates = {k for q in players.values() if q.get("team") == team for k in (q.get("items") or ()) if is_cast(k)}
        owned = set(p.get("items") or ()) | mates
        stock = [k for k in shop.get("stock", []) if k not in owned]     # купленное (и напарником) — не предлагаем
        if p.get("max_mana") and shop["kind"] in ("blue", "red") and shop["kind"] != p.get("team", side):
            stock = []                    # касты продаёт только свой магазин
        if not stock:
            continue
        x0 = 0 if side.startswith("blue") else width_screen - SHOP_WIDTH
        y0 = TOP
        panel = pygame.Rect(x0, y0, SHOP_WIDTH, 2 * SHOP_PAD + SHOP_ROW_H * len(stock))
        panels.append({"rect": panel, "side": side})
        for i, kind in enumerate(stock):
            rows.append({"rect": pygame.Rect(x0 + 1, y0 + SHOP_PAD + i * SHOP_ROW_H,
                                             SHOP_WIDTH - 2, SHOP_ROW_H),
                         "side": side, "kind": kind, "price": item_price(kind, p.get("gear") or ())})
    return panels, rows


def pick_cards(snap, screen_size):
    """Карточки выбора героя после гибели: {pid: [(rect, hero), ...]}."""
    width_screen, height_screen = screen_size
    out = {}
    for p in snap.get("players", []):
        if not p.get("picking"):
            continue
        cands = list(p.get("pick_options") or [])
        if not cands:
            continue
        size, gap = 58, 8
        total = len(cands) * size + (len(cands) - 1) * gap
        x0 = max(8, min(width_screen - total - 8, int(p["x"]) - total // 2))
        y = max(TOP + 12, min(height_screen - 120, int(p["y"]) - 100))
        out[p["id"]] = [
            (pygame.Rect(x0 + i * (size + gap), y, size, size), hero)
            for i, hero in enumerate(cands)
        ]
    return out


# ------------------------------------------------------------------ сборка


def build_layout(snap, settings, screen_size=None, *, metrics=None, labels=None,
                 pad_pids=(), shop_pids=(), picks=True):
    """Собрать `FrameLayout` по снимку — без отрисовки и без изменения состояния.

    `metrics` — размеры шрифтов (`LayoutMetrics`); без них зоны статус-бара пусты.
    `labels` — готовые подписи игроков (их знает приложение, а не геометрия).
    """
    width_screen, height_screen = screen_size or (WIDTH, HEIGHT)
    labels = labels or {}
    players = list(snap.get("players", []))
    layout = FrameLayout(
        screen=(width_screen, height_screen),
        scale=(snap.get("field") or [width_screen, height_screen - TOP])[0] / width_screen,
        snap_id=id(snap),
        hud=pygame.Rect(0, 0, width_screen, HUD_H),
        field=pygame.Rect(0, TOP, width_screen, height_screen - TOP),
    )
    if len(players) > 2:
        for team in ("blue", "red"):
            left = team == "blue"
            for row, pid in enumerate((team, team + "2")):
                p = next((q for q in players if q["id"] == pid), None)
                if p is None:
                    continue
                for i, (kind, r) in enumerate(zip(p["items"], team_inventory_rects(
                        screen_size, left, row))):
                    layout.items.append({"rect": r, "side": pid, "slot": i, "kind": kind})
                    layout.anchors[("item", pid, i)] = r
    else:
        pad = set(pad_pids)
        for p in players:
            pid = p["id"]
            left = (p.get("team") or pid) == "blue"
            has_pad = pid in pad
            rects, x0, inv_w = inventory_rects(screen_size, left, has_pad)
            for i, (kind, r) in enumerate(zip(p["items"], rects)):
                layout.items.append({"rect": r, "side": pid, "slot": i, "kind": kind})
                layout.anchors[("item", pid, i)] = r
            size = BURN_BUTTON                # «Жжение земли» — снаружи от ячеек
            bx = x0 - BURN_GAP - size if left else x0 + inv_w + BURN_GAP
            layout.burn[pid] = pygame.Rect(bx, (HUD_H - size) // 2, size, size)
            inv_w += BURN_GAP + size
            if metrics is not None:
                block, hits = status_block(p, snap, pid, inv_w, screen_size, metrics, labels)
                layout.status_blocks[pid] = block
                layout.status.extend(hits)
                for hit in hits:
                    layout.anchors[("status", pid, hit["kind"])] = hit["rect"]

    if shop_pids:
        layout.panels, layout.shops = shop_panels(snap, shop_pids, screen_size)
        for hit in layout.shops:
            layout.anchors[("shop", hit["side"], hit["kind"])] = hit["rect"]
    if picks:
        layout.picks = pick_cards(snap, screen_size)
    return layout
