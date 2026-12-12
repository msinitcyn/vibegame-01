"""Отрисовка объектов поля по снимку матча (duel/snapshot.py).

Правила (match.py, entities.py) ничего не рисуют: экран знает только снимок.
Новый вид объекта: поле в снимке + функция здесь + строка в draw_field.
"""
import math
from pathlib import Path

import pygame

from .config import (CHARGE_FX, GUST_R, HERO_LAND, MIRAGE_REVEAL, TOP, 
    BEAR_SHEET_SCALE,
    GROW_ON,
    DURATION,
    CLEANSE_FX,
    CLEAR_FX,
    GEAR_FX,
    HEAL_FX,
    WEAPON_TIME,
    ZOMBIE_RISE,
    MOBSWAP_FX,
    PEACE_FX,
    DEFLECT_FX,
    ZOMBIE_TIME,
    SHOT_FLASH,
    WALK_FPS,
    AMMO_COLOR,
    BEAM_WIDTH,
    ICE_LIFE,
    ICE_R,
    BEAR_REACH,
    SENTRY_R,
    SHOP_SPRITE_SIZE,
    FIRE_RING_HEAT,
    FIRE_RING_R,
    ZOMBIE_RADIUS,
    TREE_W,
    TREE_SPEED,
    TREE_TIME,
    AMMO_PACK,
    ARTIFACT_R,
    MONEY_RADIUS,
    MONEY_COLOR,
    BULLET_DAMAGE,
    BULLET_R,
    DEFAULT_HERO,
    HERO_COLOR,
    HERO_EDGE,
    HERO_SPRITE,
    MELEE_FLASH,
    MELEE_RANGE,
    GEAR_REACH,
    MOB_IDLE_COLOR,
    MOB_TIER_COLORS,
    MOB_SHOT_COLOR,
    MOB_SHOT_R,
    MOB_WINDUP,
    SHIELD_GAP,
    SHIELD_FLASH,
    REVEAL_TIME,
    WALL_W,
    WALL_H,
    WALL_TIME,
    FIRE_RING_TIME,
    CLONE_TIME,
)
from . import fx
from .fx.summons import draw_summon
from .fx import arts as fx_arts, bullets as fx_bullets, earth as fx_earth, mage as fx_mage, rocket as fx_rocket, smoke as fx_smoke, wings as fx_wings, ash as fx_ash, spells as fx_spells, water as fx_water, wind as fx_wind, light as fx_light, windkit as fx_windkit, darkkit as fx_darkkit
from .icons import draw_ammo_icon, draw_coin, draw_icon
from .items import ITEMS
from .sprites import tree_image, SPRITE_TO_HITBOX, dir_count, dir_frame, display_factor, draw_unit, sheet_flag, sheet_value, frame_names, own_sheet, recolored_image, sprite, sprite_px, walk_frames

DIR = {"blue": 1, "red": -1, "blue2": 1, "red2": -1}   # +1 стреляет вправо, -1 влево (стороны поля; 2×2 — и напарники)



def since_start(effect, left):
    """Сколько прошло с начала эффекта — для анимаций появления. Эффекты складываются: если времени
    больше полной длительности (наложили ещё раз), анимация появления уже прошла, а не «в минусе»."""
    total = DURATION[effect]
    return total - left if left <= total else total

def heroes_of(snap):
    """Герой каждой стороны из снимка (старые снимки без героя — по умолчанию)."""
    out = dict(DEFAULT_HERO)
    for p in snap.get("players", []):
        if p.get("hero"):
            out[p["id"]] = p["hero"]
    out.update(snap.get("heroes") or {})          # ролики: маг спрятан, а цвета его стороны нужны
    return out


def foe_of(snap, p):
    """Соперник мага p в снимке: 1×1 — второй маг; 2×2 — ближайший маг другой команды."""
    me_team = p.get("team") or p["id"]
    foes = [q for q in snap.get("players", []) if (q.get("team") or q["id"]) != me_team]
    if not foes:
        return p
    return min(foes, key=lambda q: math.hypot(q["x"] - p["x"], q["y"] - p["y"]))


def side_color(heroes, pid):
    return HERO_COLOR[heroes[pid]]


def _pos(o):
    return int(o["x"]), int(o["y"])


