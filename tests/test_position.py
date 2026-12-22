"""Оценщик положения: входы (duel/position.py) и сеть (duel/position_net.py)."""
import math
import random
import time

import pytest

np = pytest.importorskip("numpy")      # обучение — с numpy; в CI его нет — тесты пропускаются

from duel import position as P
from duel.config import LAND_BURN_COOLDOWN
from duel.match import STEP, Match
from duel.position_net import PositionNet


def _random_net(names, hidden=(16, 8), seed=0):
    rng = np.random.default_rng(seed)
    dims = [len(names), *hidden, 1]
    layers = [(rng.normal(0, 0.1, (a, b)).astype(np.float32), rng.normal(0, 0.1, b).astype(np.float32))
              for a, b in zip(dims, dims[1:])]
    return PositionNet(names, layers)


def _views(m):
    return P.MageView.of(m, m.blue), P.MageView.of(m, m.red), P.SharedView.of(m)


def test_features_finite_on_random_positions():
    rng = random.Random(3)
    m = Match(seed=4)
    for _ in range(int(40 / STEP)):
        m.step(STEP, {})
    n = len(P.input_names())
    for _ in range(30):
        m.blue.x, m.blue.y = rng.uniform(80, 1100), rng.uniform(120, 680)
        m.blue.ammo = rng.choice([0, 3, 40, 500])
        a, b = P.pair_inputs(*_views(m))
        assert len(a) == len(b) == n
        assert all(math.isfinite(v) for v in a + b)


def test_mirror_start_same_for_both():
    """В начале партии (карта симметрична поворотом) маг и общее глазами синего и красного одинаковы."""
    m = Match(seed=2, heroes={"blue": "fire", "red": "fire"})
    me, foe, s = _views(m)
    assert P.side_feats(me) == pytest.approx(P.side_feats(foe), abs=1e-6)
    assert P.shared_feats(s, "blue") == pytest.approx(P.shared_feats(s, "red"), abs=1e-6)


def test_foe_burn_cooldown_visible():
    m = Match(seed=2)
    before = P.side_feats(P.MageView.of(m, m.red), "foe", True)
    m.red.land_burn_cd = LAND_BURN_COOLDOWN / 2
    after = P.side_feats(P.MageView.of(m, m.red), "foe", True)
    i = after[1].index("foe.burn.cd")
    assert before[0][i] == 0.0 and after[0][i] == pytest.approx(0.5)


def test_view_copy_is_independent():
    m = Match(seed=2)
    v = P.MageView.of(m, m.blue)
    w = v.copy()
    w.ammo, w.effects["x"] = 0, 1.0
    w.inventory.cooldowns["fireball"] = 5.0
    assert v.ammo == m.blue.ammo and "x" not in v.effects and "fireball" not in v.inventory.cooldowns


def test_net_symmetric_and_batched():
    names = P.input_names()
    net = _random_net(names)
    m = Match(seed=5)
    for _ in range(int(20 / STEP)):
        m.step(STEP, {})
    m.blue.hp = m.blue.max_hp / 3
    a, b = P.pair_inputs(*_views(m))
    assert net.win(a, b) + net.win(b, a) == pytest.approx(1.0, abs=1e-5)
    A, B = np.array([a] * 50), np.array([b] * 50)
    t = time.time()
    out = net.win(A, B)
    assert out.shape == (50,) and time.time() - t < 0.05     # пакет вариантов — одним умножением


def test_save_load_same_and_new_input_zero(tmp_path):
    names = P.input_names()
    net = _random_net(names[:-1])                            # обучен без последнего входа
    path = tmp_path / "position-t.json"
    net.save(path)
    again = PositionNet.load(path, names=names)
    x = np.random.default_rng(1).random((3, len(names))).astype(np.float32)
    y = np.random.default_rng(2).random((3, len(names))).astype(np.float32)
    assert again.win(x, y) == pytest.approx(net.win(x[:, :-1], y[:, :-1]), abs=1e-5)


def test_load_rejects_broken(tmp_path):
    names = P.input_names()
    net = _random_net(names)
    net.layers[1] = (net.layers[1][0][:3], net.layers[1][1])  # размеры слоёв не сходятся
    path = tmp_path / "bad.json"
    net.save(path)
    with pytest.raises(ValueError):
        PositionNet.load(path, names=names)


def _hand_net(weights):
    """Оценщик руками: g = сумма весов по входам «я» (+10 внутри ReLU — чтобы остался линейным)."""
    names = P.input_names()
    w1 = np.zeros((len(names), 1), dtype=np.float32)
    for n, w in weights.items():
        w1[names.index(n), 0] = w
    layers = [(w1, np.array([10.0], dtype=np.float32)), (np.ones((1, 1), dtype=np.float32), np.array([-10.0], dtype=np.float32))]
    return PositionNet(names, layers)


