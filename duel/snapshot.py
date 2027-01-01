"""Снимок матча — всё, что нужно экрану, в виде простых данных.

    snap = snapshot(match)

Только числа, строки, bool, None, списки и словари со строковыми ключами: снимок проходит
через JSON без изменений (координаты округлены до 0,1 пикселя, таймеры — до 0,01 секунды).
Цвет, спрайт и направление мага экран выводит из его номера "blue" / "red".
По снимку рисует duel/render.py; по сети снимки будет рассылать сервер.
"""
import math

from . import config, field
from .config import ADVENTURE_CELL, SENTRY_EVERY, TOP
from .config import FOUNTAIN_R, MIRAGE_FADE, MIRAGE_REVEAL, ROCKET_ARC
from .items import cast_spec, is_cast, mana_cost
from .heroes import level_for, stat_of
from .config import XP_LEVELS



def _cd_share(inv, kind):
    """Сколько осталось кулдауна вида в ячейке — доля от полного (0 — готов)."""
    left = inv.cooldown(kind)
    if left <= 0:
        return 0
    full = inv.charge_time(kind) or cast_spec(kind)[2]      # у кастов с зарядами — время возврата заряда (по рангу)
    return _t(min(1.0, left / full)) if full > 0 else 0

def _xy(v):
    return round(float(v), 1)


def _t(v):
    return round(float(v), 2)


def _effects(u):
    return {name: _t(left) for name, left in u.effects.items()}


def _effects_full(u):
    """Полное время действующих эффектов (на сколько наложили в последний раз): {имя: секунды} — полоски на клиенте."""
    full = getattr(u, "effect_full", {})
    return {name: _t(full.get(name, left)) for name, left in u.effects.items()}


def _pid(p):
    return getattr(p, "id", p) if p is not None else None      # маг — его цвет; "draw" — как есть


def _rocket(rk):
    gx, gy = rk.ground()
    return {"id": rk.id, "owner": rk.owner.id, "x": _xy(gx), "y": _xy(gy), "h": _xy(rk.height()),
            "tx": _xy(rk.tx), "ty": _xy(rk.ty), "r": _xy(rk.r), "k": _t(rk.share),
            "vx": _t(rk.tx - rk.x0), "vy": _t(-4 * (1 - 2 * rk.share) * ROCKET_ARC
                                             * math.hypot(rk.tx - rk.x0, rk.ty - rk.y0) + (rk.ty - rk.y0))}


def snapshot(match, team=None):
    """Снимок партии — с геометрией её поля (2×2: горение на чужой земле, арена — по большому полю).
    team — чьими глазами: враги в дыму помечены "hidden" (их пули и двойники в дыму вырезаны), «Мираж»."""
    with field.use(getattr(match, "field", None)):
        snap = _snapshot(match)
        if team is not None and getattr(match, "smokes", None):
            _smoke(match, snap, team)
        if team is not None:
            _mirage(match, snap, team)
        if team is not None and getattr(match, "sight_walls", config.SIGHT_WALLS):
            _sight(match, snap, team)
        return snap


def _trap(m, tr):
    ph, left = tr.phase(m.match_time)
    out = {"id": tr.id, "kind": tr.kind, "x": _xy(tr.x), "y": _xy(tr.y), "phase": ph, "left": _t(left)}
    if tr.x1 is not None:
        out["x1"], out["y1"] = _xy(tr.x1), _xy(tr.y1)
    return out


SIGHT_LISTS = ("mobs", "mob_shots", "bullets", "clones", "summons", "traps")   # что прячется за стеной (земля, камни — видны)


class _Spot:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x, self.y = x, y


