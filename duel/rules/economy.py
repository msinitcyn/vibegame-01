"""Экономика: магазины, покупки, деньги, подбор артефактов и патронов.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from ..field import BASE_H, F
from ..config import POTION_STACK, POTIONS
from ..config import (
    CARRY_MAX,
    CAST_RANK_MAX, CAST_SELL_SHARE,
    AMMO_PACK,
    ARTIFACT_R,
    MONEY_DROP,
    GEAR_STACK,
    GEAR_ITEMS,
    TOP,
)
from ..entities import AmmoPack, SupplyPoint
from .. import config as _cfg
from ..items import INSTANT_ITEMS, is_cast, item_price, native_cast, need_level, ranks_value, shop_items



class EconomyRules:
    def shop_for(self, p):
        """Ближайший магазин рядом с магом p (край мага не дальше SHOP_REACH от края постройки) или None.
        Магазин может быть любым, в том числе чужим или нейтральным."""
        if getattr(p, "dead_at", None) is not None:
            return None
        found, best = None, None
        for shop in self.shops:
            d = math.hypot(p.x - shop.x, p.y - shop.y)
            if d <= p.radius + shop.radius + _cfg.SHOP_REACH and (best is None or d < best):
                found, best = shop, d
        return found

    def at_shop(self, p):
        return self.shop_for(p) is not None

    def shop_stock(self, shop):
        """Товары магазина: боковые — артефакты земли своего героя, нейтральные — общие
        (поделены между двумя), арена — снаряжение мобов."""
        if shop.kind in ("blue", "red"):
            items = shop_items(self.player(shop.kind).hero)["land"]
            pool = (self.cast_pool or {}).get(shop.kind)
            if pool is not None:              # фиксированные арты: касты — только из набора, банки — как всегда
                items = tuple(k for k in items if k in pool or not is_cast(k))
            return items
        return shop_items(self.blue.hero)["mob"]

    def pick_artifacts(self, dt):
        """Маг, коснувшийся артефакта, подбирает его; не подобранный за ARTIFACT_LIFETIME — пропадает."""
        for p in self.players:
            for a in self.artifacts:
                if not a.taken and math.hypot(a.x - p.x, a.y - p.y) < p.radius + ARTIFACT_R \
                        and self.can_carry(p, a.kind):
                    self.take_artifact(p, a)
                    self.emit("pickup", p.id, a.kind)
        for a in self.artifacts:
            a.life -= dt
        self.artifacts = [a for a in self.artifacts if not a.taken and a.life > 0]

    def supply_points(self):
        """Точки снабжения: на верхней нейтральной земле патроны ближе к синему (слева), мана — к красному;
        нижняя — поворот на 180°. И маленькая пачка патронов у каждого фонтана (только хозяину)."""
        f = F()
        cx, cy = f.arena
        top = TOP + (cy - f.arena_r - TOP) * _cfg.SUPPLY_Y
        dx = _cfg.SUPPLY_X * f.height / BASE_H
        pts = []
        for kind, x, y in (("ammo", cx - dx, top), ("mana", cx + dx, top)):
            amount = _cfg.SUPPLY_AMMO if kind == "ammo" else _cfg.SUPPLY_MANA_POTIONS
            for px, py in ((x, y), (2 * cx - x, 2 * cy - y)):
                pts.append(SupplyPoint(kind, px, py, amount, _cfg.SUPPLY_EVERY, _cfg.SUPPLY_FIRST))
        for team, (x, y) in self.fountains().items():
            pts.append(SupplyPoint("ammo", x, y, _cfg.FOUNTAIN_AMMO, _cfg.FOUNTAIN_AMMO_EVERY, 0.0, team))
        return pts

    def update_ammo(self, dt):
        """Пачки на точках снабжения: появляются по таймеру (только после старта), лежат, пока не подберут.
        Патроны и мана берутся всегда (полная мана — пачка просто пропадает); пачку у фонтана — только хозяин."""
        for pt in getattr(self, "supply", ()):
            if pt.pack is not None and pt.pack.life > 0:
                continue
            if pt.pack is not None:           # подобрали — заново ждать
                pt.pack, pt.timer = None, pt.every
            if not self.started:
                continue
            pt.timer -= dt
            if pt.timer <= 0:
                pt.pack = AmmoPack(pt.x, pt.y, pt.kind, pt.amount, pt.team, life=1e9)
                self.ammo_packs.append(pt.pack)
        for a in self.ammo_packs:
            a.life -= dt
            for p in self.players:
                if a.life <= 0 or math.hypot(a.x - p.x, a.y - p.y) >= p.radius + ARTIFACT_R \
                        or getattr(a, "team", None) not in (None, p.team) or p.dead_at is not None:
                    continue
                n = AMMO_PACK if a.amount is None else a.amount
                if a.kind == "mana":          # банки маны в ячейку; стек полон — пачка всё равно пропадает
                    got = 0
                    for _ in range(n):
                        if self.can_carry(p, "mana_potion"):
                            self.receive_item(p, "mana_potion")
                            got += 1
                    self.emit("mana_pack", p.id, got)
                    a.life = 0
                    continue
                p.ammo += n
                a.life = 0
                self.emit("ammo", p.id, n)
        self.ammo_packs = [a for a in self.ammo_packs if a.life > 0]

    def update_chests(self):
        """Сундуки: маг коснулся закрытого — открылся и дал одну награду по CHEST_WEIGHTS (банка при полном стеке —
        не выпадает); открытый стоит пустым."""
        for c in self.chests:
            if c.opened:
                continue
            for p in self.players:
                if p.dead_at is not None or getattr(p, "offstage", False) \
                        or math.hypot(c.x - p.x, c.y - p.y) >= p.radius + ARTIFACT_R:
                    continue
                self.open_chest(p, c)
                break

    def open_chest(self, p, c):
        from ..config import CHEST_AMMO, CHEST_MONEY, CHEST_WEIGHTS, CHEST_XP
        pool = [(k, w) for k, w in sorted(CHEST_WEIGHTS.items()) if k not in POTIONS or self.can_carry(p, k)]
        kind = self.rng.choices([k for k, _ in pool], weights=[w for _, w in pool])[0]
        n = 1
        if kind in POTIONS:
            self.receive_item(p, kind)
        elif kind == "ammo":
            n = CHEST_AMMO
            p.ammo += n
        elif kind == "money":
            n = CHEST_MONEY
            p.money += n
            self.emit("money", p.id, n)
        elif kind == "xp":
            n = CHEST_XP
            self.gain_xp(p, n)
        c.opened, c.loot, c.n = True, kind, n
        self.emit("chest", p.id, kind, n, c.id)

    def can_carry(self, p, kind):
        """Хватит ли места: мгновенные и снаряжение — всегда; прочие — не больше CARRY_MAX при себе
        (ячейки и очередь). Нет места — артефакт остаётся лежать."""
        if kind in INSTANT_ITEMS or kind in GEAR_ITEMS:
            return True
        inv = p.inventory
        if kind in POTIONS:                   # банки — в свою ячейку, до POTION_STACK
            return inv.potions.get(kind, 0) < POTION_STACK
        return sum(1 for slot in inv.slots if slot.kind is not None) + len(inv.queue) < CARRY_MAX

    def receive_item(self, p, kind):
        """Выдать магу артефакт обычным путём: снаряжение надеть, остальное — в ячейку или очередь."""
        if kind in INSTANT_ITEMS or kind in GEAR_ITEMS:
            self.apply_item(p, kind)
        else:
            p.inventory.add(kind)

    def take_artifact(self, p, a):
        """Артефакт — магу p: мгновенный сразу применяется, остальные — в ячейку или очередь."""
        picked = self.stats[p.id]["picked"]           # подобранные (купленные считает buy — в bought)
        picked[a.kind] = picked.get(a.kind, 0) + 1
        self.receive_item(p, a.kind)
        a.taken = True

    def ensure_native(self, p):
        """Родной каст героя — в ячейке всегда (первая свободная, лучше первая ячейка)."""
        kind = native_cast(p.hero)
        if kind is None or p.dead_at is not None:
            return
        inv = p.inventory
        if kind in inv.kinds():
            return
        free = [i for i, s in enumerate(inv.slots) if s.kind is None]
        if not free:
            return
        inv.set_kind(free[0], kind)
        if free[0] != 0:
            inv.swap(0, free[0])

    def team_has_cast(self, p, kind):
        """Каст уже есть у мага или у его напарника (2×2: напарники собирают разные касты)."""
        return any(q.team == p.team and kind in q.inventory.kinds() for q in self.players)

    def sell_price(self, p, kind):
        """Сколько дадут за каст в своём магазине (родной — не продаётся: None)."""
        if kind is None or kind == native_cast(p.hero) or not is_cast(kind):
            return None
        spent = ranks_value(kind, p.inventory.rank(kind)) + (item_price(kind) or 0)    # ранг I и все поднятые
        return int(spent * CAST_SELL_SHARE)

    def sell(self, p, slot):
        """Продать каст из ячейки slot в своём магазине за CAST_SELL_SHARE цены. True — продан."""
        shop = self.shop_for(p)
        if shop is None or shop.kind != p.team or not (0 <= slot < len(p.inventory.slots)):
            return False
        kind = p.inventory.slots[slot].kind
        gain = self.sell_price(p, kind)
        if gain is None or (p.casting and p.casting["kind"] == kind):
            return False
        p.inventory.set_kind(slot, None)
        p.inventory.ranks.pop(kind, None)     # купят снова — с ранга I
        p.money += gain
        self.emit("sold_cast", p.id, kind, gain)
        return True

    def buy(self, p, kind):
        """Купить kind для мага p: проверить ассортимент, цену и место, списать деньги и выдать предмет.
        p — Player или его id. Возвращает True, только если покупка состоялась. "sell:N" — продать ячейку N
        (продажа едет тем же полем команды, что и покупка)."""
        if isinstance(p, str):
            p = self.player(p)
        if kind.startswith("sell:"):
            try:
                return p.dead_at is None and self.sell(p, int(kind[5:]))
            except ValueError:
                return False
        shop = self.shop_for(p)
        if p.dead_at is not None or "sealed" in p.effects or shop is None or kind not in self.shop_stock(shop):
            return False
        rank = 0                              # ранг каста у мага (0 — нет): есть — покупка поднимает ранг
        if is_cast(kind) and shop.kind in ("blue", "red"):
            if shop.kind != p.team:
                return False                  # касты — только в своём магазине
            if kind in p.inventory.kinds():
                rank = p.inventory.rank(kind)
                if rank >= CAST_RANK_MAX:
                    return False              # ранг V — выше некуда
            elif self.team_has_cast(p, kind):
                return False                  # 2×2: по одному на команду
        if kind in GEAR_ITEMS and p.inventory.gear.count(kind) >= GEAR_STACK:
            return False                      # снаряжение уже на максимуме — деньги не тратим
        if self.level_gate and p.level < need_level(kind, p.inventory.gear, rank):
            return False                      # герой ещё слаб для этого артефакта (ранга)
        price = item_price(kind, p.inventory.gear, rank)
        if price is None or p.money < price or (not rank and not self.can_carry(p, kind)):
            return False
        p.money -= price
        self.stats[p.id]["spent"] += price
        bought = self.stats[p.id]["bought"]
        bought[kind] = bought.get(kind, 0) + 1
        if rank:
            p.inventory.ranks[kind] = rank + 1
        else:
            self.receive_item(p, kind)
        self.emit("buy", p.id, kind)
        return True

    def drop_money(self, mob):
        """Погибший моб: деньги — сразу добившему магу (где бы ни погиб); никто не добил — ничьи, пропадают."""
        self.emit("mob_dead", mob.x, mob.y)
        if not self.drops:                    # тестовая команда /drops off
            return
        killer = getattr(mob, "last_attacker", None)
        amount = getattr(mob, "money", MONEY_DROP)
        if killer is not None and killer in self.players:
            killer.money += amount
            self.stats[killer.id]["earned"] += amount
            self.emit("money", killer.id, amount, "kill")
            self.emit("bounty", mob.x, mob.y, amount)     # монета взлетает с моба
