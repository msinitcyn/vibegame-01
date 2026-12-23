"""Рост чисел кастов с рангом каста (I … V) у хозяина — по таблице config.CAST_RANKS.

У каждого каста — свои числа, которые растут с рангом: {каст: {константа: (I, II, III, IV, V)}}. Константа —
имя из баланса (FIRE_RING_R, HAWK_TARGETS…) или "СЛОВАРЬ.ключ": "DURATION.эффект" (длительность эффекта),
"CHARGE_ITEMS.каст" (заряды), "CHARGE_COOLDOWN.каст" (заряд копится столько секунд). Значение ранга I —
то же, что сама константа (так и без хозяина, в справке и у сцен, число верное). Чего нет в таблице — с рангом
не меняется.
"""
from . import config

_INDEX = {}                       # константа -> (каст, значения по рангам); строится по CAST_RANKS один раз
_SRC = None


def _index():
    global _SRC
    if _SRC is not config.CAST_RANKS:          # лаборатория могла подменить таблицу — перестроить
        _INDEX.clear()
        for kind, table in config.CAST_RANKS.items():
            for name, values in table.items():
                _INDEX[name] = (kind, tuple(values))
        _SRC = config.CAST_RANKS
    return _INDEX


def base(name):
    """Значение константы без ранга: имя из баланса или "СЛОВАРЬ.ключ" (DURATION.rapid, CHARGE_ITEMS.teleport)."""
    head, _, rest = name.partition(".")
    if rest:
        return getattr(config, head)[rest]
    return getattr(config, name)


def rule(name):
    """Значения по рангам (I … V) или None — не растёт."""
    if not isinstance(name, str):
        return None
    hit = _index().get(name)
    return hit[1] if hit else None


def kind_of(name):
    """Каст, чей ранг двигает константу."""
    hit = _index().get(name) if isinstance(name, str) else None
    return hit[0] if hit else None


def scaled(name, rank=1):
    """Число константы на ранге rank (1 … CAST_RANK_MAX; выше — как на последнем)."""
    values = rule(name)
    if not values:
        return base(name)
    return values[max(1, min(int(rank), len(values))) - 1]


def rank_of(kind, owner):
    """Ранг каста kind у хозяина owner (маг, двойник, призыв — по рангу у мага); нет мага — I."""
    p = owner if hasattr(owner, "inventory") else getattr(owner, "owner", None)
    inv = getattr(p, "inventory", None)
    return inv.rank(kind) if kind and inv is not None else 1


def of(name, owner):
    """Число константы для каста хозяина owner (маг, двойник, призыв — по рангу этого каста у мага)."""
    kind = kind_of(name)
    return scaled(name, rank_of(kind, owner) if kind else 1)


def _num(v):
    v = round(float(v), 2)
    return f"{v:g}"


def growth_text(name, per="rank", k=1):
    """Как растёт: «→ 20 (V)» — пусто, если не растёт. k — множитель показа (доли в процентах — 100)."""
    values = rule(name)
    if not values or len(set(values)) == 1:
        return ""
    return f"→ {_num(round(values[-1] * k, 2) if k != 1 else values[-1])} (V)"
