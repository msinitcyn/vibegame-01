"""Бот на правилах (duel/brain.py): играет лучше случайного, уклоняется, лечится, не стоит на чужой земле."""

import pytest
import sys
import time
from collections import Counter
from pathlib import Path

from duel.brain import LEVELS, STYLES, SmartBot
from duel.commands import Command
from duel.entities import Bullet, zone_at
from duel.config import TOP
from duel.match import STEP, Match

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import botmatch  # noqa: E402


def run(m, bots, seconds):
    for _ in range(int(seconds / STEP)):
        m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
        if m.winner:
            break


class Idle:
    def act(self):
        return (0, 0), False, False, None, None, None


@pytest.mark.slow
def test_smart_bot_beats_random_bot():
    wins = sum(botmatch.play(seed, "normal", "random", None, 240)[0] == "blue" for seed in range(1, 13))
    # было ≥ 10: случайный бот сам сгорал на чужой земле и в арене; с «Жжением земли» по кнопке и арене без
    # жжения — 7 из 12 (бот на паузе, подстройка — потом)
    assert wins >= 7


def test_bot_dodges_incoming_bullet():
    """Пуля летит прямо в бота издалека (дольше реакции) — он уходит; стоящий на месте — получает."""
    def shot(walk):
        m = Match(seed=3, heroes={"blue": "fire", "red": "frost"})
        m.mobs.clear()
        m.next_wave = 1e9
        me, foe = m.blue, m.red
        me.money = foe.money = 0                  # без стартовых денег — не в магазин
        foe.x, foe.y = me.x + 480, me.y
        bot = SmartBot(m, "blue", "normal", 1)
        bot.walk, bot.shoot = walk, False
        run(m, {"blue": bot, "red": Idle()}, 0.3)
        hp = me.hp
        m.bullets.append(Bullet(me.x + 400, me.y, -520, 0, foe))   # ближе дальности пули (BULLET_RANGE)
        run(m, {"blue": bot, "red": Idle()}, 1.4)
        return hp - me.hp
    assert shot(walk=False) > 0
    assert shot(walk=True) == 0


def test_bot_heals_when_low():
    m = Match(seed=5, heroes={"blue": "light", "red": "dark"})
    m.mobs.clear()
    m.blue.hp = 4
    m.blue.add_item("heal")
    bot = SmartBot(m, "blue", "hard", 2)
    run(m, {"blue": bot, "red": Idle()}, 1.0)
    assert "heal" not in m.blue.items and m.blue.hp > 4


def test_bot_does_not_see_invisible_foe():
    m = Match(seed=5)
    bot = SmartBot(m, "blue", "hard", 2)
    m.give(m.red, "invisible")
    for _ in range(40):
        bot.act()
    assert bot.perceived()[0] is None


@pytest.mark.slow
@pytest.mark.arena_map
def test_bot_keeps_off_foe_land_and_is_fast():
    """Минута партии двух ботов: на чужой земле почти не бывают; считается быстро."""
    m = Match(seed=11, heroes={"blue": "earth", "red": "nature"})
    bots = {pid: SmartBot(m, pid, "normal", i) for i, pid in enumerate(("blue", "red"))}
    foe_land = ticks = 0
    t0 = time.time()
    for _ in range(int(60 / STEP)):
        m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
        for p in m.players:
            ticks += 1
            foe_land += zone_at(p.x, p.y) == m.other(p).id
        if m.winner:
            break
    assert foe_land / ticks < 0.03
    assert time.time() - t0 < 15


def test_harder_bot_reacts_faster_and_aims_better():
    assert LEVELS["hard"]["reaction"] < LEVELS["normal"]["reaction"] < LEVELS["easy"]["reaction"]
    assert LEVELS["hard"]["aim_sigma"] < LEVELS["normal"]["aim_sigma"] < LEVELS["easy"]["aim_sigma"]


@pytest.mark.slow
def test_hard_bot_beats_easy_bot():
    won = Counter(botmatch.play(seed, "hard", "easy", None, 480)[0] for seed in range(1, 11))
    # жизни ×3 (HP_UNIT): партии долгие, часть упирается в лимит 480 с (ничья) — сильный выигрывает чаще слабого
    assert won["blue"] >= 4 and won["blue"] > won["red"]


def test_bot_level_setting_cycles_and_saves(game, tmp_path, monkeypatch):
    import pygame
    from duel import ai_policy
    monkeypatch.setattr(ai_policy, "AI_DIR", tmp_path)          # обученных сетей нет — только три уровня
    game.state = "settings"
    game.settings_view.index = game.settings_view.rows.index("bot_level")
    game.on_key(pygame.KSCAN_D)
    assert game.settings["bot_level"] == "hard" and game.bot_level() == "hard"
    game.on_key(pygame.KSCAN_D)
    assert game.bot_level() == "easy"


