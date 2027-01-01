"""Кодек команды такта: одно место кодирования и разбора для сети, повтора и комнаты.

Поля берутся из `dataclasses.fields(Command)`, поэтому новое поле команды не требует правок в этом
файле и в потребителях. Имена полей сети сохраняются (`use_slot` -> `slot`). Проверки повторяют
прежние правила `duel/room.py`: битое поле отбрасывается, а команда и соединение продолжают работать.
"""
import math
from dataclasses import fields

from .commands import REACH_FAR, Command
from .heroes import PLAYABLE_HEROES

COMMAND_CLASS = Command                  # тесты подменяют, чтобы проверить новое поле без правок
COMMAND_FIELDS = tuple(f.name for f in fields(Command))
WIRE_NAMES = {"use_slot": "slot"}        # имя поля команды -> имя поля сети
BUY_MAX = 32

# Сеть шлёт покупку отдельным сообщением {"type": "buy"}; в cmd её нет. Новое поле команды
# попадёт сюда само — исключение только для известного особого канала.
NETWORK_FIELDS = tuple(name for name in COMMAND_FIELDS if name != "buy")

_INVALID = object()


_NAMES = {}                              # (класс, only) -> имена полей: fields() дорог, а зовётся на каждую команду
_DEFAULTS = {}                           # класс -> пустая команда (только читаем)


def _field_names(cls, only=None):
    key = (cls, None if only is None else tuple(only))
    names = _NAMES.get(key)
    if names is None:
        names = [f.name for f in fields(cls)]
        if only is not None:
            wanted = set(only)
            names = [name for name in names if name in wanted]
        names = _NAMES[key] = tuple(names)
    return names


def _default(cls):
    d = _DEFAULTS.get(cls)
    if d is None:
        d = _DEFAULTS[cls] = cls()
    return d


def _wire_key(name):
    return WIRE_NAMES.get(name, name)


def _finite_number(value):
    """Число, но не bool и не NaN/бесконечность; слишком большой int — тоже не число."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def _copy_value(value):
    if isinstance(value, list):
        return list(value)
    if isinstance(value, dict):
        return dict(value)
    return value


def parse_move(value):
    """Движение из команды: два числа → каждое -1/0/1; что-то другое — None (не двигаться)."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    out = []
    for v in value:
        if not _finite_number(v):
            return None
        out.append((v > 0) - (v < 0))
    return tuple(out)


def _decode_value(name, value):
    """Проверить одно поле. `_INVALID` — поле отбрасывается, остаётся прежнее значение."""
    if name == "move":
        return parse_move(value) or (0, 0)
    if name in ("fire", "melee", "burn", "hold"):
        return bool(value)          # как раньше: булево поле, truthiness сохранена
    if name == "use_slot":                # 0–3 — артефакты, 4–5 — банки (лечение, мана)
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 6:
            return value
        return _INVALID
    if name == "aim":
        return float(value) if _finite_number(value) else _INVALID
    if name == "reach":
        if not _finite_number(value):
            return _INVALID
        return max(0.0, min(float(value), REACH_FAR))
    if name == "buy":
        return value[:BUY_MAX] if isinstance(value, str) else _INVALID
    if name == "aim_at":
        if isinstance(value, (list, tuple)) and len(value) == 2 and all(_finite_number(v) for v in value):
            return (float(value[0]), float(value[1]))
        return _INVALID
    if name == "summon_to":
        one = _summon_order(value)
        if one is not None:
            return one
        if isinstance(value, (list, tuple)) and 1 <= len(value) <= 3 \
                and all(isinstance(v, (list, tuple)) for v in value):   # выделение рамкой: приказы всем группам разом
            orders = tuple(_summon_order(v) for v in value)
            if all(o is not None for o in orders) and len({o[2] if len(o) > 2 else 0 for o in orders}) == len(orders):
                return orders
        return _INVALID
    if name == "pick":
        if isinstance(value, str) and value in PLAYABLE_HEROES:
            return value
        return _INVALID
    if name == "swap":
        if (isinstance(value, (list, tuple)) and len(value) == 2
                and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 4 for v in value)
                and value[0] != value[1]):
            return (value[0], value[1])
        return _INVALID
    return _copy_value(value)        # новое поле без отдельного правила — переносим как есть


def encode_command(command, only=None):
    """Команда → словарь с именами полей сети. `only` — имена полей команды, которые нужны каналу."""
    out = {}
    for name in _field_names(type(command), None if only is None else tuple(only)):
        value = getattr(command, name)
        if name in ("move", "swap"):
            value = list(value) if value else None
        elif name in ("fire", "melee", "burn", "hold"):
            value = bool(value)
        elif isinstance(value, tuple):
            value = list(value)
        out[_wire_key(name)] = value
    return out


# Нажатия (выстрел, удар, жжение): клиент шлёт команду чаще, чем идут такты (каждый кадр), и в
# сообщениях после клика уже false. Нажатие копится до ближайшего такта, иначе клики теряются.
PRESS_FIELDS = ("fire", "melee", "burn")


def _summon_order(value):
    """Приказ призванным: [x, y] — ястребу; [x, y, 1] — зомби; [x, y, 2] — лесным стражам. Иначе None."""
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(_finite_number(v) for v in value):
        return (float(value[0]), float(value[1]))
    if isinstance(value, (list, tuple)) and len(value) == 3 and all(_finite_number(v) for v in value[:2]) \
            and value[2] in (0, 1, 2) and not isinstance(value[2], bool):     # 1 — зомби, 2 — лесные стражи
        return (float(value[0]), float(value[1]), int(value[2]))
    return None


def decode_command(data, base=None, cls=None, only=None):
    """Словарь → команда. `base` — прежняя команда такта: валидные поля замещают её поля,
    битые и отсутствующие — оставляют как было (движение сбрасывается в (0, 0), как в комнате).
    `only` сужает, какие поля вообще можно менять; остальные остаются из `base`."""
    if cls is None:
        cls = type(base) if base is not None else COMMAND_CLASS
    fields_now = _field_names(cls)
    names = _field_names(cls, only)
    default = _default(cls)
    if base is not None and type(base) is cls and hasattr(base, "__dict__"):
        values = {k: _copy_value(v) for k, v in base.__dict__.items()}     # прежняя того же класса — все поля
    else:
        values = {}
        for name in fields_now:
            source = base if base is not None and hasattr(base, name) else default
            values[name] = _copy_value(getattr(source, name))
    if not isinstance(data, dict):
        return cls(**values)
    for name in names:
        if name == "move":                      # движение приходит каждым сообщением; мусор — стоим
            values[name] = parse_move(data.get("move")) or (0, 0)
            continue
        key = _wire_key(name)
        if key not in data:
            continue
        value = _decode_value(name, data[key])
        if value is _INVALID:
            continue
        if name in PRESS_FIELDS and values.get(name) is True and value is False:
            continue                            # нажатие ждёт такта: следующее сообщение с false его не отменяет
        values[name] = value
    return cls(**values)


def command_from_args(args):
    """Собрать команду из позиционного кортежа бота — по именам полей, а не по счёту вручную."""
    names = (f.name for f in fields(COMMAND_CLASS))
    return COMMAND_CLASS(**dict(zip(names, args)))


def decode_buy(value):
    """Товар из сообщения {"type": "buy"}: строка не длиннее BUY_MAX, иначе None."""
    return value[:BUY_MAX] if isinstance(value, str) else None
