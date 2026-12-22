"""Инвентарь мага: ячейки со стопками и зарядами, очередь, снаряжение, кулдауны.

Один владелец состояния: правила меняют инвентарь через его методы, снимок и бот читают его же.
Модуль без pygame и без правил: что продавать и за сколько — решает Match.

Заряды: `Slot.charges is None` значит «пачка ещё не расходовалась» — действует полный запас
`CHARGE_ITEMS[kind]`. Явное число — сколько применений осталось (старый `item_charges` помнил
наличие записи, а не только значение, и это видно в тестах и снимке).
"""

from collections.abc import Iterator, MutableMapping
from dataclasses import dataclass

from .config import CAST_RANK_COOLDOWN, CHARGE_COOLDOWN, CHARGE_ITEMS, INVENTORY_SIZE, POTIONS
from . import scaling


@dataclass
class Slot:
    """Ячейка инвентаря: пустая (kind is None), стопка одинаковых и заряды пачки."""
    kind: str | None = None
    count: int = 0                 # 0 — пусто; у заполненной — сколько одинаковых в стопке
    charges: int | None = None     # None — не расходовалась, иначе сколько применений осталось


class Inventory:
    """Ячейки, очередь, снаряжение и кулдауны одного мага."""

    def __init__(self, size=INVENTORY_SIZE):
        self.slots = [Slot() for _ in range(size)]
        self.queue = []               # собранные артефакты, ждущие свободной ячейки
        self.gear = []                # снаряжение (GEAR_ITEMS) — до конца партии, не ячейка
        self.cooldowns = {}           # вид артефакта -> секунд кулдауна осталось
        self.recharge = {}            # вид с зарядами -> [секунд до возврата каждого потраченного заряда]
        self.potions = {k: 0 for k in POTIONS}    # банки — своя ячейка у каждого вида, не среди артефактов
        self.ranks = {}               # каст -> ранг (I … V; нет записи — I): повторная покупка поднимает

    def __len__(self):
        return len(self.slots)

    def rank(self, kind):
        """Ранг каста (1, если не поднимали)."""
        return self.ranks.get(kind, 1)

    # ------------------------------------------------------------------ ячейки

    def kinds(self):
        """Виды в ячейках по порядку (None — пусто)."""
        return [slot.kind for slot in self.slots]

    def all_kinds(self):
        """Виды в ячейках и очереди — что добыто (для разницы «до/после» в apply_marked)."""
        return self.kinds() + list(self.queue)

    def counts(self):
        """Размер стопки по ячейкам (0 — пусто) — данные снимка."""
        return [slot.count if slot.kind is not None else 0 for slot in self.slots]

    def charge(self, slot):
        """Зарядов осталось: явные или полный запас вида."""
        s = self.slots[slot]
        if s.charges is not None:
            return s.charges
        return self.max_charges(s.kind)

    def charges(self):
        """Заряды по ячейкам — данные снимка (запас в один заряд не показываем: это обычная перезарядка)."""
        return [0 if self.slots[i].kind in CHARGE_ITEMS and self.max_charges(self.slots[i].kind) == 1 else self.charge(i)
                for i in range(len(self.slots))]

    def set_charge(self, slot, left):
        """Запомнить, сколько зарядов осталось (0 — пачка кончилась)."""
        self.slots[slot].charges = int(left)

    def set_kind(self, slot, kind):
        """Положить вид в ячейку напрямую (старый `p.items[slot] = kind`): стопка сбрасывается."""
        s = self.slots[slot]
        s.kind = kind
        s.count = 1 if kind is not None else 0
        s.charges = None

    def set_kinds(self, kinds):
        """Заменить всё содержимое ячеек (старый `p.items = [...]`): очередь и снаряжение не трогает."""
        kinds = list(kinds)
        if len(kinds) != len(self.slots):
            raise ValueError(f"в инвентаре {len(self.slots)} ячеек, а дано {len(kinds)}")
        for slot, kind in zip(self.slots, kinds):
            slot.kind = kind
            slot.count = 1 if kind is not None else 0
            slot.charges = None

    def add(self, kind):
        """Подобранный артефакт: одинаковые стопкой в одной ячейке, иначе в свободную/очередь; банка — в свою."""
        if kind in self.potions:
            self.potions[kind] += 1
            return
        for slot in self.slots:
            if slot.kind == kind:
                slot.count += 1
                return
        for slot in self.slots:
            if slot.kind is None:
                slot.kind, slot.count, slot.charges = kind, 1, None
                return
        self.queue.append(kind)

    def take(self, slot):
        """Достать артефакт; из стопки — одну штуку, иначе освободить ячейку очередью."""
        s = self.slots[slot]
        kind = s.kind
        if s.count > 1:
            s.count -= 1
            s.charges = CHARGE_ITEMS.get(kind) and self.max_charges(kind)   # новая штука из стопки — с полным запасом
            return kind
        nxt = self.queue.pop(0) if self.queue else None
        s.kind = nxt
        s.count = 1 if nxt is not None else 0
        s.charges = None
        return kind

    def swap(self, a, b):
        """Поменять ячейки целиком: вид, стопка и заряды переезжают вместе."""
        if a == b or not (0 <= a < len(self.slots) and 0 <= b < len(self.slots)):
            return
        self.slots[a], self.slots[b] = self.slots[b], self.slots[a]

    def clear(self):
        """Опустошить ячейки, очередь и снаряжение (кулдауны не трогает — это правило смерти)."""
        for slot in self.slots:
            slot.kind, slot.count, slot.charges = None, 0, None
        self.queue.clear()
        self.gear.clear()
        self.ranks.clear()
        for k in self.potions:
            self.potions[k] = 0

    def sell_all(self):
        """Продать всё: вернуть виды (ячейки со стопками, очередь, снаряжение) и очистить инвентарь.

        Цену, долю продажи и деньги считает правило (Match.sell_out): инвентарь не знает экономику."""
        kinds = [slot.kind for slot in self.slots if slot.kind is not None for _ in range(slot.count)]
        kinds += list(self.queue) + list(self.gear)
        kinds += [k for k, n in self.potions.items() for _ in range(n)]
        self.clear()
        return kinds

    def max_charges(self, kind):
        """Полный запас зарядов вида: у каста — по его рангу (CAST_RANKS "CHARGE_ITEMS.каст"), иначе CHARGE_ITEMS."""
        if kind not in CHARGE_ITEMS:
            return 0
        return int(scaling.scaled("CHARGE_ITEMS." + kind, self.rank(kind)))

    def charge_time(self, kind):
        """Через сколько секунд возвращается заряд (CAST_RANKS "CHARGE_COOLDOWN.каст" по рангу)."""
        if kind not in CHARGE_COOLDOWN:
            return 0.0
        return float(scaling.scaled("CHARGE_COOLDOWN." + kind, self.rank(kind)))

    def spend_charge(self, slot):
        """Потратить заряд каста (CHARGE_ITEMS): заряд вернётся через CHARGE_COOLDOWN. False — зарядов нет."""
        kind = self.slots[slot].kind
        left = self.charge(slot)
        if left <= 0:
            return False
        self.slots[slot].charges = left - 1
        self.recharge.setdefault(kind, []).append(float(self.charge_time(kind)))
        self._charge_cooldown(kind)
        return True

    def _charge_cooldown(self, kind):
        """Кулдаун вида с зарядами: пока есть заряд — нет; кончились — до возврата ближайшего."""
        slot = next((s for s in self.slots if s.kind == kind), None)
        timers = self.recharge.get(kind) or []
        if slot is not None and self.charge(self.slots.index(slot)) <= 0 and timers:
            self.cooldowns[kind] = min(timers)
        else:
            self.cooldowns.pop(kind, None)

    # ------------------------------------------------------------------ кулдауны

    def cooldown(self, kind):
        """Сколько ещё нельзя применять этот вид артефакта (0 — готов)."""
        return self.cooldowns.get(kind, 0.0) if kind else 0.0

    def set_cooldown(self, kind, seconds):
        """Кулдаун вида — на мага, не на ячейку; ранг каста — короче на CAST_RANK_COOLDOWN за ранг после I."""
        self.cooldowns[kind] = seconds * (1 - CAST_RANK_COOLDOWN * (self.rank(kind) - 1))

    def clear_cooldowns(self):
        self.cooldowns.clear()
        for kind in list(self.recharge):          # заряды — сразу полные
            for i, s in enumerate(self.slots):
                if s.kind == kind:
                    s.charges = None
        self.recharge.clear()

    def tick_cooldowns(self, dt):
        """Шаг кулдаунов: уменьшить и убрать истёкшие (порядок как в старом update_casts); вернуть заряды."""
        for kind in list(self.cooldowns):
            self.cooldowns[kind] -= dt
            if self.cooldowns[kind] <= 0:
                del self.cooldowns[kind]
        for kind in list(self.recharge):
            timers = [t - dt for t in self.recharge[kind]]
            back = sum(1 for t in timers if t <= 0)
            timers = [t for t in timers if t > 0]
            idx = next((i for i, s in enumerate(self.slots) if s.kind == kind), None)
            if idx is None:                       # каст ушёл из ячеек — отсчёт не нужен
                del self.recharge[kind]
                continue
            if back:
                full = self.max_charges(kind)
                left = min(full, self.charge(idx) + back)
                self.slots[idx].charges = None if left >= full else left
            if timers:
                self.recharge[kind] = timers
            else:
                del self.recharge[kind]
            self._charge_cooldown(kind)

    # ------------------------------------------------------------------ снимок

    def snapshot_data(self):
        """Поля снимка, за которые отвечает инвентарь (item_cd считает snapshot.py по cast_spec)."""
        return {"items": self.kinds(), "counts": self.counts(), "charges": self.charges()}


