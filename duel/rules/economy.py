"""Экономика: магазины, покупки, деньги, подбор артефактов и патронов.

Примесь к Match (duel/match.py): методы работают с состоянием партии self."""
import math
from ..field import F
from ..config import (
    CARRY_MAX,
    AMMO_PACK,
    AMMO_SPAWN,
    ARTIFACT_R,
    ITEM_PRICES,
    MONEY_DROP,
    MONEY_RADIUS,
    GEAR_STACK,
    GEAR_ITEMS,
    TOP,
)
from ..entities import AmmoPack, Money
from ..items import AFTER_START, FOG_ONLY, INSTANT_ITEMS, need_level, shop_items



class EconomyRules:
    def shop_for(self, p):
        """Ближайший магазин, на котором стоит маг p (касание постройки), или None.
        Магазин может быть любым, в том числе чужим или нейтральным."""
        if getattr(p, "dead_at", None) is not None:
            return None
        found, best = None, None
        for shop in self.shops:
            d = math.hypot(p.x - shop.x, p.y - shop.y)
            if d <= p.radius + shop.radius and (best is None or d < best):
                found, best = shop, d
        return found

    def at_shop(self, p):
        return self.shop_for(p) is not None

    def shop_stock(self, shop):
        """Товары магазина: боковые — артефакты земли своего героя, нейтральные — общие
        (поделены между двумя), арена — снаряжение мобов."""
        if shop.kind in ("blue", "red"):
            return shop_items(self.player(shop.kind).hero)["land"]
        if shop.kind in ("neutral_tl", "neutral_br"):
            stock = shop_items(self.blue.hero)["neutral"]      # оба нейтральных — все общие товары
            if not self.fog:
                stock = tuple(k for k in stock if k not in FOG_ONLY)
            return stock if self.started else tuple(k for k in stock if k not in AFTER_START)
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

    def pick_money(self, dt):
        """Деньги подбираются касанием, как артефакты; не подобранные — исчезают по таймеру."""
        for p in self.players:
            for m in self.money:
                if not m.taken and math.hypot(m.x - p.x, m.y - p.y) < p.radius + MONEY_RADIUS:
                    m.taken = True
                    p.money += m.amount
                    self.stats[p.id]["earned"] += m.amount
                    self.emit("money", p.id, m.amount)
        for m in self.money:
            m.life -= dt
        self.money = [m for m in self.money if not m.taken and m.life > 0]

    def update_ammo(self, dt):
        """Пачки зарядов: появляются на земле игрока по таймеру (только после старта), подбираются всеми,
        исчезают сами."""
        for p in self.players:
            if not self.started:
                break                         # до старта пачки не появляются (подобрать — можно)
            self.ammo_timer[p] -= dt
            if self.ammo_timer[p] <= 0:
                self.ammo_timer[p] = self.rng.uniform(*AMMO_SPAWN)
                self.ammo_packs.append(AmmoPack(*p.random_spot(ARTIFACT_R + 5)))
        for a in self.ammo_packs:
            a.life -= dt
            for p in self.players:
                if a.life > 0 and math.hypot(a.x - p.x, a.y - p.y) < p.radius + ARTIFACT_R:
                    p.ammo += AMMO_PACK
                    a.life = 0
                    self.emit("ammo", p.id, AMMO_PACK)
        self.ammo_packs = [a for a in self.ammo_packs if a.life > 0]

    def can_carry(self, p, kind):
        """Хватит ли места: мгновенные и снаряжение — всегда; прочие — не больше CARRY_MAX при себе
        (ячейки и очередь). Нет места — артефакт остаётся лежать."""
        if kind in INSTANT_ITEMS or kind in GEAR_ITEMS:
            return True
        inv = p.inventory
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

    def buy(self, p, kind):
        """Купить kind для мага p: проверить ассортимент, цену и место, списать деньги и выдать предмет.
        p — Player или его id. Возвращает True, только если покупка состоялась."""
        if isinstance(p, str):
            p = self.player(p)
        shop = self.shop_for(p)
        if p.dead_at is not None or "sealed" in p.effects or shop is None or kind not in self.shop_stock(shop):
            return False
        if kind in GEAR_ITEMS and p.inventory.gear.count(kind) >= GEAR_STACK:
            return False                      # снаряжение уже на максимуме — деньги не тратим
        if self.level_gate and p.level < need_level(kind):
            return False                      # герой ещё слаб для этого артефакта
        price = ITEM_PRICES.get(kind)
        if price is None or p.money < price or not self.can_carry(p, kind):
            return False
        p.money -= price
        self.stats[p.id]["spent"] += price
        bought = self.stats[p.id]["bought"]
        bought[kind] = bought.get(kind, 0) + 1
        self.receive_item(p, kind)
        self.emit("buy", p.id, kind)
        return True

    def drop_money(self, mob):
        """Погибший моб: деньги — сразу добившему магу (где бы ни погиб); никто не добил — монета на земле."""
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
            return
        m = MONEY_RADIUS + 4
        x = max(F().left + m, min(F().right - m, mob.x))
        y = max(TOP + m, min(F().bottom - m, mob.y))
        self.money.append(Money(x, y, getattr(mob, "money", MONEY_DROP)))