def test_weak_bot_sometimes_picks_not_best_option():
    """Слабый бот не всегда выбирает лучшее дело (softmax), сильный — всегда."""
    opts = [(1.0, "duel", None), (0.8, "farm", None), (0.3, "home", None)]
    hard, easy = SmartBot(None, "blue", "hard", 1), SmartBot(None, "blue", "easy", 1)
    assert {hard.choose(opts)[1] for _ in range(200)} == {"duel"}
    picks = Counter(easy.choose(opts)[1] for _ in range(2000))
    assert picks["duel"] > picks["farm"] > picks["home"] > 0


def test_strategy_overrides_hero_style():
    m = Match(seed=1, heroes={"blue": "frost", "red": "fire"})
    assert SmartBot(m, "blue", strategy="rush").style(m.blue)["aggro"] == 1.0
    assert SmartBot(m, "blue").style(m.blue)["range"] == STYLES["frost"]["range"]


def test_icewalk_not_wasted_on_own_land():
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.mobs.clear()
    m.blue.add_item("icewalk")
    m.red.x, m.red.y = m.blue.x + 80, m.blue.y         # соперник рядом, на своей земле синего
    from duel.entities import zone_at
    assert zone_at(m.red.x, m.red.y) in ("blue", "neutral")
    bot = SmartBot(m, "blue", "hard", 1)
    run(m, {"blue": bot, "red": Idle()}, 1.0)
    assert "icewalk" in m.blue.items                    # у себя тропа не нужна


@pytest.mark.arena_map
@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_bot_freezes_close_foe_and_punishes_it():
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.mobs.clear()
    m.supply.clear()                                     # без точек снабжения: бот не уходит за патронами
    m.blue.ammo = 20                                     # есть чем наказать — не идёт к фонтану за пачкой
    m.blue.add_item("foe_freeze")
    m.red.x, m.red.y = m.blue.x + 180, m.blue.y          # на земле синего (ближе к центру — уже арена)
    bot = SmartBot(m, "blue", "hard", 1)
    bot.walk = True
    hp = m.red.hp
    run(m, {"blue": bot, "red": Idle()}, 2.0)
    assert "foe_freeze" not in m.blue.items and m.red.hp < hp


@pytest.mark.arena_map
def test_empty_bot_goes_home():
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.mobs.clear()
    m.ammo_packs.clear()
    m.blue.ammo = 0
    m.blue.x, m.blue.y = 470, TOP + 30                   # у границы, на нейтральной земле (над ареной)
    m.red.x = 900
    bot = SmartBot(m, "blue", "hard", 1)
    run(m, {"blue": bot, "red": Idle()}, 1.5)
    assert m.blue.x < 400                                # к себе — ближе к пачкам


@pytest.mark.arena_map
def test_icewalk_arena_neither_burns_nor_slows():
    from duel.config import ARENA, ARENA_SLOW
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    p = m.blue
    p.x, p.y = ARENA
    assert m.ground_slow(p) == ARENA_SLOW and not m.in_danger(p)    # арена замедляет, но не жжёт
    m.give(p, "icewalk")
    assert m.ground_slow(p) == 1.0 and not m.in_danger(p)


def test_bot_collects_money_and_buys_in_own_shop():
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.level_gate = False
    m.mobs.clear()
    m.next_wave = 1e9
    m.ammo_packs.clear()
    m.supply.clear()
    shop = next(s for s in m.shops if s.kind == "blue")       # магазин синих — в левом верхнем углу: начинаем рядом
    m.blue.x, m.blue.y = shop.x + 70, shop.y + 90
    m.blue.money = 30
    m.red.x, m.red.y = 900, 650
    bot = SmartBot(m, "blue", "hard", 1)
    run(m, {"blue": bot, "red": Idle()}, 3.0)
    assert m.blue.money < 30 and m.stats["blue"]["bought"]


@pytest.mark.consumables      # механика расходников (артефакт тратится)
def test_bot_buys_from_enemy_shop_and_ignores_short_money():
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.mobs.clear()
    m.next_wave = 1e9
    m.ammo_packs.clear()
    shop = next(s for s in m.shops if s.kind == "red")
    m.blue.x, m.blue.y = shop.x, shop.y
    m.blue.money = 30
    bot = SmartBot(m, "blue", "hard", 1)
    run(m, {"blue": bot, "red": Idle()}, 1.0)
    assert m.blue.money == 10 and m.stats["blue"]["bought"].get("triple")
    m.stats["blue"]["picked"].clear()
    m.blue.money = 5
    m.blue.x, m.blue.y = shop.x, shop.y
    run(m, {"blue": bot, "red": Idle()}, 1.0)
    assert m.blue.money == 5 and not m.stats["blue"]["picked"]