def draw_effects(surf, u, time=0.0):
    """Кольца и значки эффектов на маге или двойнике. Таймеры — в статусе, не на поле."""
    r = int(u["r"])
    pos = _pos(u)
    effects = u["effects"]
    if "freeze" in effects:                       # ледяная глыба: нарастает, держит, трескается
        fx_spells.draw_freeze(surf, pos, u["r"], since_start("freeze", effects["freeze"]), effects["freeze"], time)
    if "speed" in effects:
        fx_mage.draw_speed(surf, pos, r, time)
    if "mobpeace" in effects:                     # мир с мобами — волна, сияние, листочки (assets/effects/peace.json)
        fx_mage.draw_mob_peace(surf, pos, u["r"], since_start("mobpeace", effects["mobpeace"]), effects["mobpeace"], time)
    if "immune" in effects:                       # дубовая кора — пластины коры вокруг мага (assets/effects/oak.json)
        fx_mage.draw_oak_bark(surf, pos, u["r"], since_start("immune", effects["immune"]), effects["immune"], time)
    if "shield" in effects:                       # пузырь щита: соты, блик, заряды, рябь от удара
        fx_mage.draw_shield(surf, pos, u["r"], SHIELD_GAP, effects["shield"], since_start("shield", effects["shield"]),
                              -(-u.get("shield_hits", 0) // BULLET_DAMAGE),      # заряды — сколько пуль ещё выдержит
                              u.get("shield_flash", 0) / SHIELD_FLASH, time)
    if u.get("shield_break", 0) > 0:              # щит лопнул — осколки
        fx_mage.draw_shield_break(surf, pos, u["r"], SHIELD_GAP, 1 - u["shield_break"] / (SHIELD_FLASH * 1.5))
    if "nofire" in effects:                       # не стреляет — облачко с перечёркнутым автоматом над магом
        fx_mage.draw_nofire(surf, pos, u["r"], since_start("nofire", effects["nofire"]), effects["nofire"], time)
    if "slowfoe" in effects:                      # «Остановка пуль»: кольца и часы у соперника
        fx_mage.draw_slowfoe(surf, pos, u["r"], since_start("slowfoe", effects["slowfoe"]),
                             effects["slowfoe"], time)
    if "shrink" in effects:                       # «Уменьшение»: кольца сжимаются к магу
        fx_mage.draw_shrink(surf, pos, u["r"], since_start("shrink", effects["shrink"]),
                            effects["shrink"], time)
    if "invert" in effects:                       # «Перевод стрелок»: стрелки в противоположные стороны
        fx_mage.draw_invert(surf, pos, u["r"], since_start("invert", effects["invert"]),
                            effects["invert"], time)
    if "noitems" in effects:                      # «Без артефактов»: перечёркнутая сумка
        fx_mage.draw_noitems(surf, pos, u["r"], since_start("noitems", effects["noitems"]),
                             effects["noitems"], time)
    if "grow2" in effects:                        # «Соперник ×2»: разлетающееся кольцо
        fx_mage.draw_grow(surf, pos, u["r"], since_start("grow2", effects["grow2"]),
                          effects["grow2"], time)
    fx_arts.draw_auras(surf, u, lambda e, left: since_start(e, left) if e in DURATION else None, time)
    clear = u.get("clear_fx", 0)
    if clear > 0:                                 # «Убрать пули соперника»: волна от мага
        fx_mage.draw_clearfoe(surf, pos, u["r"], 1 - clear / CLEAR_FX, time)
    gear = u.get("gear_fx", 0)
    if gear > 0:                                  # надето снаряжение — вспышка
        kind = u.get("gear_fx_kind")
        fx_mage.draw_gear(surf, pos, u["r"], 1 - gear / GEAR_FX, kind,
                          ITEMS.get(kind, (None, (224, 192, 112)))[1], time)


def draw_hp(surf, u, color, font, hp=None, max_hp=None, shield=None, scale=1.0):
    """Полоска жизней над головой (двойник показывает жизни хозяина — чтобы не выдать себя)."""
    hp = u.get("hp", 0) if hp is None else hp
    max_hp = u.get("max_hp") or max(hp, 1) if max_hp is None else max_hp
    shield = u.get("shield_hits", 0) if shield is None else shield
    top = fx_mage.hp_bar_top(u["y"], u["r"] * scale)
    fx_mage.draw_hp_bar(surf, u["x"], top, hp, max_hp, shield, color, u.get("hit_flash", 0) > 0, font)
    if u.get("max_mana"):                         # мана — тонкая полоска под жизнями
        fx_mage.draw_mana_bar(surf, u["x"], top, u.get("mana", 0), u["max_mana"])


def bear_frame(p, time, name="bear"):
    """Кадр медведя: удар (встаёт на задние лапы и бьёт — atk1…, если есть, иначе swipe_wind/swipe), бег
    (вбок — run…, строго вниз/вверх — down_run…/up_run…, если нарисованы) или стоит (смотрит, куда бежал)."""
    names = set(frame_names(name))
    if p.get("melee_flash", 0) > 0:
        k = 1 - p["melee_flash"] / MELEE_FLASH
        atk = walk_frames(name, "atk")
        if atk:
            return f"atk{min(atk, int(k * atk) + 1)}"
        return "swipe_wind" if k < 0.3 else "swipe"
    mx, my = p.get("mx", 0), p.get("my", 0)
    prefix = "run"
    if not mx and my:
        prefix = "down_run" if my > 0 else "up_run"
        if f"{prefix}1" not in names:
            prefix = "run"
    if mx or my:
        _BEAR_FACE[p.get("id")] = prefix
    if p.get("moving"):
        runs = walk_frames(name, prefix) or 4
        return f"{prefix}{int(time * float(fx.params('bear').get('run_fps', 11))) % runs + 1}"
    idle = {"down_run": "idle_down", "up_run": "idle_up"}.get(_BEAR_FACE.get(p.get("id")), "idle")
    return idle if idle in names else "idle"


_BEAR_FACE = {}                  # медведь -> куда бежал последним (стоит — так и смотрит)
_BEAR_SIDE = {}                  # медведь -> влево (-1) или вправо (1) бежал последним


def bear_scale(hero):
    """Размер медведя к кругу мага: свой лист медведя — BEAR_SHEET_SCALE; старый 32-пиксельный медведь растёт
    вместе с магом, если маг нарисован крупным листом (модель 3D), — медведь всегда крупнее мага."""
    scale = float(fx.params("bear").get("scale", 1.45))
    if own_sheet(f"bear_{hero}"):
        return scale * BEAR_SHEET_SCALE
    return scale * display_factor(HERO_SPRITE[hero])


def draw_bear(surf, p, heroes, pos, facing, time):
    """Медведь Природы; первые мгновения — превращение из мага."""
    r = p["r"]
    hero = heroes[p["id"]]
    scale = bear_scale(hero)
    white = p["hit_flash"] > 0
    frame = bear_frame(p, time, f"bear_{hero}")

    def bear(k=1.0, flash=False):
        draw_unit(surf, f"bear_{hero}", (pos[0], pos[1] - r * (scale - 1) * 0.4), r * scale * k, facing,
                  white=white or flash, frame=frame)

    def mage(k=1.0, flash=False):
        draw_unit(surf, HERO_SPRITE[hero], pos, r * k, facing, white=white or flash)

    since = since_start("bear", p["effects"]["bear"])
    T = float(fx.params("bear").get("transform_time", 0.8))
    if 0 <= since < T:
        fx_mage.bear_transform(surf, pos, r, since / T, mage, bear)
    else:
        bear()


_LAST_DIR = {}                   # маг -> последнее направление (стоит — смотрит, куда шёл)


AIM_HOLD = 0.5                   # после выстрела/удара маг ещё столько секунд смотрит в сторону прицела
_AIM_UNTIL = {}                  # маг -> (до какого времени, угол)


def walk_dir_frame(name, p, time=None):
    """Кадр направления по движению, а не по прицелу (выстрел и удар — разворот к прицелу): есть шаг вбок — влево/вправо; строго вверх/вниз — вверх/вниз;
    стоит — на ближайшего противника (нет его — последнее направление). Направлений в листе 4 (вправо, вниз, влево, вверх)
    или больше — берётся ближайшее."""
    mx, my = p.get("mx", 0), p.get("my", 0)
    aim = p.get("aim")
    time = pygame.time.get_ticks() / 1000 if time is None else time     # настоящие часы: время снимка бывает 0
    if aim is not None and (p.get("shot", 0) > 0 or p.get("melee_flash", 0) > 0):
        ang = math.degrees(aim) % 360            # выстрел или удар — разворот к прицелу
        _AIM_UNTIL[p["id"]] = (time + AIM_HOLD, ang)
        return dir_frame(name, math.radians(ang))
    until, held = _AIM_UNTIL.get(p["id"], (-1.0, 0.0))
    if time < until - AIM_HOLD - 0.01:           # часы ушли назад (другая партия, повтор) — удержание сбросить
        _AIM_UNTIL.pop(p["id"], None)
    elif time < until:                           # ещё держит сторону выстрела
        return dir_frame(name, math.radians(held))
    if mx:
        ang = 0.0 if mx > 0 else 180.0
    elif my:
        ang = 90.0 if my > 0 else 270.0
    elif p.get("foe_at"):                        # стоит — смотрит на ближайшего противника
        fx, fy = p["foe_at"]
        ang = math.degrees(math.atan2(fy - p["y"], fx - p["x"])) % 360
    else:
        ang = _LAST_DIR.get(p["id"], 0.0 if DIR.get(p["id"], 1) > 0 else 180.0)
    _LAST_DIR[p["id"]] = ang
    return dir_frame(name, math.radians(ang))


DIR_WALK_FPS = 5                 # шаг модели по направлениям: смена двух кадров, раз в секунду


def grow_stage(p, rings=()):
    """Стадия роста героя (0 — обычный): +1 за каждый «растящий» эффект из GROW_ON его героя —
    действующий эффект мага или его объект на поле (кольцо огня)."""
    grow = GROW_ON.get(p.get("hero"), ())
    return sum(1 for g in grow if g in p.get("effects", {}) or (g == "firering" and p["id"] in rings))


def stage_frame(name, frame, stage):
    """Кадр стадии (s2_walk1…) — если он есть в листе героя; иначе обычный."""
    if stage <= 0:
        return frame
    names = set(frame_names(name))
    for s in range(stage, 1, -1):
        if f"s{s}_{frame}" in names:
            return f"s{s}_{frame}"
    return frame


def mage_frame(p, time):
    """Кадр мага по снимку: удар мечом, отдача выстрела, шаг или стоит. Возвращает (кадр, подъём в пикселях спрайта)."""
    if p.get("melee_flash", 0) > 0:
        k = 1 - p["melee_flash"] / MELEE_FLASH
        return ("melee_wind" if k < 0.3 else "melee_hit"), 0
    if p.get("shot", 0) > 0:
        return "shoot", 0
    if p.get("moving"):
        walks = walk_frames(HERO_SPRITE.get(p.get("hero"), "mage")) or 4    # шагов у обычной стадии столько же
        n = int(time * WALK_FPS) % walks + 1
        return f"walk{n}", (1 if walks == 4 and n in (1, 3) else 0)     # подъём — только у общего мага
    return "idle", 0


def triple_open(u):
    """Насколько раскрылись стволы тройного выстрела (0..1) — по времени с начала эффекта."""
    since = WEAPON_TIME - u["effects"].get("triple", 0)
    return max(0.0, min(1.0, since / max(0.01, float(fx.params("triple").get("open_time", 0.35)))))


def invisible_now(u):
    """Настоящая невидимость, а не туман: у неё есть отдельная анимация растворения."""
    return "invisible" in u.get("effects", {}) and not u.get("exposed", 0) > 0


def hidden_now(u):
    """Скрыт от соперника: невидимость или туман; выстрел/удар/каст выдаёт."""
    if u.get("hidden"):                       # враг в дыму — не виден
        return True
    return bool({"invisible", "fog"} & set(u.get("effects", {}))) and not u.get("exposed", 0) > 0


def foe_shop(snap, p):
    """Магазин соперника мага p (x, y) или None."""
    foe = foe_of(snap, p)
    side = (foe.get("team") or foe["id"]).rstrip("2")
    for s in snap.get("shops", []):
        if s["kind"] == side:
            return (s["x"], s["y"])
    return None


def nearest_foe(snap, p):
    """Ближайший живой враг мага p в снимке (на кого пришлось заклинание) или None."""
    foes = [q for q in snap["players"] if q.get("team", q["id"]) != p.get("team", p["id"]) and q.get("dead") is None]
    return min(foes, key=lambda q: (q["x"] - p["x"]) ** 2 + (q["y"] - p["y"]) ** 2) if foes else None


def draw_cast_fx(surf, snap, heroes, viewer=None):
    """Анимации кастов и срабатываний артефактов (поверх магов). Невидимого соперника не выдаём."""
    time = snap.get("time", 0)
    for p in snap["players"]:
        if p.get("dead") is not None or p.get("hidden") or (hidden_now(p) and viewer not in (None, p["id"])):
            continue
        color, pos, r = side_color(heroes, p["id"]), (p["x"], p["y"]), p["r"]
        cast = p.get("cast")
        if cast:
            kind, k = cast["kind"], cast["p"]
            if kind == "teleport":
                fx_wind.teleport_cast(surf, pos, r, k, p.get("aim"), time, color)
            elif kind == "gust":
                fx_wind.gust_cast(surf, pos, r, k, time, color)
            elif kind == "shopsteal":
                fx_wind.shopsteal_cast(surf, pos, foe_shop(snap, p), r, k, time, color)
        fire = p.get("fire_fx")
        if fire:
            kind, age = fire["kind"], fire["age"]
            if kind == "teleport":
                fx_wind.teleport_release(surf, (fire["x"], fire["y"]), pos, r, age, color)
            elif kind == "gust":
                fx_wind.gust_release(surf, (fire["x"], fire["y"]), GUST_R, age, color)
            elif kind == "shopsteal":
                fx_wind.shopsteal_release(surf, foe_shop(snap, p), pos, fire.get("item"), age, draw_icon)
            elif kind == "nullified":             # каст под «Обнулением» — впустую
                fx_light.release_fizzle(surf, min(1.0, age / fx_arts.RELEASE_TIME), (fire["x"], fire["y"]),
                                        fire.get("item"), draw_icon)
            else:
                fx_arts.draw_release(surf, kind, age, fx_arts.RELEASE_TIME, (fire["x"], fire["y"]), p, nearest_foe(snap, p),
                                     color, time, draw_icon, fire.get("item"))


def draw_player(surf, p, heroes, viewer=None, time=0.0, font=None):
    """Маг. Невидимый: за одним компьютером (viewer None) и себе по сети — полупрозрачный,
    сопернику и зрителям по сети — не виден совсем."""
    if p.get("mirage") and viewer not in (None, p["id"]):
        p = {**p, "x": p["mirage"][0], "y": p["mirage"][1], "mirage": None}   # сопернику — без подсказки, где маг
    sees = viewer is None or viewer == p["id"]
    if hidden_now(p):
        if invisible_now(p):
            draw_invisible(surf, p, heroes, time, sees)
            return
        if not sees:
            return
    pos = _pos(p)
    pid = p["id"]
    aim = p.get("aim")
    facing = DIR[pid] if aim is None else (1 if math.cos(aim) >= 0 else -1)   # лицом к прицелу
    if p.get("dead") is not None:                  # погиб: тело лежит, вылетает дух (секунды — «dead»)
        fx_mage.draw_death(surf, pos, p["r"], mage_image(p, heroes), p["dead"], time)
        return
    if p.get("mirage"):                            # «Мираж», себе: где сопернику виден маг — копия в мареве
        img, _ = body_image(p, heroes, pid, time)
        copy = (p["mirage"][0], p["mirage"][1])
        fx_light.mirage_link(surf, pos, copy, time)
        fx_light.draw_copy(surf, img, copy, time, 125, fx_mage.haze_blit)
    fade = p.get("mirage_fade")
    if fade:                                       # «Мираж», сопернику: настоящий маг тает (копия уже идёт сама)
        img, _ = body_image({**p, "x": fade[0], "y": fade[1]}, heroes, pid, time)
        fx_light.vanish(surf, img, (fade[0], fade[1]), p["r"], fade[2], time, fx_mage)
    real = p.get("mirage_real")
    if real:                                       # «Мираж», сопернику: попали в настоящего — проступил на миг
        img, _ = body_image({**p, "x": real[0], "y": real[1]}, heroes, pid, time)
        fx_light.reveal_flash(surf, img, (real[0], real[1]), real[2], MIRAGE_REVEAL, fx_mage.haze_blit)
    bear = "bear" in p.get("effects", {})
    effects = p.get("effects", {})
    if "quake" in effects:                         # «Толчки»: трясёт, под ногами — трещины
        pos = (pos[0] + fx_earth.quake_shake(effects["quake"], time), pos[1])
        fx_earth.draw_quake(surf, pos, p["r"], effects["quake"], time)
    if "firmground" in effects:                    # «Твёрдая почва»: каменная плита и камешки у ног
        fx_earth.draw_firmground(surf, pos, p["r"], since_start("firmground", effects["firmground"]), time)
    if "sapped" in effects:                        # «Кража скорости» у соперника: ноги вязнут
        fx_earth.draw_sapped(surf, pos, p["r"], time)
    if "overclock" in effects:                     # «Разгон» Ветра: позади — струи воздуха
        fx_wind.overclock_trail(surf, pos, p["r"], time, p.get("mx", 0), p.get("my", 0), side_color(heroes, pid))
    if "quickstep" in effects:                     # …а у Земли — ветер позади
        fx_earth.draw_quickstep(surf, pos, p["r"], time, facing)
    since = since_start("icewalk", p["effects"]["icewalk"]) if "icewalk" in p["effects"] else -1
    T = float(fx.params("ice").get("walk_cast_time", 0.5))
    if 0 <= since < T:                             # каст ледяной тропы — шипы льда из-под ног
        fx_spells.icewalk_cast(surf, pos, p["r"], since / T)
    if p["melee_flash"] > 0:                       # докуда достаёт удар — бледное кольцо
        k = min(1.0, p["melee_flash"] / MELEE_FLASH)
        radius = int(p["r"])
        reach = p.get("reach", MELEE_RANGE) + (BEAR_REACH if bear else 0) + GEAR_REACH * list(p.get("gear", ())).count("sword")
        ring = pygame.Surface((2 * (radius + reach) + 4,) * 2, pygame.SRCALPHA)
        c = ring.get_width() // 2
        a = float(fx.params("sword").get("reach_ring_alpha", 90)) if not bear else 220
        pygame.draw.circle(ring, (*side_color(heroes, pid), int(a * k)), (c, c), radius + reach, 3)
        surf.blit(ring, ring.get_rect(center=pos))
    heal = p.get("heal_fx", 0)
    heal_k = 1 - heal / HEAL_FX if heal > 0 else None
    if heal_k is not None:                         # лечение: сияние и кольцо — под магом
        fx_mage.draw_heal_back(surf, pos, p["r"], heal_k)
    clean = p.get("cleanse_fx", 0)
    clean_k = 1 - clean / CLEANSE_FX if clean > 0 else None
    if clean_k is not None:                        # очищение: мятное сияние — под магом
        fx_mage.draw_cleanse_back(surf, pos, p["r"], clean_k)
    if bear:                                       # медведь смотрит, куда бежит (бьёт — к прицелу)
        mx = p.get("mx", 0)
        if mx:
            _BEAR_SIDE[pid] = 1 if mx > 0 else -1
        side = facing if p.get("melee_flash", 0) > 0 else _BEAR_SIDE.get(pid, facing)
        draw_bear(surf, p, heroes, pos, side, time)
    else:
        frame, bob = mage_frame(p, time)
        px = sprite_px(p["r"])
        reveal = p.get("reveal", 0) / REVEAL_TIME if p.get("reveal", 0) > 0 else 0.0
        if reveal > 0:                            # проявляется после невидимости: из марева и искр
            img = mage_image(p, heroes, frame, p["hit_flash"] > 0)
            fx_mage.haze_blit(surf, img, (pos[0], pos[1] - bob * px), 255 * (1 - reveal),
                                time, float(fx.params("invisible").get("haze", 2.5)) * reveal)
            fx_mage.invis_sparks(surf, pos, p["r"], 1 - reveal, rising=False)
        else:
            name = HERO_SPRITE[heroes[pid]]
            if dir_count(name):                    # модель из 3D: кадр по направлению прицела, без зеркала
                dframe = walk_dir_frame(name, p)
                if p.get("moving") and f"{dframe}_walk1" in frame_names(name):    # шаг — два кадра по очереди
                    dframe = f"{dframe}_walk{int(time * DIR_WALK_FPS) % 2 + 1}"
                draw_unit(surf, name, (pos[0], pos[1] - bob * px), p["r"], 1,
                          white=p["hit_flash"] > 0, frame=dframe, edge=True)
            else:
                draw_unit(surf, name, (pos[0], pos[1] - bob * px), p["r"], facing,
                          white=p["hit_flash"] > 0, frame=stage_frame(name, frame, p.get("grow", 0) + 1), edge=True)
        if p["melee_flash"] > 0:                   # меч (у героя со своим ударом — только его кадры)
            name = HERO_SPRITE[heroes[pid]]
            k = 1 - p["melee_flash"] / MELEE_FLASH
            if own_sheet(name):               # свой лист героя: бьёт оружием — дуга и вспышка (у своих кадров удара — тоже)
                fx_mage.draw_bash(surf, pos, p["r"], facing, aim, k)
            else:
                fx_mage.draw_sword(surf, pos, p["r"], facing, aim, k)
        else:
            shot = p.get("shot", 0) / SHOT_FLASH
            if "rapid" in p["effects"]:            # скорострельность: раскалённый ствол, огненные дуги
                fx_mage.draw_rapid(surf, (pos[0], pos[1] - bob * px), p["r"], facing,
                                   since_start("rapid", p["effects"]["rapid"]), time, shot)
            if shot > 0:                           # вспышка из ствола
                fx_mage.draw_muzzle(surf, pos, p["r"], facing, shot,
                                    aim if not bear and dir_count(HERO_SPRITE[heroes[pid]]) else None)
    if p.get("burn"):                             # горит на чужой земле — стихией хозяина земли
        fx_bullets.draw_burn(surf, pos, p["r"], p["burn"], time)
    if "icewalk" in p["effects"]:                 # «Ледяная тропа»: снежинки у ног
        fx_spells.snow_at_feet(surf, pos, p["r"], time)
    draw_effects(surf, p, time)
    fx_light.draw_zap(surf, p, time)               # «Статика» соперника: выстрелил — дёрнуло током
    if heal_k is not None:                         # …а плюсы и искры — поверх
        fx_mage.draw_heal_front(surf, pos, p["r"], heal_k, time)
    if clean_k is not None:                        # …волна, слетающие хлопья, кольцо — поверх
        fx_mage.draw_cleanse_front(surf, pos, p["r"], clean_k, time)
    charge = p.get("charge_fx", 0)
    if charge > 0:                                 # старт: посох зарядился — вспышка на навершии
        fx_mage.draw_charge(surf, pos, p["r"], 1 - charge / CHARGE_FX, time, facing)
    if "cloning" in p["effects"]:                 # двойники появляются — магический шум и на маге
        fx_mage.draw_clone_noise(surf, pos, p["r"], max(0.0, 1 - p["effects"]["cloning"] / DURATION["cloning"]), time, 7)
    draw_hp(surf, p, side_color(heroes, pid), font,
            scale=float(fx.params("bear").get("scale", 1.1)) if bear else 1.0)
    cast = p.get("cast")
    if cast:                                       # кастует — полоска под жизнями
        scale = float(fx.params("bear").get("scale", 1.1)) if bear else 1.0
        top = fx_mage.hp_bar_top(p["y"], p["r"] * scale) + int(fx.params("hpbar").get("height", 10)) + 4
        fx_mage.draw_cast_bar(surf, p["x"], top, cast["p"], side_color(heroes, pid), cast["fired"])


def mage_image(p, heroes, frame="idle", white=False):
    """Спрайт мага нужного размера и стороны (для марева невидимости)."""
    aim = p.get("aim")
    facing = DIR[p["id"]] if aim is None else (1 if math.cos(aim) >= 0 else -1)
    size = max(8, round(p["r"] * 2 * SPRITE_TO_HITBOX))
    return sprite(HERO_SPRITE[heroes[p["id"]]], size, facing < 0, white, 255, frame)


def body_image(u, heroes, who, time=0.0):
    """Картинка тела (мага или медведя) и где её центр — для марева невидимости. who — чей герой."""
    pos = _pos(u)
    aim = u.get("aim")
    facing = DIR[who] if aim is None else (1 if math.cos(aim) >= 0 else -1)
    if "bear" in u.get("effects", {}):          # невидимый медведь — тоже медведь
        scale = bear_scale(heroes[who])
        r = u["r"] * scale
        size = max(8, round(r * 2 * SPRITE_TO_HITBOX))
        img = sprite(f"bear_{heroes[who]}", size, facing < 0, False, 255, bear_frame(u, time, f"bear_{heroes[who]}"))
        return img, (pos[0], pos[1] - u["r"] * (scale - 1) * 0.4)
    size = max(8, round(u["r"] * 2 * SPRITE_TO_HITBOX))
    return sprite(HERO_SPRITE[heroes[who]], size, facing < 0, False, 255, mage_frame(u, time)[0]), pos


def draw_invisible(surf, p, heroes, time=0.0, sees=True, who=None):
    """Невидимка (маг, медведь или двойник). Первые мгновения его видят все: растворяется в мареве, искры
    летят вверх, кольцо света сжимается. Потом себе и за одним компьютером — дрожащий полупрозрачный
    силуэт; сопернику — ничего. who — чей герой (у двойника — хозяин)."""
    who = who or p["id"]
    P = fx.params("invisible")
    pos = _pos(p)
    r = p["r"]
    T = float(P.get("vanish_time", 0.6))
    since = since_start("invisible", p["effects"]["invisible"])
    ghost = float(P.get("ghost_alpha", 105))
    haze = float(P.get("haze", 2.5))
    img, center = body_image(p, heroes, who, time)
    if 0 <= since < T:                            # исчезает
        k = since / T
        alpha = 255 - (255 - (ghost if sees else 0)) * k
        fx_mage.haze_blit(surf, img, center, alpha, time, haze * k)
        fx_mage.invis_ring(surf, pos, r, k)
        fx_mage.invis_sparks(surf, pos, r, k, rising=True)
        return
    if not sees:
        return
    fx_mage.haze_blit(surf, img, center, ghost + 20 * math.sin(time * 5), time, haze)
    pygame.draw.circle(surf, side_color(heroes, who), pos, int(r) + 4, 1)


def draw_clone(surf, c, heroes, owner_p=None, font=None, time=0.0, viewer=None):
    """Двойник — как настоящий маг: тот же рисунок и анимация, полоска жизней хозяина.
    За одним компьютером и сопернику все одинаковые; хозяину по сети свои двойники — полупрозрачные."""
    owner = c["owner"]
    sees = viewer is None or viewer == owner
    if hidden_now(c):                             # невидимость/туман хозяина — и на двойниках
        if invisible_now(c):
            draw_invisible(surf, c, heroes, time, sees, who=owner)
            return
        if not sees:
            return
    aim = c.get("aim", 0.0 if DIR[owner] > 0 else math.pi)
    facing = 1 if math.cos(aim) >= 0 else -1
    pos = _pos(c)
    frame, bob = mage_frame(c, time)
    px = sprite_px(c["r"])
    mine = viewer is not None and viewer == owner
    alpha = int(fx.params("clones").get("own_clone_alpha", 110)) if mine else 255
    reveal = c.get("reveal", 0) / REVEAL_TIME if c.get("reveal", 0) > 0 else 0.0
    if reveal > 0:                                # проявляется после невидимости
        img = sprite(HERO_SPRITE[heroes[owner]], max(8, round(c["r"] * 2 * SPRITE_TO_HITBOX)), facing < 0,
                     c.get("hit_flash", 0) > 0, 255, frame)
        fx_mage.haze_blit(surf, img, (pos[0], pos[1] - bob * px), alpha * (1 - reveal), time,
                          float(fx.params("invisible").get("haze", 2.5)) * reveal)
        fx_mage.invis_sparks(surf, pos, c["r"], 1 - reveal, rising=False)
    else:
        draw_unit(surf, HERO_SPRITE[heroes[owner]], (pos[0], pos[1] - bob * px), c["r"], facing,
                  white=c.get("hit_flash", 0) > 0, alpha=alpha, frame=frame)
    shot = c.get("shot", 0) / SHOT_FLASH
    if "rapid" in c["effects"]:
        fx_mage.draw_rapid(surf, (pos[0], pos[1] - bob * px), c["r"], facing,
                           since_start("rapid", c["effects"]["rapid"]), time, shot)
    if shot > 0:
        fx_mage.draw_muzzle(surf, pos, c["r"], facing, shot)
    draw_effects(surf, c, time)
    if owner_p is not None:
        draw_hp(surf, c, side_color(heroes, owner), font, owner_p["hp"], owner_p.get("max_hp") or 10,
                owner_p.get("shield_hits", 0))
    draw_heal_on(surf, pos, c, time)              # двойника вылечили
    since = CLONE_TIME - c.get("life", CLONE_TIME)
    T = DURATION["cloning"]
    if 0 <= since < T:                            # магический шум — появились
        fx_mage.draw_clone_noise(surf, pos, c["r"], since / T, time, int(c.get("id") or 0))


def draw_bullet(surf, b, heroes, time=0.0):
    """Пуля в стихии героя-хозяина (огненный шар, ледяной осколок, лист, сгусток тьмы, звезда)."""
    angle = b.get("a", 0.0 if DIR[b["owner"]] > 0 else math.pi)
    if b.get("drop"):                             # капля «Брызг»
        fx_water.draw_drop(surf, b["x"], b["y"], angle)
        return
    fx_bullets.draw_bullet(surf, b["x"], b["y"], angle, heroes[b["owner"]], time, int(b.get("id") or 0), BULLET_R)


def draw_artifact(surf, a, font=None):
    """Артефакт на земле и рядом — сколько секунд он ещё пролежит (последние 3 с — мигает и краснеет)."""
    life = a.get("life")
    if life is not None and life < 3 and int(life * 6) % 2 == 0:
        return
    pos = _pos(a)
    draw_icon(surf, a["kind"], pos, ARTIFACT_R)
    if font is not None and life is not None:
        draw_timer(surf, font, life, (pos[0] + ARTIFACT_R + 3, pos[1] + ARTIFACT_R - 4))


def draw_timer(surf, font, life, midleft):
    """Сколько секунд ещё лежит (артефакт, пачка патронов): число на тёмной плашке, последние 5 с — красное."""
    color = (255, 120, 100) if life < 5 else (235, 235, 240)
    txt = font.render(str(max(1, math.ceil(life))), True, color)
    box = txt.get_rect(midleft=midleft).inflate(4, 0)
    pygame.draw.rect(surf, (16, 12, 20), box, border_radius=3)
    surf.blit(txt, txt.get_rect(center=box.center))


def draw_money(surf, m, font=None):
    """Денежная награда на земле: монета, сумма и таймер жизни."""
    life = m.get("life")
    if life is not None and life < 3 and int(life * 6) % 2 == 0:
        return
    pos = _pos(m)
    draw_coin(surf, pos, MONEY_RADIUS)
    if font is not None:
        txt = font.render(str(m.get("amount", 0)), True, MONEY_COLOR)
        surf.blit(txt, txt.get_rect(midtop=(pos[0], pos[1] + MONEY_RADIUS + 1)))
        if life is not None:
            draw_timer(surf, font, life, (pos[0] + MONEY_RADIUS + 3, pos[1] + MONEY_RADIUS - 4))


MANA_PACK_COLOR = (130, 190, 255)


def draw_ammo_pack(surf, a, font):
    """Пачка на земле: патроны (значок «charges») или мана (значок «mana»), под ней — сколько. У пачек точек
    снабжения таймера нет (лежат, пока не подберут)."""
    if a["life"] < 2 and int(a["life"] * 8) % 2 == 0:
        return
    r = ARTIFACT_R
    pos = _pos(a)
    mana = a.get("kind") == "mana"
    if mana:
        draw_icon(surf, "mana", pos, r * 1.3)
    else:
        draw_ammo_icon(surf, pos, r * 1.3)
    txt = font.render(str(a.get("n", AMMO_PACK)), True, MANA_PACK_COLOR if mana else AMMO_COLOR)
    surf.blit(txt, txt.get_rect(midtop=(pos[0], pos[1] + r * 1.3 - 4)))
    if a["life"] < 900:
        draw_timer(surf, font, a["life"], (pos[0] + r + 3, pos[1] + r - 8))


def draw_supply(surf, s, now):
    """Точка снабжения на земле: просто кольцо (что появится — не видно); за SUPPLY_WARN с до пачки — пульсирует.
    Точка у фонтана — только перед пачкой."""
    import math
    from .config import SUPPLY_WARN
    if s.get("ready"):
        return                                     # пачка лежит — её рисует draw_ammo_pack
    soon = s.get("left", 99) <= SUPPLY_WARN
    if s.get("team") and not soon:
        return
    r = int(ARTIFACT_R * 1.7)
    pos = _pos(s)
    mark = pygame.Surface((2 * r + 8, 2 * r + 8), pygame.SRCALPHA)
    c = (r + 4, r + 4)
    if soon:
        pulse = 0.5 + 0.5 * math.sin(now * 10)
        pygame.draw.circle(mark, (255, 255, 255, int(30 + 50 * pulse)), c, int(r * (0.85 + 0.15 * pulse)))
        pygame.draw.circle(mark, (255, 255, 255, int(150 + 100 * pulse)), c, r, 3)
    else:
        pygame.draw.circle(mark, (255, 255, 255, 25), c, r)
        pygame.draw.circle(mark, (255, 255, 255, 90), c, r, 2)
    surf.blit(mark, (pos[0] - r - 4, pos[1] - r - 4))


def draw_mob_attack(surf, m, font):
    """Замах (красный «!» и красный ореол, тем сильнее, чем ближе удар) и дуга удара."""
    pos = _pos(m)
    r = m["r"]
    windup = m.get("windup", 0)
    if windup > 0:
        k = 1 - windup / MOB_WINDUP
        glow = pygame.Surface((int(r * 4),) * 2, pygame.SRCALPHA)
        c = glow.get_width() // 2
        pygame.draw.circle(glow, (255, 50, 40, int(60 + 150 * k)), (c, c), int(r + 4 + 6 * k), 4)
        surf.blit(glow, glow.get_rect(center=pos))
        if font:
            mark = font.render("!", True, (255, 70, 60))
            surf.blit(mark, mark.get_rect(midbottom=(pos[0] + int(r) + 6, pos[1] - int(r))))
    if m.get("swing", 0) > 0:
        d = m.get("swing_dir", 0)
        rad = r + 22
        rect = pygame.Rect(0, 0, 2 * rad, 2 * rad)
        rect.center = pos
        start, stop = -d - 0.9, -d + 0.9          # pygame считает углы с осью Y вверх
        color = (255, 80, 50) if m.get("swing_hit") else (150, 150, 160)   # попал — красная, мимо — серая
        pygame.draw.arc(surf, (16, 12, 20), rect.inflate(6, 6), start, stop, 9)
        pygame.draw.arc(surf, color, rect, start, stop, 6)
        pygame.draw.arc(surf, (255, 255, 255), rect.inflate(-4, -4), start + 0.25, stop - 0.25, 2)


def draw_heal_on(surf, pos, u, time):
    """Лечение на союзнике (зомби, двойник): сияние и плюсы, как у мага."""
    heal = u.get("heal_fx", 0)
    if heal > 0:
        k = 1 - heal / HEAL_FX
        fx_mage.draw_heal_back(surf, pos, u["r"], k)
        fx_mage.draw_heal_front(surf, pos, u["r"], k, time)


def mob_sprite(m):
    """Спрайт моба: свой лист уровня и типа атаки (mob_<уровень>_<melee|ranged>), если нарисован; иначе — старый."""
    own = f"mob_{m.get('tier', 'weak')}_{'ranged' if m['ranged'] else 'melee'}"
    return own if own_sheet(own) else ("mob_ranged" if m["ranged"] else "mob")


_ROLL = {}                       # моб -> (x, y, путь вбок, путь вверх-вниз, ось) — для катящихся мобов


def roll_frame(m, name, n):
    """Катящийся моб (лист с "roll"): кадр — по пройденному пути (полный оборот на длину окружности), стоит —
    замер. Вбок — кадры walkN (вправо по часовой, влево — обратно, без зеркала); вверх-вниз — rollvN (глаза и пасти
    уезжают вниз при движении вниз). Ось — куда сейчас катится больше."""
    x, y, key = m["x"], m["y"], m.get("id", id(m))
    px, py, hx, vy, axis = _ROLL.get(key, (x, y, 0.0, 0.0, "h"))
    dx, dy = x - px, y - py
    if math.hypot(dx, dy) > 40:                   # телепорт, новая волна — не катить
        dx = dy = 0.0
    hx += dx
    vy += dy
    if abs(dx) > 0.01 or abs(dy) > 0.01:
        axis = "h" if abs(dx) >= abs(dy) else "v"
    _ROLL[key] = (x, y, hx, vy, axis)
    per_frame = 2 * math.pi * max(1.0, m["r"]) / n
    if axis == "v" and "rollv1" in frame_names(name):
        return f"rollv{int(math.floor(vy / per_frame)) % n + 1}"
    return f"walk{int(math.floor(hx / per_frame)) % n + 1}"


_MOB_DIR = {}                    # моб -> (x, y, когда последний раз сдвинулся, направление 0..3)
MOB_STILL = 0.2                  # не двигался дольше — стоит
MOB_TURN = 1.25                  # смена оси (вбок ↔ вверх-вниз) — только если по новой оси заметно больше


def mob_dir_frame(m, name, time=None):
    """Моб с листом направлений (dir0…dir3: вправо, вниз, влево, вверх): направление и шаг — по тому, как моб сдвинулся
    между кадрами (в снимке скорости моба нет); замах и удар — к цели; стрелок, видящий цель (aim), — лицом к ней,
    даже когда пятится; стоит — последнее направление, кадр dirK."""
    time = pygame.time.get_ticks() / 1000 if time is None else time
    x, y, key = m["x"], m["y"], m.get("id", id(m))
    px, py, moved_at, d = _MOB_DIR.get(key, (x, y, -1.0, 0))
    dx, dy = x - px, y - py
    if math.hypot(dx, dy) > 40:                   # телепорт, новая волна — не шаг
        dx = dy = 0.0
    if math.hypot(dx, dy) > 0.3:
        moved_at = time
        if abs(dx) > abs(dy) * MOB_TURN:
            d = 0 if dx > 0 else 2
        elif abs(dy) > abs(dx) * MOB_TURN:
            d = 1 if dy > 0 else 3
    if (m.get("windup", 0) > 0 or m.get("swing", 0) > 0) and m.get("swing_dir") is not None:
        d = round((math.degrees(m["swing_dir"]) % 360) / 90) % 4
    elif m.get("aim") is not None:
        d = round((math.degrees(m["aim"]) % 360) / 90) % 4
    _MOB_DIR[key] = (x, y, moved_at, d)
    if time - moved_at < MOB_STILL:
        steps = walk_frames(name, f"dir{d}_walk")
        if steps:
            return f"dir{d}_walk{int(time * float(sheet_value(name, 'walk_fps', 10))) % steps + 1}"
    return f"dir{d}"


def mob_frame(m, name):
    """Кадр моба со своим листом: по направлениям (dir0…), катится (roll) или шаг (walkN) — если моб идёт и кадры
    есть; иначе стоит."""
    if own_sheet(name) and dir_count(name) >= 4:
        return mob_dir_frame(m, name)
    walks = walk_frames(name) if own_sheet(name) else 0
    if walks and sheet_flag(name, "roll"):
        return roll_frame(m, name, walks)
    if walks and m.get("moving"):
        return f"walk{int(pygame.time.get_ticks() / 1000 * WALK_FPS) % walks + 1}"
    return "idle"


ZOMBIE_TINT = (140, 235, 120)        # зомби Тьмы — тот же моб, только позеленевший


def draw_mob(surf, m, font=None, heroes=DEFAULT_HERO):
    pos = _pos(m)
    zombie = m.get("zombie")
    name = mob_sprite(m)
    since = ZOMBIE_TIME - m.get("zombie_life", 0) if zombie else 99.0
    T = ZOMBIE_RISE
    if zombie and since < T:                      # превращение в зомби: руны, туман, корчится и зеленеет
        k = max(0.0, since / T)
        fx_spells.zombie_rise(surf, pos, m["r"], k, side_color(heroes, zombie))
        tw = int(float(fx.params("zombie").get("twitch", 2)) * math.sin(since * 40) * (1 - k))
        at = (pos[0] + tw, pos[1])
        draw_unit(surf, name, at, m["r"], m["facing"], white=m["flash"] > 0)
        draw_unit(surf, name, at, m["r"], m["facing"], alpha=int(255 * k), tint=ZOMBIE_TINT)
        fx_spells.zombie_mist(surf, pos, m["r"], k)
    else:
        if zombie:                                # зомби Тьмы: слабое облако и кольцо хозяина
            r = int(m["r"])
            aura = pygame.Surface((4 * r,) * 2, pygame.SRCALPHA)
            c = 2 * r
            pygame.draw.circle(aura, (120, 220, 90, int(fx.params("zombie").get("aura_alpha", 60))), (c, c), r + 8)
            pygame.draw.circle(aura, (*side_color(heroes, zombie), 220), (c, c), r + 8, 3)
            surf.blit(aura, aura.get_rect(center=pos))
        draw_unit(surf, name, pos, m["r"],
                  1 if sheet_flag(name, "roll") or dir_count(name) >= 4 else m["facing"], white=m["flash"] > 0,
                  frame=mob_frame(m, name), tint=ZOMBIE_TINT if zombie else None)
    if m.get("frozen", 0) > 0:                      # «Заморозка» и на мобов — та же ледяная глыба
        fx_spells.draw_freeze(surf, pos, m["r"], since_start("freeze", m["frozen"]), m["frozen"],
                              pygame.time.get_ticks() / 1000)
    if m.get("peace", 0) > 0:                       # «Мир с мобами» успокоил — белый флажок
        fx_mage.draw_peace_flag(surf, pos[0], pos[1] - m["r"], 1 - m["peace"] / PEACE_FX, m["peace"])
    if m.get("swap", 0) > 0 and m.get("swap_by"):  # Тьма перенаправила на соперника
        fx_spells.mobswap(surf, pos, m["r"], 1 - m["swap"] / MOBSWAP_FX, m.get("swap_dir"),
                          side_color(heroes, m["swap_by"]), m["swap"])
    draw_heal_on(surf, pos, m, pygame.time.get_ticks() / 1000)      # зомби вылечили
    color = (side_color(heroes, zombie) if zombie else
             side_color(heroes, m["target"]) if m["target"] else
             MOB_TIER_COLORS.get(m.get("tier"), MOB_IDLE_COLOR))
    fx_mage.draw_hp_bar(surf, pos[0], fx_mage.hp_bar_top(pos[1], m["r"]), m["hp"], m["max_hp"], 0,
                          color, m["flash"] > 0, font)


def draw_mob_shot(surf, s):
    pos = _pos(s)
    pygame.draw.circle(surf, (16, 12, 20), pos, MOB_SHOT_R + 1)
    pygame.draw.circle(surf, SEED_COLOR if s.get("owner") else MOB_SHOT_COLOR, pos, MOB_SHOT_R)
    pygame.draw.circle(surf, (250, 255, 230), pos, MOB_SHOT_R // 2)


def draw_wall(surf, w, heroes, time=0.0):
    """Стена-зеркало: обсидиан с рунами к хозяину, серебряное зеркало от него. Под любым углом: рисуется
    стоячей на своём слое (лицо — вправо) и поворачивается по нормали стены."""
    color = side_color(heroes, w["owner"])
    if w.get("angle") is None:                    # старый снимок — стоячая стена
        fx_spells.draw_mirror(surf, w["x"], w["y1"], w["y2"], w["life"], WALL_TIME, -DIR[w["owner"]],
                              color, time, WALL_W)
        return
    size = int(WALL_H + 80)
    layer = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    fx_spells.draw_mirror(layer, c, c - WALL_H / 2, c + WALL_H / 2, w["life"], WALL_TIME, -1, color, time, WALL_W)
    img = pygame.transform.rotate(layer, -math.degrees(w["angle"]))
    surf.blit(img, img.get_rect(center=(int(w["cx"]), int(w["cy"]))))


def draw_beam(surf, b, heroes, time=0.0):
    """Летящий луч: ломаная (на отскоках) — мерцающее свечение цвета героя, сердцевина, искры."""
    pts = [tuple(p) for p in b["pts"]]
    fx_spells.draw_beam(surf, pts, side_color(heroes, b["owner"]), b.get("age", 1.0), time, BEAM_WIDTH)


def draw_ice(surf, t, heroes, time=0.0):
    """Кусок ледяного следа: льдинка с трещинами; растёт с хрустом, тает к концу жизни."""
    fx_spells.draw_ice_piece(surf, t["x"], t["y"], t["life"], int(t.get("id") or 0), side_color(heroes, t["owner"]),
                       ICE_LIFE, ICE_R)


def draw_trees(surf, t):
    """Стена деревьев — терновник: кривые тёмные колючие кусты; вырастают из земли и вянут."""
    fx_spells.draw_thorns(surf, t, TREE_W, TREE_SPEED, TREE_TIME)


SEED_COLOR = (150, 230, 90)          # семя лесного стража


_TREANT = {}


def treant_img(size, white):
    """Трент (RetroDiffusion, assets/sprites/treant.png) размером size; white — белый силуэт (попадание)."""
    key = (size, white)
    if key not in _TREANT:
        if "base" not in _TREANT:
            try:
                img = pygame.image.load(str(Path(__file__).resolve().parents[1] / "assets" / "sprites" / "treant.png"))
                _TREANT["base"] = img.convert_alpha() if pygame.display.get_surface() is not None else img
            except (pygame.error, FileNotFoundError):
                _TREANT["base"] = None
        base = _TREANT["base"]
        if base is None:
            return None
        img = pygame.transform.scale(base, size)
        if white:
            img = pygame.mask.from_surface(img).to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
        _TREANT[key] = img
    return _TREANT[key]


def draw_sentry(surf, st, heroes, time=0.0):
    """Лесной страж — трент, вросший корнями: кольцо цвета хозяина под корнями, чуть дышит кроной,
    плюнув семенем — дёргается; жизни точками; мигает перед концом."""
    if st["life"] < 1 and int(st["life"] * 8) % 2 == 0:
        return
    x, y = int(st["x"]), int(st["y"])
    r = SENTRY_R
    white = st.get("flash", 0) > 0
    pygame.draw.ellipse(surf, (16, 12, 20), (x - r, y + r // 2, 2 * r, r * 0.7))
    pygame.draw.ellipse(surf, side_color(heroes, st["owner"]), (x - r - 2, y + r // 2 - 2, 2 * r + 4, r * 0.7 + 4), 3)
    spit = st.get("spit", 0) / 0.25                       # 1 — только что плюнул
    h = int(r * 3.0 * (1 + 0.03 * math.sin(time * 2.5 + x) + 0.08 * spit))
    w = int(r * 3.0 * (1 - 0.05 * spit))
    img = treant_img((w, h), white)
    if img is not None:
        surf.blit(img, (x - w // 2, y + int(r * 0.95) - h))
    for i in range(st["hp"]):
        pygame.draw.circle(surf, SEED_COLOR, (x - 8 + i * 8, y - int(r * 2.1) - 6), 3)


def draw_fire_ring(surf, ring, t):
    """Огненный круг: обугленное кольцо и злые рваные языки пламени."""
    fx_spells.draw_fire_ring(surf, ring["x"], ring["y"], FIRE_RING_R, FIRE_RING_HEAT, ring["life"], FIRE_RING_TIME, t)


def draw_column(surf, g, heroes):
    """Колонна арены: каменная статуя на постаменте."""
    pos = _pos(g)
    r = g["r"]
    pygame.draw.ellipse(surf, (16, 12, 20), (pos[0] - r - 4, pos[1] + r * 0.55, 2 * r + 8, r * 0.7))
    pygame.draw.ellipse(surf, (110, 110, 120), (pos[0] - r - 2, pos[1] + r * 0.6, 2 * r + 4, r * 0.55))
    draw_unit(surf, "mob_ranged" if g.get("look") == "ranged" else "mob", pos, r, g["facing"])
    size = int(2 * r + 4)
    stone = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(stone, (150, 150, 160, 170), (size // 2,) * 2, int(r + 1))
    surf.blit(stone, stone.get_rect(center=pos))


STONE = (128, 126, 134)
STONE_DARK = (86, 84, 94)
STONE_LIGHT = (170, 168, 178)


def draw_wall_block(surf, o, heroes):
    """Стенка («Стенки»): каменная кладка поперёк прицела; трещины по мере урона, белая вспышка от удара."""
    a, length, half = o["angle"], o["len"], o["r"]
    if length <= 0:
        return
    cos, sin = math.cos(a), math.sin(a)
    nx, ny = -sin, cos
    x0, y0 = o["x"], o["y"]

    def pt(t, s):
        return (x0 + cos * t + nx * s, y0 + sin * t + ny * s)

    outline = [pt(0, -half), pt(length, -half), pt(length, half), pt(0, half)]
    white = o.get("flash", 0) > 0
    pygame.draw.polygon(surf, (16, 12, 20), [pt(-2, -half - 2), pt(length + 2, -half - 2),
                                              pt(length + 2, half + 2), pt(-2, half + 2)])
    pygame.draw.polygon(surf, (235, 235, 240) if white else STONE, outline)
    brick = max(14.0, half * 1.6)              # кладка: два ряда кирпичей со сдвигом
    for row, (s0, s1) in enumerate(((-half, 0), (0, half))):
        t = -brick / 2 if row else 0.0
        while t < length:
            a0, a1 = max(0.0, t), min(length, t + brick)
            if a1 - a0 > 2:
                shade = STONE_LIGHT if (int(t / brick) + row) % 2 else STONE
                pygame.draw.polygon(surf, (235, 235, 240) if white else shade,
                                    [pt(a0 + 1, s0 + 1), pt(a1 - 1, s0 + 1), pt(a1 - 1, s1 - 1), pt(a0 + 1, s1 - 1)])
            t += brick
    pygame.draw.polygon(surf, STONE_DARK, outline, 2)
    owner = o.get("owner")
    if owner:                                  # чья стенка — тонкая полоса цвета хозяина по верху
        pygame.draw.line(surf, side_color(heroes, owner), pt(2, -half + 1), pt(length - 2, -half + 1), 2)
    hp, top = o.get("hp"), o.get("max_hp")
    if hp is not None and top:                 # трещины: чем меньше прочности, тем больше
        cracks = int(round((1 - hp / top) * 4))
        for k in range(cracks):
            t = length * (k + 1) / (cracks + 1)
            pygame.draw.lines(surf, (40, 36, 44), False,
                              [pt(t - 4, -half + 2), pt(t + 3, -2), pt(t - 2, 3), pt(t + 4, half - 2)], 2)


def draw_obstacle_trees(surf, o, heroes):
    draw_trees(surf, o)


def tree_ground(look, heroes):
    """Земля, на которой растёт дерево: нейтральная полоса или земля героя стороны (look — "blue", "red/2", …)."""
    side = (look or "").split("/")[0]
    if side not in ("blue", "red"):
        return "neutral"
    return HERO_LAND.get(heroes.get(side), ("bg_neutral",))[0].removeprefix("bg_")


def tree_prefix(look):
    return "tree2" if (look or "").endswith("/2") else "tree"


TREE_SEE_THROUGH = 110                # крона над магом или мобом — полупрозрачная (видно, кто под деревом)


def draw_tree(surf, o, heroes, under=()):
    """Дерево: низ ствола — в центре препятствия; от удара вздрагивает. under — тела [(x, y, r)] — если кто-то
    под кроной, она полупрозрачная."""
    x, y = int(o["x"]), int(o["y"])
    ground, prefix = tree_ground(o.get("look"), heroes), tree_prefix(o.get("look"))
    img, base = tree_image(ground, 255, prefix)
    rect = img.get_rect(midtop=(x, y + int(o["r"]) - base))
    if o.get("flash", 0) > 0:
        rect.x += 1 if int(o["flash"] * 60) % 2 else -1
    hidden = any(rect.left < bx + br and bx - br < rect.right and rect.top < by + br and by - br < y
                 for bx, by, br in under)
    if hidden:
        img, _ = tree_image(ground, TREE_SEE_THROUGH, prefix)
    surf.blit(img, rect)


def draw_rock(surf, o, heroes):
    """Камень: низ картинки — чуть ниже центра препятствия (камень стоит на земле)."""
    img, base = tree_image(tree_ground(o.get("look"), heroes), 255, "rock")
    surf.blit(img, img.get_rect(midtop=(int(o["x"]), int(o["y"] + o["r"] * 0.7) - base)))


def draw_stump(surf, s):
    """Пень срубленного дерева (отрастёт)."""
    x, y = int(s["x"]), int(s["y"])
    pygame.draw.ellipse(surf, (20, 16, 14), (x - 9, y - 4, 18, 9))
    pygame.draw.ellipse(surf, (88, 66, 46), (x - 7, y - 5, 14, 7))
    pygame.draw.ellipse(surf, (60, 44, 32), (x - 4, y - 3, 8, 3))


OBSTACLE_DRAW = {"column": draw_column, "trees": draw_obstacle_trees, "wall_block": draw_wall_block,
                 "tree": lambda surf, o, heroes: draw_tree(surf, o, heroes), "rock": draw_rock}


def draw_obstacle(surf, o, heroes):
    """Препятствие — по виду; невидимые (hidden) не рисуются."""
    if o.get("hidden"):
        return
    OBSTACLE_DRAW[o["kind"]](surf, o, heroes)


def draw_shop(surf, shop, heroes):
    """Постройка-магазин на поле: навес в цвет героя (у нейтральных — серый)."""
    hero = shop.get("hero")
    accent = HERO_EDGE[hero][0] if hero else "#6a6a76"
    img = recolored_image("shop_building", (("#983e34", accent),), (SHOP_SPRITE_SIZE, SHOP_SPRITE_SIZE))
    rect = img.get_rect(midbottom=(int(shop["x"]), int(shop["y"] + shop["r"])))
    rect.top = max(rect.top, TOP)             # магазин в верхнем углу — картинка не под панелью
    surf.blit(img, rect)


def draw_fountain(surf, f, heroes, now):
    """Фонтан команды: светлая вода с кольцом в цвет героя и белым крестом лечения (крест — не цветом: видно всем)."""
    import math
    r = int(f["r"])
    accent = HERO_EDGE[f["hero"]][0] if f.get("hero") in HERO_EDGE else "#9aa0b0"
    pool = pygame.Surface((2 * r + 4, 2 * r + 4), pygame.SRCALPHA)
    c = (r + 2, r + 2)
    pulse = 0.5 + 0.5 * math.sin(now * 2.0)
    pygame.draw.circle(pool, (150, 210, 255, 60 + int(30 * pulse)), c, r)
    pygame.draw.circle(pool, pygame.Color(accent), c, r, 3)
    pygame.draw.circle(pool, (235, 245, 255, 140), c, r - 7, 1)
    arm, w = r // 3, max(4, r // 8)
    pygame.draw.rect(pool, (245, 250, 255, 200), (c[0] - w // 2, c[1] - arm, w, 2 * arm))
    pygame.draw.rect(pool, (245, 250, 255, 200), (c[0] - arm, c[1] - w // 2, 2 * arm, w))
    surf.blit(pool, (int(f["x"]) - r - 2, int(f["y"]) - r - 2))


def draw_field(surf, snap, font, viewer=None):
    """Все объекты поля в порядке слоёв: стены, артефакты, пачки, двойники, мобы,
    снаряды, пули, маги. Цвета и маги — по героям сторон."""
    heroes = heroes_of(snap)
    for t in snap.get("ice", []):
        draw_ice(surf, t, heroes, snap.get("time", 0))
    for z in snap.get("zones", []):
        fx_arts.draw_zone(surf, z, side_color(heroes, z["owner"]), snap.get("time", 0))
    for z in snap.get("pulls", []):
        fx_arts.draw_pull(surf, z, side_color(heroes, z["owner"]), snap.get("time", 0))
    for w in snap.get("water", []):
        fx_water.draw_puddle(surf, w, snap.get("time", 0))
    for rk in snap.get("rockets", []):            # куда упадёт ракета — метка на земле (видно заранее)
        fx_rocket.draw_mark(surf, rk, snap.get("time", 0))
    for f in snap.get("fountains", []):
        draw_fountain(surf, f, heroes, snap.get("time", 0))
    for shop in snap.get("shops", []):
        draw_shop(surf, shop, heroes)
    for h in snap.get("holes", []):               # «Чёрная дыра» — на земле, под всеми
        fx_darkkit.draw_hole(surf, h, snap.get("time", 0))
    for w in snap["walls"]:
        draw_wall(surf, w, heroes, snap.get("time", 0))
    for a in snap["artifacts"]:
        draw_artifact(surf, a, font)
    for s in snap.get("supply", []):
        draw_supply(surf, s, snap.get("time", 0))
    for a in snap["ammo_packs"]:
        draw_ammo_pack(surf, a, font)
    for m in snap.get("money", []):
        draw_money(surf, m, font)
    owners = {p["id"]: p for p in snap["players"]}
    for c in snap["clones"]:
        draw_clone(surf, c, heroes, owners.get(c["owner"]), font, snap.get("time", 0), viewer)
    for s in snap.get("stumps", []):
        draw_stump(surf, s)
    for o in snap.get("obstacles", []):
        if o["kind"] != "tree":                  # деревья — поверх магов (кроны), ниже
            draw_obstacle(surf, o, heroes)
    for m in snap["mobs"]:
        draw_mob(surf, m, font, heroes)
    if snap.get("hawk_sel") == "zombies":         # выбранные щелчком зомби — обведены, к курсору пунктир
        for m in snap["mobs"]:
            if m.get("zombie") and m["zombie"] == snap.get("hawk_side"):
                fx_windkit.draw_selected(surf, (m["x"], m["y"]), m["r"] + 6, snap.get("time", 0), snap.get("hawk_cursor"))
    for s in snap["mob_shots"]:
        draw_mob_shot(surf, s)
    for b in snap["bullets"]:
        draw_bullet(surf, b, heroes, snap.get("time", 0))
    for ring in snap.get("rings", []):
        draw_fire_ring(surf, ring, snap.get("time", 0))
    for st in snap.get("sentries", []):
        draw_sentry(surf, st, heroes, snap.get("time", 0))
    for sm in snap.get("summons", []):
        if sm.get("kind") == "hawk":              # ястреб: зона удара, путь, выделение, молния
            fx_windkit.draw_hawk_extras(surf, sm, snap.get("time", 0), sm["id"] == snap.get("hawk_sel"),
                                        snap.get("hawk_cursor"))
            continue
        draw_summon(surf, sm, side_color(heroes, sm["owner"]))
    by_id = {p["id"]: p for p in snap["players"]}
    for p in snap["players"]:
        raising = p.get("effects", {}).get("raising")
        if raising:                               # кольцо оживления — гаснет
            k = max(0.0, min(1.0, raising / 0.6))
            ring = pygame.Surface((2 * ZOMBIE_RADIUS + 8,) * 2, pygame.SRCALPHA)
            c = ZOMBIE_RADIUS + 4
            pygame.draw.circle(ring, (120, 220, 90, int(50 * k)), (c, c), ZOMBIE_RADIUS)
            pygame.draw.circle(ring, (150, 240, 110, int(230 * k)), (c, c), ZOMBIE_RADIUS, 3)
            surf.blit(ring, (int(p["x"]) - c, int(p["y"]) - c))
        steal = p.get("effects", {}).get("quickstep")
        if steal is not None and since_start("quickstep", steal) < 0.8:   # скорость утекает к Земле
            src = foe_of(snap, p)
            if not hidden_now(src) and not hidden_now(p):
                fx_earth.draw_steal_stream(surf, _pos(src), _pos(p), since_start("quickstep", steal) / 0.8,
                                           fx.rgb(fx.params("earth").get("steal"), (130, 220, 120)))
        if p.get("evade_flash", 0) > 0:
            fx_water.draw_evasion(surf, p, 0.45 - p["evade_flash"])
        if p.get("tether"):                       # «Воздушная петля»: якорь, круг, поводок
            fx_windkit.draw_tether(surf, p, side_color(heroes, foe_of(snap, p)["id"]) if foe_of(snap, p) else (200, 230, 255),
                                   snap.get("time", 0))
        if "lassoed" in p.get("effects", {}):
            puller = by_id.get(p.get("lasso_by")) or foe_of(snap, p)
            fx_spells.draw_lasso(surf, p, puller, side_color(heroes, puller["id"]), snap.get("time", 0))
    for c in snap["clones"]:                  # лассо поймало двойника (не угадал) — тянет его
        if "lassoed" in c.get("effects", {}):
            puller = foe_of(snap, by_id.get(c["owner"]) or {"id": c["owner"], "x": c["x"], "y": c["y"]})
            if puller:
                fx_spells.draw_lasso(surf, c, puller, side_color(heroes, puller["id"]), snap.get("time", 0))
    for b in snap.get("beams", []):
        draw_beam(surf, b, heroes, snap.get("time", 0))
    rings = {r["owner"] for r in snap.get("rings", [])}
    for t in snap.get("fire_trail", []):          # горящий след «Огненных крыльев»
        fx_wings.draw_trail(surf, t, snap.get("time", 0))
    for w in snap.get("winds", []):               # «Попутный ветер» — полоса потока
        fx_windkit.draw_wind(surf, w, snap.get("time", 0))
    for f in snap.get("hands", []):               # «Костяные руки»
        fx_darkkit.draw_hands(surf, f, snap.get("time", 0))
    for p in snap["players"]:                     # «Откат»: куда вернётся маг
        if p.get("ghost"):
            fx_darkkit.draw_ghost(surf, p, side_color(heroes, p["id"]), snap.get("time", 0))
    for sw in snap.get("surges", []):             # «Волна» — катящиеся фронты
        fx_water.draw_surge(surf, sw, snap.get("time", 0))
    for sm in snap.get("smokes", []):             # дым — под магами: себя в нём видно; спрятанных врагов в снимке нет
        fx_smoke.draw_smoke(surf, sm, snap.get("time", 0))
    for p in snap["players"]:
        p["grow"] = grow_stage(p, rings)
        foes = [q for q in snap["players"] if q["id"].rstrip("2") != p["id"].rstrip("2") and q.get("dead") is None]
        if foes:                                 # ближайший живой противник — куда смотреть стоя
            f = min(foes, key=lambda q: (q["x"] - p["x"]) ** 2 + (q["y"] - p["y"]) ** 2)
            p["foe_at"] = (f["x"], f["y"])
        if p.get("hidden"):                       # враг в дыму — не виден — не рисуем
            continue
        if p.get("ash", 0) > 0 and p.get("dead") is None:          # «Из пепла»: свечение — за магом
            fx_ash.draw_ward_back(surf, (p["x"], p["y"]), p.get("r", 12), snap.get("time", 0))
        if p.get("ash_rise") is not None:                          # возрождение: взрыв, костёр, крылья — за магом
            fx_ash.draw_rise(surf, (p["x"], p["y"]), p.get("r", 12), p["ash_rise"])
            if p["ash_rise"] < fx_ash.APPEAR:                     # ещё в огне — мага не видно
                continue
        if p.get("wings") is not None and p.get("dead") is None:   # «Огненные крылья»: крылья и шлейф — за магом
            fx_wings.draw_flight(surf, (p["x"], p["y"]), p.get("r", 12), p["wings"], snap.get("time", 0))
        draw_player(surf, p, heroes, viewer, snap.get("time", 0), font)
    under = [(b["x"], b["y"], b.get("r", 12)) for b in list(snap["players"]) + list(snap["mobs"])
             if b.get("dead") is None]
    for o in sorted((o for o in snap.get("obstacles", []) if o["kind"] == "tree"), key=lambda o: o["y"]):
        draw_tree(surf, o, heroes, under)
    draw_cast_fx(surf, snap, heroes, viewer)
    for a in snap.get("acid", []):
        fx_water.draw_acid(surf, a, snap.get("time", 0))
    for b in snap.get("blasts", []):              # взрыв ракеты — огонь по кругу
        fx_rocket.draw_blast(surf, b, snap.get("time", 0))
    for rk in snap.get("rockets", []):            # ракета в полёте — над всеми
        fx_rocket.draw_rocket(surf, rk, snap.get("time", 0))
    cast = float(fx.params("beam").get("cast_time", 0.55))
    for b in snap.get("beams", []):               # каст луча — поверх мага
        owner = by_id.get(b["owner"])
        if owner and b.get("age", 9) < cast and len(b["pts"]) > 1 and not (
                hidden_now(owner) and viewer not in (None, owner["id"])):
            (x0, y0), (x1, y1) = b["pts"][0], b["pts"][1]
            aim = owner.get("aim") if owner.get("aim") is not None else math.atan2(y1 - y0, x1 - x0)
            fx_spells.beam_cast(surf, owner, aim, b["age"] / cast, side_color(heroes, b["owner"]))
    for f in snap.get("hands", []):               # схватившая рука — поверх мага: кости сжимают ноги
        fx_darkkit.draw_grips(surf, f, snap.get("time", 0))
    for m in snap["mobs"]:                # замахи и удары мобов — поверх магов, чтобы были видны
        draw_mob_attack(surf, m, font)
    for d in snap.get("deflects", []):     # «Дубовая кора» отбила заклинание: летит, бьётся о кору, отскакивает
        target = by_id.get(d["to"])
        if target is not None:
            fx_mage.draw_deflect(surf, d["kind"], (d["x"], d["y"]), _pos(target), target["r"], d["age"] / DEFLECT_FX,
                                 snap.get("time", 0))
    for h in snap.get("hits", []):        # попадания пуль — поверх всех
        fx_bullets.draw_hit(surf, h["x"], h["y"], heroes[h["owner"]], h["on"], h["age"])
