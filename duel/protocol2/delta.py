"""Разностные снимки протокола v2: сервер шлёт изменения от прошлого отправленного снимка.

Снимок (`duel/snapshot.py`) — словарь: поля верхнего уровня (`time`, `wave`, `field`, …) и списки
объектов (`players`, `mobs`, …). Объект узнаётся по ключу — `id`, у некоторых видов свой (`KEY_FIELDS`).

    msg = diff(prev, cur)        # prev=None — опорный снимок (всё целиком)
    state = apply(state, msg)    # клиент: то же, что cur

Сообщение:
    {"static": {...}}                                      — статика (при входе): поле, камни, магазины, фонтаны, пни
    {"key": True, "state": {...}}                         — опорный (без статики)
    {"key": False, "top": {поле: значение}, "untop": [поля],
     "lists": {вид: {"add": [объекты], "set": [ключ + изменившиеся поля, "~": [исчезнувшие поля]],
                     "del": [ключи], "order": [ключи]}},  — order: только если порядок не тот, что даст apply
     "whole": {вид: [объекты]}}                            — вид без ключа: целиком, если изменился
Пустые части не пишутся. Ключ из одного поля — само значение, из нескольких — список значений.
"""
import copy

KEY_FIELDS = {
    "fountains": ("team",),
    "stumps": ("x", "y"),
    "supply": ("kind", "team", "x", "y"),
}
UNKEYED = frozenset(("zones", "pulls", "hits", "deflects"))   # пока без ключа — целиком (см. задачу 1.2)
# Статика: шлётся сообщением static при входе; опорные снимки её не повторяют, изменения — обычные разности
STATIC = ("field", "obstacles", "shops", "fountains", "stumps")


def static_part(snap):
    """Статика партии из полного снимка (сообщение static)."""
    return {k: copy.deepcopy(snap[k]) for k in STATIC if k in snap}


def live_part(snap):
    """Изменяемая часть снимка — то, что несёт опорный снимок."""
    return {k: v for k, v in snap.items() if k not in STATIC}


def _is_objects(value):
    return isinstance(value, list) and all(isinstance(o, dict) for o in value)


def _key_fields(kind):
    return KEY_FIELDS.get(kind, ("id",))


def key_of(kind, obj):
    fields = _key_fields(kind)
    if len(fields) == 1:
        return obj[fields[0]]
    return [obj[f] for f in fields]


def _hkey(key):
    return tuple(key) if isinstance(key, list) else key


def keyframe(cur):
    return {"key": True, "state": copy.deepcopy(live_part(cur))}


def diff(prev, cur):
    """Изменения от prev к cur; prev=None — опорный снимок."""
    if prev is None:
        return keyframe(cur)
    msg = {"key": False}
    prev = {k: v for k, v in prev.items() if k not in STATIC or k in cur}
    top, untop, lists, whole = {}, [], {}, {}
    for name, value in cur.items():
        old = prev.get(name)
        if _is_objects(value) and (old is None or _is_objects(old)):
            if name in UNKEYED:
                if value != old:
                    whole[name] = copy.deepcopy(value)
                continue
            part = _diff_list(name, old or [], value)
            if part:
                lists[name] = part
        elif name not in prev or old != value:
            top[name] = copy.deepcopy(value)
    untop = [name for name in prev if name not in cur]
    for name, part in (("top", top), ("untop", untop), ("lists", lists), ("whole", whole)):
        if part:
            msg[name] = part
    return msg


def _diff_list(kind, old, new):
    fields = _key_fields(kind)
    before = {_hkey(key_of(kind, o)): o for o in old}
    add, sets, keys = [], [], []
    for o in new:
        k = key_of(kind, o)
        keys.append(_hkey(k))
        was = before.get(_hkey(k))
        if was is None:
            add.append(copy.deepcopy(o))
            continue
        changed = {f: copy.deepcopy(v) for f, v in o.items() if f not in fields and (f not in was or was[f] != v)}
        gone = [f for f in was if f not in o]
        if changed or gone:
            entry = {f: o[f] for f in fields}
            entry.update(changed)
            if gone:
                entry["~"] = gone
            sets.append(entry)
    now = set(keys)
    dels = [_key_list(k) for k in before if k not in now]
    part = {}
    if add:
        part["add"] = add
    if sets:
        part["set"] = sets
    if dels:
        part["del"] = dels
    expected = [k for k in before if k in now] + [_hkey(key_of(kind, o)) for o in add]
    if expected != keys:
        part["order"] = [_key_list(k) for k in keys]
    return part


def _key_list(k):
    return list(k) if isinstance(k, tuple) else k


def apply(state, msg):
    """Новое состояние клиента по сообщению (state не меняется). Сообщение static ({"static": {...}})
    кладёт статику; опорный снимок заменяет всё, кроме статики."""
    if "static" in msg:
        out = dict(state or {})
        out.update(copy.deepcopy(msg["static"]))
        return out
    if msg.get("key"):
        out = {k: v for k, v in (state or {}).items() if k in STATIC}
        out.update(copy.deepcopy(msg["state"]))
        return out
    out = dict(state)
    for name, value in msg.get("top", {}).items():
        out[name] = copy.deepcopy(value)
    for name in msg.get("untop", ()):
        out.pop(name, None)
    for name, value in msg.get("whole", {}).items():
        out[name] = copy.deepcopy(value)
    for kind, part in msg.get("lists", {}).items():
        out[kind] = _apply_list(kind, out.get(kind) or [], part)
    return out


def _apply_list(kind, objs, part):
    gone = {_hkey(k) for k in part.get("del", ())}
    by_key = {}
    order = []
    for o in objs:
        k = _hkey(key_of(kind, o))
        if k in gone:
            continue
        by_key[k] = o
        order.append(k)
    for entry in part.get("set", ()):
        k = _hkey(key_of(kind, entry))
        o = dict(by_key[k])
        for f, v in entry.items():
            if f != "~":
                o[f] = copy.deepcopy(v)
        for f in entry.get("~", ()):
            o.pop(f, None)
        by_key[k] = o
    for o in part.get("add", ()):
        k = _hkey(key_of(kind, o))
        by_key[k] = copy.deepcopy(o)
        order.append(k)
    if "order" in part:
        order = [_hkey(k) for k in part["order"]]
    return [by_key[k] for k in order]