def _bot_with(net, seed=6):
    from duel.ai_env import AiBot
    m = Match(seed=seed)
    for _ in range(int(30 / STEP)):
        m.step(STEP, {})
    bot = AiBot(m, "blue", position=None)
    bot.position_net = net
    return m, bot


def test_heal_positive_for_wounded():
    from duel.options import features, options
    m, bot = _bot_with(_hand_net({"me.hp": 3.0}))
    me = m.blue
    me.hp = me.max_hp / 3
    opts, _ = options(bot, me, (m.red.x, m.red.y))
    rows, names = features(bot, me, opts, names=True)
    i = names.index("pos.delta")
    heal = [r[i] for o, r in zip(opts, rows) if o.kind == "heal"]
    assert heal and heal[0] > 0


def test_long_farm_negative_when_foe_gains_faster():
    """Соперник по своему темпу за время фарма набирает больше, чем даёт кемп, — изменение оценки < 0."""
    from duel.options import features, options
    from duel.position import FoeMemory
    m, bot = _bot_with(_hand_net({"me.wealth": 3.0}))
    me = m.blue
    opts, _ = options(bot, me, (m.red.x, m.red.y))
    mem = FoeMemory()
    mem.update(m, me, True)
    mem.seen = [(m.match_time - 60, 0.0, 0.0), (m.match_time, 600.0, 0.0)]   # 10 денег в секунду
    bot.foe_memory = mem
    rows, names = features(bot, me, opts, names=True)
    i = names.index("pos.delta")
    farm = [r[i] for o, r in zip(opts, rows) if o.kind == "farm"]
    assert farm and max(farm) < 0
    mem.seen = [(m.match_time - 60, 0.0, 0.0), (m.match_time, 0.0, 0.0)]     # соперник стоит
    rows, _ = features(bot, me, opts)
    assert max(r[i] for o, r in zip(opts, rows) if o.kind == "farm") > 0


def test_no_evaluator_delta_zero():
    from duel.options import features, options
    m, bot = _bot_with(None)
    opts, _ = options(bot, m.blue, (m.red.x, m.red.y))
    rows, names = features(bot, m.blue, opts, names=True)
    i = names.index("pos.delta")
    assert all(r[i] == 0.0 for r in rows)


def test_training_refuses_without_evaluator(tmp_path, capsys):
    """Награда по оценщику, а файла нет — прогон не стартует и объясняет, как обучить оценщик."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("ai_train", Path(__file__).resolve().parent.parent / "tools" / "ai_train.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with pytest.raises(SystemExit) as e:
        mod.main(["--name", "test-no-position", "--position", str(tmp_path / "nope.json")])
    assert "position_train.py" in str(e.value)
    assert not (mod.RUNS / "test-no-position").exists()


def test_env_reward_position_uses_evaluator():
    from duel.ai_env import Env
    net = _hand_net({"me.hp": 3.0})
    env = Env(seed=3, hero="fire", reward="weights", position=None)
    env.reset()
    env.reward = "position"
    env.bot.position_net = net
    p = env.potential()
    assert 0.0 < p < 1.0


def test_td_targets_mix_outcome_with_next_estimate():
    """TD(λ): последний снимок партии — исход, раньше — смесь оценки следующего и цели следующего; партии не смешиваются."""
    import importlib.util
    import sys
    from pathlib import Path
    pytest.importorskip("torch")
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools"))
    spec = importlib.util.spec_from_file_location("position_train", root / "tools" / "position_train.py")
    pt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pt)
    data = {"game": np.array([1, 1, 1, 2, 2]), "t": np.array([10.0, 0.0, 5.0, 0.0, 5.0]),
            "y": np.array([1, 1, 1, 0, 0])}
    p = np.array([0.9, 0.2, 0.6, 0.5, 0.3], dtype=np.float32)
    out = pt.td_targets(data, p, 0.5)
    assert out[0] == 1.0 and out[4] == 0.0                     # последние снимки — исход
    assert abs(out[2] - (0.5 * 0.9 + 0.5 * 1.0)) < 1e-6        # t=5: смесь p(t=10) и цели t=10
    assert abs(out[1] - (0.5 * 0.6 + 0.5 * out[2])) < 1e-6     # t=0: от t=5
    assert abs(out[3] - (0.5 * 0.3 + 0.5 * 0.0)) < 1e-6        # вторая партия — своя
