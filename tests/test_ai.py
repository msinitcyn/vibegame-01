"""ИИ-бот: входы по именам, варианты, среда, награда за перевес, сеть формата 3, лаборатория, обучение (если есть torch)."""
import json
import math
import random

import pytest

from duel import ai_env
from duel.ai_env import N_ITEMS, AiBot, Env, input_names, potential
from duel.ai_policy import Policy, random_weights
from duel.commands import Command
from duel.config import DECIDE_EVERY, LAND_BURN_COOLDOWN, LAND_BURN_TIME
from duel.match import STEP, Match


def small_net(**kw):
    return random_weights(*input_names(), hidden=(8,), option_hidden=(4,), joint=(4,), **kw)


def test_inputs_have_unique_names_and_bounded_values():
    common, opts = input_names()
    assert len(set(common)) == len(common) and len(set(opts)) == len(opts)
    env = Env(seed=3)
    vals, rows, im = env.reset()
    assert len(vals) == len(common) and rows and all(len(r) == len(opts) for r in rows) and len(im) == N_ITEMS
    assert all(math.isfinite(v) and -3.0 <= v <= 3.0 for v in vals)
    assert im[0]


def test_option_features_finite_on_random_positions():
    from duel.options import features, options
    rng = random.Random(4)
    m = Match(seed=6)
    for _ in range(int(30 / STEP)):
        m.step(STEP, {})
    bot = AiBot(m, "blue")
    for _ in range(100):
        m.blue.x, m.blue.y = rng.uniform(80, 1100), rng.uniform(120, 680)
        opts, _ = options(bot, m.blue, (m.red.x, m.red.y))
        rows, _ = features(bot, m.blue, opts)
        assert opts and all(math.isfinite(v) for r in rows for v in r)


def test_foe_cooldowns_and_burn_in_inputs():
    from duel.ai_features import common
    m = Match(seed=2, heroes={"blue": "fire", "red": "light"})
    m.red.add_item("beam")
    m.red.inventory.set_cooldown("beam", 5.0)
    m.red.land_burn, m.red.land_burn_cd = 0.0, LAND_BURN_COOLDOWN / 2
    m.blue.land_burn = LAND_BURN_TIME / 2
    bot = AiBot(m, "blue")
    vals, names = common(bot, m.blue, (m.red.x, m.red.y), [], names=True)
    got = dict(zip(names, vals))
    assert got["foe.slot0.has"] == 1.0 and got["foe.slot0.cd"] == pytest.approx(0.5)
    assert got["foe.slot0.ready"] == 0.0 and got["foe.slot0.is.beam"] == 1.0
    assert got["foe.burn.cd"] == pytest.approx(0.5) and got["foe.burn.ready"] == 0.0
    assert got["me.burn.on"] == 1.0 and got["me.burn.left"] == pytest.approx(0.5)


def test_hurt_and_healed_sums_to_zero():
    m = Match(seed=1)
    start = potential(m, m.blue, m.red)
    m.blue.hp -= 10
    hurt = potential(m, m.blue, m.red)
    m.blue.hp += 10
    assert hurt < start and (hurt - start) + (potential(m, m.blue, m.red) - hurt) == pytest.approx(0.0)


def test_decisions_every_decide_every():
    m = Match(seed=2)
    picks = []
    bot = AiBot(m, "blue", "normal", 1, policy=lambda c, rows, im: picks.append(m.match_time) or (0, 0))
    for _ in range(int(5.0 / STEP)):
        m.step(STEP, {"blue": Command(*bot.act()), "red": Command()})
    gaps = [b - a for a, b in zip(picks, picks[1:])]
    assert len(picks) >= 8 and min(gaps) >= DECIDE_EVERY - 1e-6 and max(gaps) < DECIDE_EVERY + 0.5


@pytest.mark.slow
def test_env_plays_to_the_end_with_rewards():
    env = Env(seed=5, opponent=("easy", "hero"))
    rng = random.Random(1)
    obs = env.reset()
    done, steps = False, 0
    while not done:
        obs, r, done, result = env.step((rng.randrange(len(obs[1])), 0))
        steps += 1
    assert result in ("win", "loss") and steps > 20


def test_ai_bot_uses_items_it_chose():
    m = Match(seed=2, heroes={"blue": "light", "red": "fire"})
    m.blue.add_item("heal")
    m.blue.hp = 5
    bot = AiBot(m, "blue", "hard", 1, policy=lambda c, rows, im: (0, 1))      # «остаться» и «ячейка 1»
    for _ in range(int(1.0 / STEP)):
        m.step(STEP, {"blue": Command(*bot.act()), "red": Command()})
    assert "heal" not in m.blue.items and bot.decisions > 0