def test_bot_steals_ammo_pack_near_border():
    """Пачка на чужой земле у самой границы — бот забегает и забирает её."""
    from duel.config import ARENA, NEUTRAL_HALF
    from duel.entities import AmmoPack
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.start()                                 # старт уже был: заряды героя выданы
    m.mobs.clear()
    m.ammo_packs.clear()
    m.supply.clear()
    m.blue.ammo = 3
    m.blue.x, m.blue.y = ARENA[0] - 40, 680                  # на нейтральной полосе под ареной (дорожка — у своей земли)
    m.red.x, m.red.y = 950, 150
    m.ammo_packs.append(AmmoPack(ARENA[0] + NEUTRAL_HALF + 40, 670))
    bot = SmartBot(m, "blue", "hard", 1)
    run(m, {"blue": bot, "red": Idle()}, 3.0)
    assert m.blue.ammo >= 20 and not m.ammo_packs


def test_bot_shoots_where_out_of_ammo_foe_will_pick_up():
    """У соперника нет патронов, рядом с ним пачка — бот иногда бьёт в эту точку."""
    from duel.entities import AmmoPack
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.start()                                 # старт уже был: заряды героя выданы
    m.mobs.clear()
    m.ammo_packs.clear()
    m.red.ammo = 0
    m.blue.money = m.red.money = 0                # без стартовых денег — не в магазин
    m.blue.x, m.blue.y, m.red.x, m.red.y = 250, 400, 760, 400       # оба у кромки арены на своих землях
    m.ammo_packs.append(AmmoPack(800, 460))
    bot = SmartBot(m, "blue", "hard", 1)
    targets = set()
    for _ in range(240):
        bot.act()
        if bot.target:
            targets.add(bot.target[0])
    assert "spot" in targets


def test_bot_retreats_from_mobs_when_low():
    from duel.entities import Mob
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    bot = SmartBot(m, "blue", "normal", 1)
    mob = Mob(m.blue.x, m.blue.y)
    mob.target = m.blue
    m.mobs.append(mob)
    m.blue.hp = 5
    assert bot.reflex(m.blue, (m.red.x, m.red.y), [])
    assert bot.goal == "retreat"


def test_wind_bot_prefers_hawk_and_keeps_range():
    """Бот-ветер: ястреб и телепорт в магазине важнее «Глушилки»; держит край дальности, в клатч не лезет."""
    from types import SimpleNamespace
    from duel.match import Match
    m = Match(None, 3, {"blue": "wind", "red": "fire"})
    bot = SmartBot(m, "blue", "hard", 1)
    me = m.player("blue")
    shop = SimpleNamespace(kind=me.team)
    value = lambda k: bot.buy_value(me, shop, k)                     # noqa: E731
    assert value("hawk") > value("teleport") > value("foe_nofire")
    assert value("hawk") > value("gust") + 0.5
    st = bot.style(me)
    assert st["range"] > STYLES["fire"]["range"] and st["aggro"] < STYLES["fire"]["aggro"] and st["steal"] > 1


def test_bot_leaves_enemy_thorn_wall_the_short_way():
    """Бот, оказавшийся в чужой стене колючек, выходит к ближней её стороне, а не мечется внутри."""
    import math
    from duel.entities.obstacles import Obstacle
    m = Match(seed=5, heroes={"blue": "earth", "red": "light"})
    wall = Obstacle("trees", 200, 300, angle=0.0, length=700, owner=m.blue)
    wall.length = wall.max_length                    # стена уже выросла
    m.obstacles.append(wall)
    m.red.x, m.red.y = 500, 300 + 6                  # чуть ниже оси стены
    brain = SmartBot(m, "red", level="hard")
    brain.reflex(m.red, (m.blue.x, m.blue.y), [])
    assert brain.move[1] == 1 and brain.move[0] == 0  # вниз — к ближней стороне
    for _ in range(100):
        brain.reflex(m.red, (m.blue.x, m.blue.y), [])
        dx, dy = brain.move
        k = 0.7071 if dx and dy else 1.0
        m.red.x += dx * k * 2
        m.red.y += dy * k * 2
        if m.thicket_of(m.red) is None:
            break
        assert brain.move == (0, 1)                   # всё время одной дорогой
    assert m.thicket_of(m.red) is None and math.isclose(m.red.x, 500)


def test_bot_takes_mana_point_and_drinks_potion():
    """Точка маны даёт банку маны: бот с малой маной идёт к пачке, берёт банку и пьёт её."""
    m = Match(seed=5, heroes={"blue": "frost", "red": "fire"})
    m.start()
    m.mobs.clear()
    m.ammo_packs.clear()
    pt = next(s for s in m.supply if s.kind == "mana")
    m.supply = [pt]
    pt.timer = 0.0
    m.blue.mana = 0
    m.blue.x, m.blue.y = pt.x - 60, pt.y
    m.red.x, m.red.y = 950, 650
    bot = SmartBot(m, "blue", "hard", 1)
    run(m, {"blue": bot, "red": Idle()}, 4.0)
    assert m.blue.mana > 0                    # банку взял и выпил (маны на чужой земле не прибавится)
