"""Сценки мобов: assets/demos/mob_<вид>.json. Подбирает жизни мага, чтобы он погиб под конец."""
import json, sys
sys.path.insert(0, '.')
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
from duel.scene import Scene
from duel.demos import DEMO_ASPECT, DEMO_DIR
from duel.config import HP_UNIT

VIEW = [170, 90, 500, 260]
# Честно: моб стоит спокойно (смертный, без поводка), маг один раз стреляет — злит его, и моб сам добивает мага.
def base(kind, hero, mobs, script, length=7.0, blue=(300, 215)):
    return {"heroes": {"blue": hero, "red": "fire"}, "view": VIEW, "length": length, "mortal_players": True,
            "mortal_mobs": True,
            "setup": {"blue": {"x": blue[0], "y": blue[1]}, "red": {"x": 1100, "y": 300, "offstage": True},
                      "mobs": mobs},
            "script": script}
def poke(*times):
    """Прицел на моба и по выстрелу в моменты times — только разозлить."""
    return [{"t": 0, "do": "aim", "who": "blue", "at": "mob"}] + \
        [{"t": t, "do": "fire", "who": "blue", "at": "mob"} for t in times]
A = lambda x, y, kind: {"x": x, "y": y, "kind": kind, "angry": True}
D = {
  "mob_weak_melee": base("weak_melee", "frost", [A(520, 215, "weak_melee")], poke(0.5)),
  "mob_weak_ranged": base("weak_ranged", "frost", [A(520, 215, "weak_ranged")], poke(0.5), length=6.0),
  "mob_medium_melee": base("medium_melee", "frost", [A(540, 215, "medium_melee")],
        poke(0.5) + [{"t": [1.0, 2.6], "do": "walk_to", "who": "blue", "x": 200, "y": 215}]),
  "mob_medium_ranged": base("medium_ranged", "frost", [A(520, 215, "medium_ranged")], poke(0.5), length=6.0),
  "mob_strong_melee": base("strong_melee", "frost", [A(520, 215, "strong_melee")], poke(0.5)),
  "mob_strong_ranged": base("strong_ranged", "frost", [A(560, 215, "strong_ranged")],
        poke(0.5) + [{"t": [1.2, 3.0], "do": "walk_to", "who": "blue", "x": 300, "y": 215}], blue=(380, 215), length=6.0),
  "mob_roll": base("roll", "frost", [A(540, 185, "roll"), A(550, 245, "roll")],
        poke(0.5) + [{"t": 0.7, "do": "aim", "who": "blue", "at": [550, 245]},
                     {"t": 0.9, "do": "fire", "who": "blue", "at": [550, 245]}]),
  # красный: маг злит его, тот докатывается и взрывается у мага — яд от имени мага накрывает гулей вокруг,
  # и они (злые на мага из-за яда) догрызают его
  "mob_bomb": base("bomb", "frost", [A(540, 215, "bomb"), A(230, 110, "weak_melee"), A(200, 300, "weak_melee"),
                                     A(380, 330, "weak_melee")],
        [{"t": 0, "do": "aim", "who": "blue", "at": [540, 215]}, {"t": 0.5, "do": "fire", "who": "blue", "at": [540, 215]}],
        length=8.0),
}
def death_time(d, hp):
    d = json.loads(json.dumps(d)); d["setup"]["blue"]["hp_lost"] = Scene(d, DEMO_ASPECT).match.blue.max_hp / HP_UNIT - hp
    s = Scene(d, DEMO_ASPECT)
    n = int(round(s.length / 0.0166667)) + 1
    for i in range(int(d["length"] * 60)):
        s.step()
        b = s.match.blue
        if b.dead_at is not None or b.hp <= 0:
            return s.t
    return None
for name, d in D.items():
    best = None
    for hp in range(2, 90):
        t = death_time(d, hp)
        if t is None:
            break
        if t <= d["length"] - 1.0:
            best = (hp, t)
    if best is None:
        print(name, "no death"); continue
    full = Scene(d, DEMO_ASPECT).match.blue.max_hp / HP_UNIT      # маг с обычным максимумом, но ранен с начала
    d["setup"]["blue"]["hp_lost"] = round(full - best[0])
    (DEMO_DIR / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(name, "hp", best[0], "dies at", round(best[1], 2))