def test_farm_option_walks_to_spot_and_hits_camp():
    from duel.entities import Mob
    m = Match(seed=3)
    m.mobs = []
    x = Mob(m.blue.x + 420, m.blue.y, 5)
    m.add_mob(x) if hasattr(m, "add_mob") else m.mobs.append(x)

    def farm(c, rows, im):
        kinds = [o.kind + "/" + (o.start or "") for o in bot.pending]
        return kinds.index("farm/shoot") if "farm/shoot" in kinds else 0, 0
    bot = AiBot(m, "blue", "hard", 1, policy=farm)
    m.blue.ammo = 30
    for _ in range(int(8.0 / STEP)):
        m.step(STEP, {"blue": Command(*bot.act()), "red": Command()})
        if not x.alive or x.hp < x.max_hp:
            break
    assert bot.option is not None and bot.option.kind == "farm"
    assert not x.alive or x.hp < x.max_hp                      # дошёл до точки и бьёт оттуда


def test_policy_json_roundtrip(tmp_path):
    w = small_net()
    path = tmp_path / "net.json"
    path.write_text(json.dumps(w))
    from duel.ai_policy import file_format, load
    p = load(str(path))
    assert file_format(path) == 3
    names = input_names()
    common, rows = [0.1] * len(names[0]), [[0.0] * len(names[1]), [0.5] * len(names[1])]
    for _ in range(10):
        i, it = p.act(common, rows, [True, False, False, False, False], temperature=1.0)
        assert i in (0, 1) and it == 0
    with pytest.raises(ValueError):
        Policy({**w, "format": 1})


def test_inputs_matched_by_name():
    """Сеть, ученная на другом порядке/наборе входов, читает их по именам: лишний вход игры ей не мешает."""
    common, opts = input_names()
    w = small_net()
    w["inputs"] = list(reversed(common))[:-5] + ["old.removed.input"]     # другой порядок, пропал вход, был лишний
    w["trunk"][0]["w"] = [row[:len(w["inputs"])] for row in w["trunk"][0]["w"]]
    p = Policy(w)
    vals = [0.2] * len(common)
    p.act(vals, [[0.0] * len(opts)], [True] + [False] * 4)


def test_numpy_and_python_agree():
    pytest.importorskip("numpy")
    from duel import ai_policy
    w = small_net(seed=3)
    names = input_names()
    p = Policy(w)
    p.bind(*names)
    rng = random.Random(2)
    common = [rng.uniform(-1, 1) for _ in names[0]]
    rows = [[rng.uniform(-1, 1) for _ in names[1]] for _ in range(3)]
    s_np, it_np = p.scores(common, rows)
    _, cmap, omap = p._bound
    s_py, it_py = p._scores_py(p._take(common, cmap), [p._take(r, omap) for r in rows])
    assert s_np == pytest.approx(s_py, abs=1e-4) and it_np == pytest.approx(it_py, abs=1e-4)
    assert ai_policy.np is not None


@pytest.mark.slow
def test_lab_plays_ai_side(tmp_path):
    from duel import lab
    path = tmp_path / "net.json"
    path.write_text(json.dumps(small_net()))
    rs = lab.main(["report", "--games", "2", "--workers", "1", "--limit", "40", "--blue", f"ai:{path}", "--red", "easy"],
                  say=lambda *a: None, progress=lambda *a: None)
    assert len(rs) == 2