def _sight(match, snap, team):
    """Стены заслоняют: враг, моб, чужая пуля видны, только если хоть один живой из команды team видит их
    прямой без непрозрачных препятствий (match.sees). Невидимое сервер не шлёт — подправленный клиент не
    покажет; враг-маг остаётся в списке (полоса сверху), но без места: "hidden", координаты — середина поля."""
    eyes = [q for q in match.players if q.team == team and q.dead_at is None and not getattr(q, "offstage", False)]
    teams = {p.id: p.team for p in match.players}
    snap["sight"] = True

    lv = match.__dict__.get("adventure")
    own = lv.own if lv is not None and eyes and team == match.blue.team else ()   # своя земля — у мага приключения

    def mine(x, y):                       # своя клетка приключения видна целиком (и в темноте, и за стеной)
        return bool(own) and (int(x // ADVENTURE_CELL), int((y - TOP) // ADVENTURE_CELL)) in own

    def in_view(x, y):
        if mine(x, y):
            return True
        spot = _Spot(x, y)
        return any(match.sees(e, spot) for e in eyes)

    dark = getattr(match, "sight_dark", False)

    def seen(x, y):                       # темнота: неосвещённое не видно, хоть и на линии взгляда
        return mine(x, y) or ((not dark or match.lit(x, y, eyes)) and in_view(x, y))

    w, h = match.field.size()
    for p, q in zip(snap["players"], match.players):
        if q.team != team and not p.get("hidden") and not seen(q.x, q.y):
            p["hidden"] = True
            p["ray"] = None
            p["x"], p["y"] = _xy(w / 2), _xy(match.field.top + h / 2)
    for name in SIGHT_LISTS:
        items = snap.get(name)
        if items:
            snap[name] = [b for b in items if teams.get(b.get("owner") or b.get("zombie")) == team
                          or "x" not in b or seen(b["x"], b["y"])]
    if getattr(match, "sight_explore", False):
        snap["explore"] = True
        _remember(match, snap, team, in_view)      # земля мобов и пачки — как раньше: по линии взгляда
        _remember_traps(match, snap, team)


def _remember_traps(match, snap, team):
    """Ловушки, которые команда уже видела, остаются в снимке (без фазы: "phase": None), пока они целы."""
    mem = match.__dict__.setdefault("sight_memory", {}).setdefault(team, {}).setdefault("traps", {})
    now = snap.get("traps")
    if now is None and not mem:
        return
    shown = {t["id"]: t for t in now or []}
    for tid, t in shown.items():
        mem[tid] = dict(t, phase=None, left=None)
    alive = {tr.id for tr in match.traps}
    for tid in [k for k in mem if k not in alive]:
        del mem[tid]
    snap["traps"] = [shown.get(tid, mem[tid]) for tid in sorted(mem)]


BLOB_LOOKS = 8                          # пятно земли мобов замечено: видна середина или одна из стольких точек края


def _remember(match, snap, team, seen):
    """Приключение: земля мобов, пачки патронов и сундуки — какими команда видела их последний раз. Не видел — нет в
    снимке; отошёл — пятно не растёт, пока снова не увидишь; пропало у тебя на глазах — забыто."""
    mem = match.__dict__.setdefault("sight_memory", {}).setdefault(team, {"blobs": {}, "packs": {}})
    ml = snap.get("mobland")
    if ml is not None:
        now = {b[3]: b for b in ml["blobs"]}
        for key, (x, y, r, _) in now.items():
            if seen(x, y) or any(seen(x + 0.9 * r * math.cos(a), y + 0.9 * r * math.sin(a))
                                 for a in (2 * math.pi * i / BLOB_LOOKS for i in range(BLOB_LOOKS))):
                mem["blobs"][key] = list(now[key])
        for key in [k for k in mem["blobs"] if k not in now and seen(*mem["blobs"][k][:2])]:
            del mem["blobs"][key]
        ml["blobs"] = [mem["blobs"][k] for k in sorted(mem["blobs"])]
    now = {a["id"]: a for a in snap.get("ammo_packs", [])}
    for key, a in now.items():
        if seen(a["x"], a["y"]):
            mem["packs"][key] = dict(a)
    for key in [k for k in mem["packs"] if k not in now and seen(mem["packs"][k]["x"], mem["packs"][k]["y"])]:
        del mem["packs"][key]
    snap["ammo_packs"] = [mem["packs"][k] for k in sorted(mem["packs"])]
    chests = mem.setdefault("chests", {})     # сундук — каким видел последний раз (закрыт / открыт)
    for c in snap.get("chests", []):
        if seen(c["x"], c["y"]):
            chests[c["id"]] = dict(c)
    snap["chests"] = [chests[k] for k in sorted(chests)]


def _mirage(match, snap, team):
    """«Мираж»: врагу — маг там, где копия; настоящее место шлём, только пока он проявлен попаданием."""
    for p, q in zip(snap["players"], match.players):
        if q.team == team or "mirage" not in q.effects:
            continue
        p["x"], p["y"] = _xy(q.mirage_x), _xy(q.mirage_y)
        p["mirage"] = None
        if getattr(q, "mirage_twins", False):    # ранг V: вторая копия — отражение первой через горизонталь мага
            p["mirage_twin"] = [_xy(q.mirage_x), _xy(2 * q.y - q.mirage_y)]
        since = match.match_time - getattr(q, "mirage_reveal", -1.0)
        if since < MIRAGE_REVEAL:
            p["mirage_real"] = [_xy(q.x), _xy(q.y), _t(since)]
        fade = match.match_time - getattr(q, "mirage_start", -9.0)
        if fade < MIRAGE_FADE:                   # только что скастовал: настоящий ещё тает на глазах
            p["mirage_fade"] = [_xy(q.x), _xy(q.y), _t(fade / MIRAGE_FADE)]


def _smoke(match, snap, team):
    """Дым (как кусты): враги, их двойники и пули внутри облака, где нет никого из команды team, — не видны.
    Сервер их не шлёт — подправленный клиент ничего не покажет."""
    teams = {p.id: p.team for p in match.players}
    for p, q in zip(snap["players"], match.players):
        if q.team != team and match.smoke_hides(q.x, q.y, team):
            p["hidden"] = True
            sm = next(s for s in match.smokes if s.under(q.x, q.y))
            p["x"], p["y"] = _xy(sm.x), _xy(sm.y)           # точного места не шлём: «где-то в облаке»
    for name in ("bullets", "clones"):
        snap[name] = [b for b in snap.get(name, []) if teams.get(b.get("owner")) == team
                      or not match.smoke_hides(b["x"], b["y"], team)]


def _obstacle(o):
    """Препятствие в снимке. Камни стоят всю партию — запись не пересобирается, пока поля те же (копия:
    снимок могут править)."""
    key = (o.id, o.x, o.y, o.angle, o.start, o.length, o.thick, o.facing, o.life, o.hp, o.flash, o.hidden, o.look, o.owner)
    cached = o.__dict__.get("_snap")
    if cached is None or cached[0] != key:
        cached = o._snap = (key, {
            "id": o.id, "kind": o.kind, "owner": o.owner.id if o.owner else None, "look": o.look,
            "x": _xy(o.x), "y": _xy(o.y), "angle": _t(o.angle), "start": _xy(o.start),
            "len": _xy(o.length), "r": _xy(o.thick), "facing": o.facing,
            "life": None if o.life is None else _t(o.life),
            "hp": None if o.hp is None else _t(o.hp), "max_hp": o.max_hp,
            "flash": _t(o.flash), "hidden": o.hidden})
    return dict(cached[1])


def _snapshot(match):
    m = match
    shop_of = {p.id: m.shop_for(p) for p in m.players}
    inv_of = {p.id: p.inventory.snapshot_data() for p in m.players}
    return {
        "time": _t(m.match_time),
        "wave": m.mob_wave,
        "next_wave": _t(m.next_wave) if math.isfinite(m.next_wave) else None,     # приключение: волн нет
        "mobland": m.mob_land_data(),
        "winner": _pid(m.winner),
        "mode": m.mode, "team_lives": dict(m.team_lives) if m.team_lives else None,
        "field": list(m.field.size()),
        "players": [{
            "id": p.id, "hero": p.hero, "x": _xy(p.x), "y": _xy(p.y), "r": _xy(p.radius), "aim": _t(p.aim),
            "reach": stat_of(p, "melee_range"), "level": p.level, "xp": p.xp,
            "lives": getattr(p, "lives", 1),
            "lives_total": m.lives,
            "heroes_played": list(getattr(p, "heroes_played", [p.hero])),
            "picking": bool(getattr(p, "picking", False)),
            "last_killed": getattr(p, "last_killed_hero", None),
            "pick_options": m.pick_candidates(p) if getattr(p, "picking", False) else [],
            "mirage": [round(getattr(p, "mirage_x", p.x), 1), round(getattr(p, "mirage_y", p.y), 1)]
            if "mirage" in p.effects else None,
            "mirage_twin": [_xy(getattr(p, "mirage_x", p.x)), _xy(2 * p.y - getattr(p, "mirage_y", p.y))]
            if "mirage" in p.effects and getattr(p, "mirage_twins", False) else None,
            "zap": [_t(m.match_time - p.zap_at), _xy(p.zap_from[0]), _xy(p.zap_from[1])]
            if m.match_time - getattr(p, "zap_at", -9.0) < 0.3 else None,
            "tether": [_xy(p.tether[0]), _xy(p.tether[1]), _xy(m.tether_radius(p))]
            if "tethered" in p.effects and getattr(p, "tether", None) else None,
            "stolen": getattr(p, "stolen", None),
            "ghost": [_xy(v) for v in m.past_of(p)[1:3]]
            if "rewind" in p.inventory.kinds() and p.inventory.cooldown("rewind") <= 0 and getattr(p, "past", None)
            else None,
            "stolen_left": _t(max(0.0, getattr(p, "stolen_until", 0.0) - m.match_time)) if getattr(p, "stolen", None) else None,
            "xp_next": XP_LEVELS[level_for(p.xp)] if level_for(p.xp) < len(XP_LEVELS) else None,
            "hp": p.hp, "max_hp": p.max_hp,
            "ammo": p.ammo, "mana": int(p.mana), "max_mana": p.max_mana,
            "item_mana": [mana_cost(k, p.inventory.rank(k)) if is_cast(k) else 0 for k in inv_of[p.id]["items"]],
            "item_sell": [m.sell_price(p, k) for k in inv_of[p.id]["items"]],
            "effects": _effects(p), "effects_full": _effects_full(p), "shield_hits": p.shield_hits,
            "shield_flash": _t(p.shield_flash), "shield_break": _t(p.shield_break), "reveal": _t(p.reveal),
            "exposed": _t(p.exposed),
            "items": inv_of[p.id]["items"],
            "counts": inv_of[p.id]["counts"],
            "charges": inv_of[p.id]["charges"],
            "item_cd": [_cd_share(p.inventory, k) for k in inv_of[p.id]["items"]],   # кулдаун ячейки: доля 0..1
            "fire_fx": None if p.fire_fx is None else {
                "kind": p.fire_fx["kind"], "age": _t(p.fire_fx["t"]), "x": _xy(p.fire_fx["x"]),
                "y": _xy(p.fire_fx["y"]), "item": p.fire_fx["item"]},
            "cast": None if p.casting is None else {
                "kind": p.casting["kind"], "p": _t(p.casting["t"] / p.casting["cast"]), "fired": p.casting["fired"]},
            "queue": list(p.inventory.queue), "gear": list(p.inventory.gear), "money": p.money,
            "potions": [p.inventory.potions.get(k, 0) for k in config.POTIONS],     # банки: лечение, мана
            "ranks": {k: r for k, r in p.inventory.ranks.items() if r > 1},          # ранги кастов выше I
            "hit_flash": _t(p.hit_flash), "melee_flash": _t(p.melee_flash), "heal_fx": _t(p.heal_fx),
            "poison": _t(getattr(p, "poison", 0.0)),
            "venom": _t(getattr(p, "venom", 0.0)), "venom_fx": _t(getattr(p, "venom_fx", 0.0)),
            "charge_fx": _t(getattr(p, "charge_fx", 0.0)),
            "dead": None if p.dead_at is None else _t(m.match_time - p.dead_at),
            "evil_eye": bool(getattr(p, "evil_eye", False)),
            "ash": _t(max(0.0, getattr(p, "ash_until", 0.0) - m.match_time)),
            "ash_rise": _t(m.match_time - p.ash_rise_at) if m.match_time - getattr(p, "ash_rise_at", -99) < 2.0
            else None,
            "cleanse_fx": _t(p.cleanse_fx), "clear_fx": _t(p.clear_fx), "evade_flash": _t(p.evade_flash),
            "gear_fx": _t(p.gear_fx), "gear_fx_kind": p.gear_fx_kind,
            "moving": bool(p.moving or p.moving_x), "mx": p.moving_x, "my": p.moving, "shot": _t(p.shot_flash),
            "ray": [_xy(p.ray[0]), _xy(p.ray[1])] if getattr(p, "ray", None) else None,   # луч Света: конец
            "burn": m.danger(p)[1] if p.dead_at is None else None,   # чья стихия жжёт; погибший (2×2 — лежит) не горит
            "land_burn": _t(p.land_burn), "land_burn_cd": _t(p.land_burn_cd),   # «Жжение земли»: идёт / перезарядка, с
            "wings": _t(p.wings_dir) if getattr(p, "wings_dir", None) is not None
            else None,
            "team": p.team, "lasso_by": _pid(getattr(p, "lasso_by", None)) if "lassoed" in p.effects else None,
            "out": bool(getattr(p, "out", False)),
            "in_shop": bool(shop_of[p.id]),
            "shop": shop_of[p.id].kind if shop_of[p.id] else None,
            "respawn": _t(max(0.0, p.respawn_at - m.match_time)) if getattr(p, "respawn_at", None) else None,
        } for p in m.players],
        "zones": [{"id": z.id, "x": _xy(z.x), "y": _xy(z.y), "r": _xy(z.radius), "left": _t(z.life), "total": _t(z.total),
                   "owner": z.owner.id, "kind": ("holy" if z.follow else "slow" if z.enemy == "slow" else "burn")}
                  for z in m.zones if z.alive],
        "pulls": [{"id": z.id, "x": _xy(z.x), "y": _xy(z.y), "r": _xy(z.radius), "left": _t(z.life), "total": _t(z.total),
                   "owner": z.owner.id, "push": z.push} for z in m.pull_zones if z.alive],
        "bullets": [{"id": b.id, "x": _xy(b.x), "y": _xy(b.y), "owner": b.owner.id,
                     "a": round(math.atan2(b.vy, b.vx), 2), **({"drop": 1} if getattr(b, "drop", False) else {}),
                     **({"pellet": 1} if getattr(b, "pellet", False) else {}),
                     **({"style": b.style} if getattr(b, "style", None) else {}),        # копьё, камень, серп, сгусток
                     **({"hop": list(b.hop_from)} if getattr(b, "hop_from", None) else {})}   # камень прыгнул отсюда
                    for b in m.bullets],
        "deflects": [{"id": i, "kind": k, "x": _xy(x), "y": _xy(y), "to": to.id, "age": _t(age)}
                     for k, x, y, to, age, i in m.deflects],
        "hits": [{"id": i, "x": _xy(u.x if u is not None else x), "y": _xy(u.y if u is not None else y),
                  "owner": o.id, "on": what, "age": _t(age), **({"style": st} if st else {})}
                 for x, y, o, what, age, u, i, *rest in m.hits for st in (rest[0] if rest else None,)],
        "mobs": [{
            "id": x.id, "x": _xy(x.x), "y": _xy(x.y), "r": _xy(x.radius), "hp": x.hp,
            "max_hp": x.max_hp, "ranged": x.ranged, "tier": getattr(x, "tier", "weak"),
            "facing": x.facing, "flash": _t(x.flash), "burning": bool(getattr(x, "burning", False)),
            "roll": bool(getattr(x, "roll", False)), "bomb": bool(getattr(x, "bomb", False)), "poison": _t(getattr(x, "poison", 0.0)), "venom": _t(getattr(x, "venom", 0.0)), "venom_fx": _t(getattr(x, "venom_fx", 0.0)),
            "fuse": _t(max(0.0, getattr(x, "fuse", -1.0)) / config.MOB_BOMB_FUSE) if getattr(x, "fuse", -1.0) >= 0 else 0.0,
            "aim": None if getattr(x, "aim", None) is None else _t(x.aim),
            "windup": _t(x.windup), "swing": _t(x.swing), "swing_dir": _t(x.swing_dir), "swing_hit": x.swing_hit,
            "zombie": _pid(x.zombie_of), "zombie_life": _t(x.zombie_life),
            "zombie_age": _t(getattr(x, "zombie_total", x.zombie_life) - x.zombie_life), "heal_fx": _t(x.heal_fx),
            "swap": _t(x.swap), "swap_by": _pid(x.swap_by), "peace": _t(x.peace),
            **({"zap": [_t(m.match_time - x.zap_at), _xy(x.zap_from[0]), _xy(x.zap_from[1])]}
               if x.zap_from and m.match_time - x.zap_at < 0.3 else {}),
            **({"frozen": _t(x.frozen)} if getattr(x, "frozen", 0) > 0 else {}),
            "swap_dir": None if x.swap_dir is None else round(x.swap_dir, 2),
            "target": _pid(getattr(x.target, "owner", x.target)),     # на двойника — цвет хозяина
            "aggro": _t(min(999.0, max(0.0, x.aggro_t))) if x.target is not None and x.home is not None
            and not x.unleashed else None,                              # сколько ещё злится, с (для радиусов агра)
            "leap": _t(x.leap) if x.leap >= 0 else None,
            "behavior": getattr(x, "behavior", "default"),
            **({"boss": x.boss} if getattr(x, "boss", None) else {}),                # босс: ключ BOSSES
            **({"dash": x.dash[0], "dash_dir": round(math.atan2(x.dash[3], x.dash[2]), 2) if x.dash[0] == "run"
                else (round(math.atan2(x.target.y - x.y, x.target.x - x.x), 2) if x.target is not None else None)}
               if getattr(x, "dash", None) else {}),                                  # рывок: замах / бег и куда
            **({"by_land": True} if x.ring == "camp" and x.slot and x.slot[0] in m.mob_blobs else {}),   # злится,
        } for x in m.mobs],                                                  # когда ступили на землю пачки
        **({"lava": [{"id": lv.id, "x0": _xy(lv.x0), "y0": _xy(lv.y0), "x1": _xy(lv.x1), "y1": _xy(lv.y1),
                      "w": _xy(lv.w)} for lv in m.lava]} if m.lava else {}),        # ручьи лавы (статичны)
        **({"traps": [_trap(m, tr) for tr in m.traps]} if m.traps else {}),      # ловушки: фаза и сколько до конца
        **({"flashes": [[_xy(x), _xy(y), _xy(r), _t(t - m.match_time)] for x, y, r, t in m.flashes]}
           if m.sight_dark and m.flashes else {}),                                 # вспышки света (темнота)
        "mob_shots": [{"id": s.id, "x": _xy(s.x), "y": _xy(s.y), "owner": _pid(s.owner),
                       **({"look": s.look} if getattr(s, "look", None) else {})} for s in m.mob_shots],
        "sentries": [{"id": st.id, "owner": st.owner.id, "x": _xy(st.x), "y": _xy(st.y), "hp": st.hp,
                      "life": _t(st.life), "total": _t(st.total), "flash": _t(st.flash),
                      "spit": _t(max(0.0, st.shot_timer - (SENTRY_EVERY - 0.25))),
                      "since": _t(min(1.0, SENTRY_EVERY - st.shot_timer)), "face": st.face,
                      "armed": st.armed} for st in m.sentries],
        "artifacts": [{"id": a.id, "kind": a.kind, "x": _xy(a.x), "y": _xy(a.y), "life": _t(a.life)}
                      for a in m.artifacts],
        "ammo_packs": [{"id": a.id, "x": _xy(a.x), "y": _xy(a.y), "life": _t(min(a.life, 999.0)),
                        **({"kind": a.kind} if getattr(a, "kind", "ammo") != "ammo" else {}),
                        **({"n": a.amount} if getattr(a, "amount", None) is not None else {})}
                       for a in m.ammo_packs],
        "chests": [{"id": c.id, "x": _xy(c.x), "y": _xy(c.y), "opened": c.opened,
                    **({"loot": c.loot, "n": c.n} if c.opened else {})} for c in getattr(m, "chests", ())],
        "supply": [{"kind": s.kind, "x": _xy(s.x), "y": _xy(s.y), "team": s.team,
                    "ready": s.pack is not None and s.pack.life > 0, "left": _t(max(0.0, s.timer))}
                   for s in getattr(m, "supply", ())],
        "shops": [{"id": s.id, "kind": s.kind, "x": _xy(s.x), "y": _xy(s.y), "r": _xy(s.radius),
                   "hero": m.player(s.kind).hero if s.kind in ("blue", "red") else None,
                   "stock": list(m.shop_stock(s))}
                  for s in m.shops],
        "fountains": [{"team": t, "x": _xy(x), "y": _xy(y), "r": FOUNTAIN_R,
                       "hero": m.player(t).hero if any(p.id == t for p in m.players) else None}
                      for t, (x, y) in m.fountains().items()],
        "walls": [{"id": w.id, "owner": w.owner.id, "x": _xy(w.x), "y1": _xy(w.y1),
                   "y2": _xy(w.y2), "cx": _xy(w.cx), "cy": _xy(w.cy), "angle": round(w.angle, 3),
                   "life": _t(w.life), "total": _t(getattr(w, "total", w.life)), "h": _xy(getattr(w, "h", 0))}
                  for w in m.walls],
        "beams": [{"id": b.id, "owner": b.owner.id, "age": _t(b.age), "pts": [[_xy(x), _xy(y)] for x, y in b.path]}
                  for b in m.beams],
        "ice": [{"id": t.id, "owner": t.owner.id, "x": _xy(t.x), "y": _xy(t.y), "r": _xy(t.r), "life": _t(t.life)}
                for t in m.ice],
        "water": [{"id": w.id, "owner": w.owner.id, "x": _xy(w.x), "y": _xy(w.y), "r": _xy(w.r),
                   "life": _t(w.life), "earth": bool(w.earth)} for w in m.water],
        "rockets": [_rocket(rk) for rk in m.rockets],
        "fire_trail": [{"id": t.id, "owner": t.owner.id, "x": _xy(t.x), "y": _xy(t.y), "r": t.r,
                        "life": _t(t.life)} for t in m.fire_trail],
        "flasks": [{"id": f.id, "owner": f.owner.id, "x0": _xy(f.x0), "y0": _xy(f.y0), "x": _xy(f.x), "y": _xy(f.y),
                    "t": _t(f.t)} for f in m.flasks],
        "holes": [{"id": h.id, "owner": h.owner.id, "x": _xy(h.x), "y": _xy(h.y), "life": _t(h.life), "total": h.total,
                   "r": _xy(h.r)} for h in m.holes],
        "hands": [{"id": f.id, "owner": f.owner.id, "x": _xy(f.x), "y": _xy(f.y), "life": _t(f.life), "total": f.total, "r": _xy(f.r),
                   "hands": [[_xy(h["x"]), _xy(h["y"])] + ([_xy(h["held"].x), _xy(h["held"].y), _t(m.match_time - h.get("since", 0.0))]
                                                     if h["held"] is not None else []) for h in f.hands],
                   "looks": [[h["kind"], h["mirror"]] for h in f.hands],
                   "freed": [_t(m.match_time - h["freed"]) if h["freed"] is not None else -1 for h in f.hands]}
                  for f in m.bone_hands],
        "lanes": [{"id": w.id, "owner": w.owner.id, "x": _xy(w.x), "y": _xy(w.y), "ang": _t(w.ang),
                   "len": _xy(w.length), "w": _xy(w.width), "left": _t(w.life), "total": _t(w.total)}
                  for w in m.lanes],
        "surges": [{"id": s.id, "owner": s.owner.id, "x": _xy(s.x), "y": _xy(s.y), "ang": _t(s.ang)}
                   for s in m.surges if s.delay <= 0],
        "winds": [{"id": w.id, "owner": w.owner.id, "x": _xy(w.x), "y": _xy(w.y), "ang": _t(w.ang),
                   "len": _xy(w.length), "w": _xy(w.width), "life": _t(w.life), "total": w.total} for w in m.winds],
        "smokes": [{"id": sm.id, "owner": sm.owner.id, "x": _xy(sm.x), "y": _xy(sm.y), "r": _xy(sm.r),
                    "life": _t(sm.life), "total": _t(sm.total)} for sm in m.smokes],
        "blasts": [{"id": b.id, "x": _xy(b.x), "y": _xy(b.y), "r": _xy(b.r), "life": _t(b.life),
                    "total": _t(b.total)} for b in m.blasts],
        "acid": [{"id": a.id, "owner": a.owner.id, "x": _xy(a.x), "y": _xy(a.y), "r": _xy(a.r),
                  "life": _t(a.life), "total": _t(a.total)} for a in m.acid],
        "obstacles": [_obstacle(o) for o in m.obstacles],
        "stumps": [{"x": _xy(s["x"]), "y": _xy(s["y"]), "look": s["look"]} for s in m.stumps],
        "rings": [{"id": r.id, "owner": r.owner.id, "x": _xy(r.x), "y": _xy(r.y), "life": _t(r.life),
                   "r": _xy(r.r), "total": _t(r.total)}
                  for r in m.rings],
        "summons": [{"id": s.id, "owner": s.owner.id, "kind": s.kind, "x": _xy(s.x), "y": _xy(s.y),
                     "r": _xy(s.radius), "hp": s.hp, "max_hp": s.max_hp, "life": _t(s.life), "total": _t(s.total),
                     "behavior": s.behavior, "flash": _t(s.flash), "flying": s.flying,
                     "dest": [_xy(s.dest[0]), _xy(s.dest[1])] if s.dest else None,
                     "zap": [_t(s.zap[0])] + [_xy(v) for v in s.zap[1:]] if s.zap and s.zap[0] < 0.35 else None}
                    for s in m.summons],
        "clones": [{"id": c.id, "owner": c.owner.id, "x": _xy(c.x), "y": _xy(c.y), "aim": _t(c.aim),
                    "r": _xy(c.radius), "life": _t(c.life), "age": _t(getattr(c, "total", c.life) - c.life),
                    "hit_flash": _t(c.hit_flash), "heal_fx": _t(c.heal_fx),
                    "effects": _effects(c), "effects_full": _effects_full(c), "shield_hits": c.shield_hits,
                    "moving": bool(c.moving), "shot": _t(c.shot_flash), "melee_flash": 0.0,
                    "shield_flash": _t(c.shield_flash), "shield_break": _t(c.shield_break),
                    "reveal": _t(c.reveal), "exposed": _t(c.exposed)}
                   for c in m.clones],
    }


def player(snap, pid):
    """Маг из снимка по номеру."""
    return next(p for p in snap["players"] if p["id"] == pid)