class ItemsView:
    """Список видов в ячейках поверх Inventory — старый `player.items`.

    Чтение и запись идут в Slot: тесты пишут `p.items[0] = "shield"`, `p.items[:] = [...]` и
    сравнивают `p.items == [...]`, поэтому view умеет индексы, срезы, `in`, `count`, `index` и `==`."""

    def __init__(self, inventory):
        self._inv = inventory

    def __len__(self):
        return len(self._inv.slots)

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [slot.kind for slot in self._inv.slots[i]]
        return self._inv.slots[i].kind

    def __setitem__(self, i, value):
        if isinstance(i, slice):
            slots = list(range(*i.indices(len(self._inv.slots))))
            kinds = list(value)
            if len(kinds) != len(slots):
                raise ValueError(f"срез инвентаря: {len(slots)} ячеек, а дано {len(kinds)}")
            for slot, kind in zip(slots, kinds):
                self._inv.set_kind(slot, kind)
        else:
            self._inv.set_kind(i, value)

    def __iter__(self):
        return iter(self._inv.kinds())

    def __contains__(self, kind):
        return kind in self._inv.kinds()

    def __eq__(self, other):
        if isinstance(other, (ItemsView, list, tuple)):
            return list(self) == list(other)
        return NotImplemented

    def __repr__(self):
        return repr(list(self))

    def count(self, kind):
        return self._inv.kinds().count(kind)

    def index(self, kind, *args):
        return self._inv.kinds().index(kind, *args)


class ChargesView(MutableMapping):
    """Словарь «ячейка -> заряды» поверх Inventory — старый `player.item_charges`.

    Запись есть только там, где заряды уже трогали (`Slot.charges is not None`), как и в старом
    словаре; у нетронутой пачки действует полный запас вида."""

    def __init__(self, inventory):
        self._inv = inventory

    def __getitem__(self, slot):
        s = self._inv.slots[slot]
        if s.charges is None:
            raise KeyError(slot)
        return s.charges

    def __setitem__(self, slot, value):
        self._inv.slots[slot].charges = int(value)

    def __delitem__(self, slot):
        self._inv.slots[slot].charges = None

    def __iter__(self) -> Iterator[int]:
        return (i for i, s in enumerate(self._inv.slots) if s.charges is not None)

    def __len__(self):
        return sum(1 for s in self._inv.slots if s.charges is not None)