@pytest.mark.slow
def test_training_runs_briefly(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import ai_train
    monkeypatch.setattr(ai_train, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(ai_train, "AI_DIR", tmp_path / "ai")
    ai_train.main(["--name", "t", "--minutes", "0.05", "--workers", "1", "--envs", "2", "--rollout", "8",
                   "--hidden", "16", "--option-hidden", "8", "--joint", "8", "--snapshot", "1", "--imitate", "100",
                   "--eval-minutes", "0", "--reward", "weights"])
    assert (tmp_path / "ai" / "t.json").exists() and (tmp_path / "runs" / "t" / "log.csv").exists()
    Policy(json.loads((tmp_path / "ai" / "t.json").read_text()))


def test_wilson_and_elo():
    import sys
    from pathlib import Path
    pytest.importorskip("torch")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import ai_train
    lo, hi = ai_train.wilson(15, 30)
    assert lo < 0.5 < hi and hi - lo > 0.3                  # 30 партий — разброс большой
    lo2, hi2 = ai_train.wilson(100, 200)
    assert hi2 - lo2 < hi - lo
    assert ai_train.elo(0.5) == pytest.approx(1500)


def test_old_format_falls_back_to_rules(tmp_path, monkeypatch):
    from duel import ai_policy
    from duel.brain import SmartBot
    monkeypatch.setattr(ai_policy, "AI_DIR", tmp_path)
    ai_env._game_policies.clear()
    (tmp_path / "old.json").write_text(json.dumps({"format": 1, "obs": 10, "layers": []}))
    assert "ai:old" not in ai_env.bot_levels()
    bot = ai_env.make_game_bot(None, "red", "ai:old")
    assert type(bot) is SmartBot


def test_ai_bot_listed_when_format_3(tmp_path, monkeypatch):
    from duel import ai_policy
    monkeypatch.setattr(ai_policy, "AI_DIR", tmp_path)
    (tmp_path / "probe.json").write_text(json.dumps({**small_net(), "name": "probe"}))
    assert "ai:probe" in ai_env.bot_levels()


def test_ai_shop_option_reaches_shop_and_buys():
    """ИИ выбрал вариант «магазин» — стоит у магазина и покупает (try_buy наследуется от SmartBot)."""
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    shop = m.shops[0]
    m.blue.x, m.blue.y = shop.x, shop.y
    m.blue.money = 100
    bot = AiBot(m, "blue", "normal", 1, policy=lambda c, rows, im: (0, 0))
    action = bot.act()
    assert action[6]                                   # решил купить — покупку делает шаг партии
    m.step(1 / 60, {"blue": Command(*action)})
    assert m.blue.money < 100 and any(m.blue.items)


def test_weights_report(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import ai_weights
    text = ai_weights.report(small_net(), top=5)
    assert "Признаки варианта" in text and "Общие входы" in text


def test_farm_damage_ranged_hits_from_spot_melee_does_not():
    from duel.entities import Mob
    from duel.options import farm_damage
    m = Match(seed=1)
    me = m.blue
    spot = (me.x, me.y)
    ranged = Mob(me.x + 150, me.y, 30, ranged=True)        # достаёт до точки выстрела
    melee = Mob(me.x + 250, me.y, 30)                       # ближний: маг быстрее — кайтит, не догонит
    assert farm_damage(m, me, [ranged], spot)[0] > 0
    assert farm_damage(m, me, [melee], spot)[0] == 0


@pytest.mark.parametrize("kind", ["close", "hold", "bait", "heal", "ammo", "farm"])
def test_each_option_kind_moves_toward_its_point(kind):
    m = Match(seed=8)
    for _ in range(int(20 / STEP)):
        m.step(STEP, {})
    m.blue.ammo = 0 if kind == "ammo" else 30
    if kind == "heal":
        m.blue.hp = m.blue.max_hp // 2                   # лечиться — только раненому
    m.blue.x, m.blue.y = 400, 300
    chosen = {}

    def pick(c, rows, im):
        same = [i for i, o in enumerate(bot.pending) if o.kind == kind]
        if not same:
            return 0, 0
        if "opt" not in chosen:
            chosen["opt"] = bot.pending[same[0]]
        p = chosen["opt"].point                  # держаться того же варианта (точки пересчитываются от мага)
        return min(same, key=lambda i: math.dist(bot.pending[i].point, p)), 0
    bot = AiBot(m, "blue", "hard", 1, policy=pick)
    bot.act()
    if "opt" not in chosen:
        pytest.skip(f"варианта {kind} в этом положении нет")
    o = chosen["opt"]
    start = math.hypot(o.point[0] - m.blue.x, o.point[1] - m.blue.y)
    for _ in range(int(3.0 / STEP)):
        m.step(STEP, {"blue": Command(*bot.act()), "red": Command()})
    end = math.hypot(o.point[0] - m.blue.x, o.point[1] - m.blue.y)
    assert end < start or end < 60


def test_no_standing_at_base_only_healing():
    """Стоять на базе — не цель: здоровому на базе «стоять» не предлагается; раненому — «лечиться»;
    вне базы «отдохнуть» есть всегда."""
    from duel.options import home_spot, options
    m = Match(seed=6)
    for _ in range(int(20 / STEP)):
        m.step(STEP, {})
    bot = AiBot(m, "blue")
    me = m.blue
    me.x, me.y = home_spot(m, me)
    me.hp, me.mana = me.max_hp, getattr(me, "max_mana", 0)
    kinds = {o.kind for o in options(bot, me, (m.red.x, m.red.y))[0]}
    assert "stay" not in kinds and "heal" not in kinds
    me.hp = me.max_hp // 2
    assert "heal" in {o.kind for o in options(bot, me, (m.red.x, m.red.y))[0]}
    me.x, me.y = 600, 400
    assert "stay" in {o.kind for o in options(bot, me, (m.red.x, m.red.y))[0]}
