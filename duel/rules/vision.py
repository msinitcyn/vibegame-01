"""Туман войны: что видит команда. Включается только за одним компьютером против ботов (Match.fog).

Видят маги команды, их двойники, призванные, стражи и прирученные мобы — кругом VISION_R, камни и стены
заслоняют (лучи). Свои пули светят маленьким кругом, «Сигнальная ракета» — большим, сквозь камни.
Выстрел и каст (не удар) выдают стрелявшего врагам: на миг видна область вокруг него. Включённое «Жжение
земли» открывает команде всю её землю. Лежащие патроны светят всем. На земле мобов (арене) тумана нет.
"""
import math

from ..entities import in_arena, zone_at
from ..config import (AMMO_VISION_R, VISION_R, MOB_VISION_R, BULLET_VISION_R, FLARE_R, FLARE_TIME, FLARE_RANGE,
                      REVEAL_R, REVEAL_TIME, VISION_RAYS, TOP)
from ..field import F

REVEAL_EVENTS = ("shot", "cast_start", "cast_fire")


class VisionRules:
    fog = False                           # туман включён (партия против ботов за одним компьютером)

    # ------------------------------------------------------------------ источники

    def team_of(self, pid):
        q = next((q for q in self.players if q.id == pid), None)
        return q.team if q is not None else None

    def vision_sources(self, team):
        """[(x, y, r, заслоняется)] — откуда команда видит."""
        out = []
        for p in self.players:
            if p.team == team and p.dead_at is None and not getattr(p, "out", False):
                out.append((p.x, p.y, VISION_R, True))
        for c in self.clones:
            if c.owner.team == team:
                out.append((c.x, c.y, VISION_R, True))
        for s in self.summons:
            if s.owner.team == team:
                out.append((s.x, s.y, MOB_VISION_R, True))
        for s in self.sentries:
            if s.owner.team == team:
                out.append((s.x, s.y, MOB_VISION_R, True))
        for m in self.mobs:
            if m.alive and m.zombie_of is not None and m.zombie_of.team == team:
                out.append((m.x, m.y, MOB_VISION_R, True))
        for b in self.bullets:
            if getattr(b.owner, "team", None) == team:
                out.append((b.x, b.y, BULLET_VISION_R, False))
        for f in self.flares:
            if f["team"] == team:
                out.append((f["x"], f["y"], FLARE_R, False))
        for a in self.ammo_packs:
            out.append((a.x, a.y, AMMO_VISION_R, False))
        for r in self.reveals:
            if r["team"] == team:
                out.append((r["x"], r["y"], REVEAL_R, False))
        return out

    def land_open(self, team):
        """Своя земля открыта целиком: у команды включено «Жжение земли»."""
        return self.land_burning(team)

    # ------------------------------------------------------------------ проверка точки

    def sees_point(self, team, x, y, sources=None):
        """Видит ли команда точку (x, y)."""
        if not self.fog or team is None or in_arena(x, y):
            return True
        if self.land_open(team) and self.land_owner(zone_at(x, y)) == team:
            return True
        for sx, sy, r, occl in (sources if sources is not None else self.vision_sources(team)):
            if (x - sx) ** 2 + (y - sy) ** 2 > r * r:
                continue
            if not occl or not any(o.opaque and o.crosses(sx, sy, x, y) for o in self.obstacles):
                return True
        return False

    def smoke_hides(self, x, y, team):
        """Точка в дыму, где нет никого из команды team (как кусты: внутри одного облака видят друг друга)."""
        for sm in self.smokes:
            if sm.under(x, y) and not any(q.team == team and q.dead_at is None and sm.under(q.x, q.y)
                                          for q in self.players):
                return True
        return False

    def sees_player(self, team, q, sources=None):
        """Видит ли команда мага q (свои — всегда; невидимка — нет, пока не выдал себя; в дыму — нет)."""
        if q.team == team:
            return True
        if self.smoke_hides(q.x, q.y, team):
            return False
        if "invisible" in q.effects and getattr(q, "exposed", 0) <= 0:
            return False
        return self.sees_point(team, q.x, q.y, sources)

    # ------------------------------------------------------------------ такт

    def age_vision(self, dt):
        """Ракеты гаснут, вспышки от выстрелов тают; выстрелы и касты этого такта выдают стрелявших."""
        for f in self.flares:
            f["life"] -= dt
        self.flares = [f for f in self.flares if f["life"] > 0]
        for r in self.reveals:
            r["life"] -= dt
        self.reveals = [r for r in self.reveals if r["life"] > 0]
        if not self.fog:
            return
        for ev in self.events:
            if ev[0] in REVEAL_EVENTS:
                p = next((q for q in self.players if q.id == ev[1]), None)
                if p is None:
                    continue
                for team in {q.team for q in self.players if q.team != p.team}:
                    self.reveals.append({"x": p.x, "y": p.y, "team": team, "life": REVEAL_TIME})

    def use_flare(self, p, foe):              # «Сигнальная ракета»: открывает область под курсором
        d = FLARE_RANGE if p.reach is None else min(FLARE_RANGE, p.reach)
        x = max(F().left, min(F().right, p.x + math.cos(p.aim) * d))
        y = max(TOP, min(F().bottom, p.y + math.sin(p.aim) * d))
        self.flares.append({"x": x, "y": y, "team": p.team, "life": FLARE_TIME, "total": FLARE_TIME})

    # ------------------------------------------------------------------ для отрисовки

    def vision_shapes(self, team):
        """Что открыто команде — для тумана на экране: {"polys": [[(x, y), …]], "circles": [(x, y, r)],
        "lands": [зоны земли, открытые целиком]}."""
        polys, circles = [], []
        for sx, sy, r, occl in self.vision_sources(team):
            near = [o for o in self.obstacles if o.opaque and o.solid and o.gap(sx, sy) < r] if occl else []
            if not near:
                circles.append((round(sx), round(sy), round(r)))
                continue
            pts = []
            for i in range(VISION_RAYS):
                a = 2 * math.pi * i / VISION_RAYS
                ex, ey = sx + math.cos(a) * r, sy + math.sin(a) * r
                t = 1.0
                for o in near:
                    if o.path_gap(sx, sy, ex, ey, 1.0) < 1.0:
                        hit = _ray_hit(o, sx, sy, ex, ey)
                        if hit is not None and hit < t:
                            t = hit
                pts.append((round(sx + (ex - sx) * t), round(sy + (ey - sy) * t)))
            polys.append(pts)
        lands = []
        if self.land_open(team):
            lands = [z for z in ("blue", "red") if self.land_owner(z) == team]
        return {"polys": polys, "circles": circles, "lands": lands, "arena": True}


def _ray_hit(o, x0, y0, x1, y1):
    """Доля луча до препятствия (луч чуть заходит внутрь — край камня виден) или None."""
    if o.shape == "circle":
        dx, dy = x1 - x0, y1 - y0
        fx, fy = x0 - o.x, y0 - o.y
        a = dx * dx + dy * dy
        b = 2 * (fx * dx + fy * dy)
        c = fx * fx + fy * fy - o.thick * o.thick
        disc = b * b - 4 * a * c
        if disc < 0 or a == 0:
            return None
        t = (-b - math.sqrt(disc)) / (2 * a)
        if t < 0:
            return None if (-b + math.sqrt(disc)) / (2 * a) < 0 else 0.0
        return min(1.0, t + o.thick * 0.6 / math.sqrt(a))
    return o.sweep(x0, y0, x1, y1, 0.0)
