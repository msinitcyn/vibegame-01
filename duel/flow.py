"""Жизненный цикл партии: гибель, «Из пепла», выбор героя, новая жизнь и победитель.

`MatchFlow` принадлежит `Match` и вызывается из `Match.step`/`Match.update` в том же месте и порядке,
что прежние блоки: порядок входит в отпечаток правил и в реплеи. Пауза Esc и сетевая пауза — это
клиент и сервер, а не правила, поэтому их здесь нет.

Правила 1×1 (есть ли ещё жизнь и кого можно выбрать) остаются за `LifeProvider`: flow только
спрашивает его. В 2×2 возрождения общие у команды, героя не выбирают — провайдер не участвует.
"""
from .config import (
    ASH_HP_SHARE, ASH_MANA_SHARE,
    DEATH_BONUS,
    DEATH_TIME,
    RESPAWN_TIME,
    SELL_SHARE,
    TOP,
)
from .field import F
from .heroes import stat, stat_of
from .items import item_price, native_cast, ranks_value
from .protocols import LifeProvider as LifeProviderProtocol


class MatchFlow:
    """Смерть, «Из пепла», пауза выбора, новая жизнь и итог — отдельно от симуляции такта."""

    def __init__(self, match, life_provider: LifeProviderProtocol):
        self.match = match
        self.life_provider = life_provider

    # ------------------------------------------------------------------ состояние выбора

    @staticmethod
    def is_picking(p):
        """Маг ждёт выбора героя после гибели."""
        return bool(getattr(p, "picking", False))

    def waiting_players(self):
        """Все, кто сейчас выбирает героя (1×1 — максимум один)."""
        return [p for p in self.match.players if self.is_picking(p)]

    def is_waiting(self):
        """Партия стоит, потому что кто-то выбирает героя (2×2 не выбирает)."""
        return bool(self.waiting_players()) and not self.match.winner

    def pick_candidates(self, p):
        """Кого можно выбрать после гибели: решает провайдер жизней."""
        return list(self.life_provider.options(p, self.match))

    def pick(self, p, hero):
        """Принять выбор героя (если он допустим) и сразу начать новую жизнь.

        Возвращает True, если новая жизнь началась. Недопустимый герой оставляет выбор открытым.
        """
        if hero in self.pick_candidates(p):
            p.next_hero = hero
        if p.next_hero is not None:
            return self.next_life(p)
        return False

    def on_pick(self, commands):
        """Разобрать `Command.pick` всех ожидающих — ровно как прежний блок `Match.step`."""
        for p in self.waiting_players():
            c = commands.get(p.id)
            self.pick(p, getattr(c, "pick", None) if c is not None else None)

    # ------------------------------------------------------------------ такт

    def on_tick(self):
        """Конец такта: гибель, «Из пепла», выбор, новая жизнь и итог в прежнем порядке."""
        m = self.match
        if m.team_lives is not None:
            self.update_teams()
            return
        for p in m.players:                # погиб — звук и вылетающий дух; партия идёт, пока дух улетает
            if p.hp <= 0 and p.dead_at is None:
                p.dead_at = m.match_time
                if getattr(p, "ash_until", 0) > m.match_time:
                    p.ash_until = 0.0
                    p.hp = max(1, int(p.max_hp * getattr(p, "ash_hp_share", ASH_HP_SHARE)))
                    p.mana = max(p.mana, p.max_mana * ASH_MANA_SHARE)   # и с маной — есть чем отбиваться
                    p.dead_at = None
                    p.ash_rise_at = m.match_time      # для анимации возрождения
                    m.give(p, "rebirth")              # секунду в огне: неуязвим, не действует, потом встаёт
                    m.ash_blast(p)                    # ранг V — взрыв вокруг
                    m.emit("ash", p.id)
                    continue
                p.lives -= 1
                m.emit("dead", p.id)
                if self.life_provider.grant(p, m) is not None and not m.winner:  # провайдер дал жизнь
                    self.sell_out(p)
                    p.respawn_at = None
                    p.picking = True
                    p.next_hero = None
                    p.last_killed_hero = p.hero
                    foe = m.other(p)
                    foe.x = foe.start_x
                    foe.y = foe.start_y if foe.start_y is not None else (TOP + F().bottom) / 2
                    m.constrain(foe)
            elif p.dead_at is not None and self.is_picking(p) and p.next_hero is not None:
                self.next_life(p)
        dead = [p for p in m.players if p.dead_at is not None and p.lives <= 0]
        if dead and not m.winner:
            if m.end_at is None:
                m.end_at = m.match_time + DEATH_TIME
            if m.match_time >= m.end_at - 1e-9:      # анимация кончилась — итог
                alive = [p for p in m.players if p.lives > 0]
                m.winner = alive[0] if len(alive) == 1 else self.last_standing(m.players)

    def last_standing(self, players):
        """Ничьих нет: погибли все — побеждает тот, кто погиб позже; в один такт — у кого больше опыта
        (уровень, затем очки); совсем поровну — по жребию партии (зерно — повторы те же)."""
        m = self.match
        key = lambda p: (p.dead_at if p.dead_at is not None else float("inf"), p.level, p.xp)
        best = max(key(p) for p in players)
        top = [p for p in players if key(p) == best]
        return top[0] if len(top) == 1 else m.rng.choice(top)

    # ------------------------------------------------------------------ новая жизнь

    def sell_out(self, p):
        """Гибель с запасом жизней: артефакты (ячейки, очередь) и снаряжение продаются за SELL_SHARE цены,
        плюс DEATH_BONUS; новый герой начинает без них. Деньги остаются у игрока."""
        native = native_cast(p.hero)            # родной каст бесплатный — за него ничего (за поднятые ранги — да)
        ranks = sum(ranks_value(k, r) for k, r in p.inventory.ranks.items())
        kinds = [k for k in p.inventory.sell_all() if k != native]     # компонует и очищает инвентарь
        gain = sum(int((item_price(k) or 0) * SELL_SHARE) for k in kinds) + int(ranks * SELL_SHARE) + DEATH_BONUS
        p.casting = None
        p.inventory.clear_cooldowns()
        p.money += gain
        self.match.emit("sold", p.id, gain)

    def next_life(self, p):
        """Новая жизнь после выбора: выбранный герой, уровень и опыт остаются."""
        m = self.match
        hero = p.next_hero
        if not self.life_provider.accepts(p, hero, m):
            return False
        p.hero = hero
        p.heroes_played.append(p.hero)
        p.picking = False
        p.next_hero = None
        p.max_hp = stat_of(p, "hp") if m.start_hp is None else m.start_hp
        p.max_mana = stat_of(p, "mana")
        p.mana = min(p.mana, p.max_mana)
        m.emit("hero", p.id, p.hero)
        self.respawn(p)
        p.ammo = stat_of(p, "ammo") if m.started else 0
        return True

    def respawn(self, p):
        """Возрождение (1×1 — новая жизнь, 2×2 — после паузы): на своей земле, с полными жизнями,
        без эффектов и лассо."""
        p.x, p.y = p.start_x, p.start_y if p.start_y is not None else (TOP + F().bottom) / 2
        p.x, p.y = self.match.off_mob_land(p.x, p.y)      # своё место съела земля мобов — ближайшее свободное
        p.hp = p.max_hp
        p.dead_at = p.respawn_at = None
        p.bear_saved = None
        p.reset_effects()
        p.lasso_by = None
        p.casting = None
        p.inventory.clear_cooldowns()             # новая жизнь — без каста и кулдаунов
        if self.match.started:
            p.ammo = max(p.ammo, stat(p.hero, "ammo"))
        self.match.emit("respawn", p.id)

    # ------------------------------------------------------------------ 2×2

    def update_teams(self):
        """2×2: погиб — команда теряет возрождение, маг через RESPAWN_TIME появляется на своей земле с полными
        жизнями (артефакты и снаряжение при нём); возрождений нет — выбывает (out). Команда, у которой все
        выбыли, проиграла (обе — ничья), итог — после анимации гибели (DEATH_TIME)."""
        m = self.match
        for p in m.players:
            if p.hp <= 0 and p.dead_at is None:
                p.dead_at = m.match_time
                m.emit("dead", p.id)
                if m.team_lives[p.team] > 0:
                    m.team_lives[p.team] -= 1
                    p.respawn_at = m.match_time + RESPAWN_TIME
                else:
                    p.out = True                  # выбыл: дух улетает, маг больше не играет
                    p.respawn_at = None
            elif p.dead_at is not None and getattr(p, "respawn_at", None) is not None \
                    and m.match_time >= p.respawn_at:
                self.respawn(p)
        if m.winner:
            return
        gone = [t for t in ("blue", "red") if all(getattr(p, "out", False) for p in m.team(t))]
        if gone:
            if m.end_at is None:
                m.end_at = m.match_time + DEATH_TIME
            if m.match_time >= m.end_at - 1e-9:
                if len(gone) == 2:                # выбыли обе команды — выиграла та, чей маг продержался дольше
                    m.winner = self.last_standing(m.players).team
                else:
                    m.winner = "red" if gone[0] == "blue" else "blue"
