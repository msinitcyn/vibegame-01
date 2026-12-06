"""Лес (примесь Match): по FOREST_TREES деревьев на землю синих, землю красных и нейтральную полосу.

Дерево — препятствие «tree» (duel/entities/obstacles.py, свойства в config.OBSTACLES): ствол держит всех и пули,
рубится пулями, ножом и мобами. Срубленное оставляет пень и через TREE_REGROW отрастает, когда на пне никто не
стоит. Расклад одинаковый каждую партию (FOREST_SEED) и честный: земли зеркальны, нейтральная полоса
симметрична поворотом на 180° вокруг центра арены. Вид дерева — по земле (look: "blue", "red" или "neutral").
"""
import math
import random

from ..config import FOREST_GAP, FOREST_SEED, FOREST_TREES, SHOP_RADIUS, TOP, TREE_REGROW, TREE_TRUNK_R
from ..field import F

EDGE = 18                             # от краёв поля
ARENA_PAD = 40                        # от овала арены
SPAWN_CLEAR = 90                      # от места появления мага
SHOP_CLEAR = SHOP_RADIUS + 40         # от магазинов


def forest_spots(shops, spawns):
    """[(x, y, look)] — места деревьев. shops и spawns — точки (x, y), рядом с которыми не сажать."""
    f = F()
    rng = random.Random(FOREST_SEED)
    cx, cy = f.arena
    top, bottom = TOP + EDGE + 10, f.bottom - EDGE
    nx0 = cx - f.neutral_half
    keep_out = [(x, y, SHOP_CLEAR) for x, y in shops] + [(x, y, SPAWN_CLEAR) for x, y in spawns]
    placed = []

    def ok(x, y):
        if f.oval(x, y, ARENA_PAD) < 1:
            return False
        if any(math.hypot(x - kx, y - ky) < r for kx, ky, r in keep_out):
            return False
        return all(math.hypot(x - px, y - py) >= FOREST_GAP for px, py, _ in placed)

    def plant(x0, x1, mirror, look, partner_look):
        n = 0
        for _ in range(4000):
            if n >= FOREST_TREES:
                return
            x, y = rng.uniform(x0, x1), rng.uniform(top, bottom)
            px, py = mirror(x, y)
            if not (ok(x, y) and ok(px, py)) or math.hypot(x - px, y - py) < FOREST_GAP:
                continue
            placed.append((x, y, look))
            placed.append((px, py, partner_look))
            n += 1

    # земли: дерево синих и его зеркало у красных
    plant(f.left + EDGE, nx0 - 12, lambda x, y: (f.right - (x - f.left), y), "blue", "red")
    # нейтральная полоса: половина деревьев — слева от центра, вторая — их поворот на 180°
    half = FOREST_TREES // 2
    count = [0]

    def plant_neutral():
        for _ in range(4000):
            if count[0] >= half:
                return
            x, y = rng.uniform(nx0 + 10, cx - FOREST_GAP / 2), rng.uniform(top, bottom)
            px, py = 2 * cx - x, 2 * cy - y
            if not (ok(x, y) and ok(px, py)):
                continue
            placed.append((x, y, "neutral"))
            placed.append((px, py, "neutral"))
            count[0] += 1
    plant_neutral()
    return [(round(x), round(y), look) for x, y, look in placed]


class ForestRules:
    def plant_forest(self):
        spawns = [(p.x, p.y) for p in self.players]
        shops = [(s.x, s.y) for s in self.shops]
        for x, y, look in forest_spots(shops, spawns):
            self.add_obstacle("tree", x, y, look=look)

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
                  if getattr(b, "alive", True) and getattr(b, "radius", None)]
        keep = []
        for s in self.stumps:
            s["left"] -= dt
            busy = any(math.hypot(b.x - s["x"], b.y - s["y"]) < b.radius + TREE_TRUNK_R + 2 for b in bodies)
            if s["left"] <= 0 and not busy:
                self.add_obstacle("tree", s["x"], s["y"], look=s["look"])
            else:
                keep.append(s)
        self.stumps = keep
