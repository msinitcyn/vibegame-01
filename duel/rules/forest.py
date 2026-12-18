"""Лес (примесь Match): деревья и камни по фиксированному раскладу — одинаково каждую партию.

Камни — ROCKS, по клеткам карты. LAYOUT (деревья) — левая половина поля в координатах базового поля 1000×640 (от верха игровой части); правая — её поворот
на 180° вокруг центра арены; на поле точки ставит Field.place (нейтральная полоса раздвинута) (как дороги, duel/roads.py): расклад честный. Препятствия стоят на изгибах дорог
(с внутренней стороны — вдоль дороги поле не простреливается), на бездорожье (их больше) и в арене мобов.
Вид: "tree2" — кривое дерево (RD Core), "tree" — простое, "rock" — камень. Земля дерева — по месту.

Дерево — препятствие «tree»: ствол держит всех и пули, рубится пулями, ножом и мобами; срубленное оставляет пень
и через TREE_REGROW отрастает, когда на пне никто не стоит. Камень — «rock»: не рубится.
"""
import math

from ..config import TREE_REGROW, TREE_TRUNK_R
from ..field import F

TREES_ON = False                      # деревья сейчас убраны — стоят только камни (расклад деревьев сохранён в LAYOUT)
LAYOUT = (
    (40, 478, "tree2"), (207, 311, "tree2"), (575, 70, "tree2"),
    (232, 500, "tree2"), (402, 297, "tree2"), (295, 412, "tree2"),
    (200, 340, "tree2"), (330, 170, "tree2"),
    (105, 322, "tree2"), (84, 92, "tree2"), (60, 190, "tree"),
    (125, 560, "tree2"), (262, 508, "tree2"),
    (250, 40, "tree2"),
)
# Камни — по клеткам карты (клетка, подклетка; config/field.py: LAND_MAP); у красных — поворот
ROCKS = ((2, 5), (9, 4), (16, 5), (23, 2), (30, 1), (30, 5))
BETWEEN = (((2, 5), (9, 4)),)         # камни посередине между двумя местами (у фонтана — не на проходе к нему)
CENTER_CELL = 18                      # ещё четыре камня — на углах общей клетки вокруг магазина


def forest_spots():
    """[(x, y, look, kind)] — места деревьев и камней на текущем поле (look — земля, "/2" — кривое дерево)."""
    f = F()
    cx, cy = f.arena
    out = []
    x0, y0, _, y1 = f.cell_box(CENTER_CELL)
    spots = [(*f.cell_point(n, sub), "rock") for n, sub in ROCKS] + [(x0, y0, "rock"), (x0, y1, "rock")]
    for a, b in BETWEEN:
        (ax, ay), (bx, by) = f.cell_point(*a), f.cell_point(*b)
        spots.append(((ax + bx) / 2, (ay + by) / 2, "rock"))
    if TREES_ON:
        spots += [(*f.place(u, v), sort) for u, v, sort in LAYOUT]
    for x, y, sort in spots:
        for px, py in ((x, y), (2 * cx - x, 2 * cy - y)):
            zone = f.zone_at(px, py)
            corner = f.cell_at(x, y) != f.cell_at(x - 1, y - 1)      # на углу клеток — ничей
            look = zone if zone in ("blue", "red") and not corner else "neutral"
            kind = "rock" if sort == "rock" else "tree"
            out.append((round(px), round(py), look + ("/2" if sort == "tree2" else ""), kind))
    return out


class ForestRules:
    def plant_forest(self):
        for x, y, look, kind in forest_spots():
            self.add_obstacle(kind, x, y, look=look)

    def fell_trees(self):
        """Срубленные деревья (до того, как age_obstacles их уберёт) — в пни."""
        for o in self.obstacles:
            if o.kind == "tree" and not o.alive:
                self.stumps.append({"x": o.x, "y": o.y, "look": o.look, "left": TREE_REGROW})

    def regrow_trees(self, dt):
        """Пни отрастают, когда время вышло и на пне никто не стоит."""
        if not self.stumps:
            return
        bodies = [b for b in list(self.players) + self.mobs + self.clones + self.summons
                  if getattr(b, "alive", True) and getattr(b, "radius", None) and not getattr(b, "flying", False)]
        keep = []
        for s in self.stumps:
            s["left"] -= dt
            busy = any(math.hypot(b.x - s["x"], b.y - s["y"]) < b.radius + TREE_TRUNK_R + 2 for b in bodies)
            if s["left"] <= 0 and not busy:
                self.add_obstacle("tree", s["x"], s["y"], look=s["look"])
            else:
                keep.append(s)
        self.stumps = keep
