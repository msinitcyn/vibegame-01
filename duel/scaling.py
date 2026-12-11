"""Рост чисел кастов с уровнем хозяина — прозрачно, по правилам из config.CAST_GROWTH.

Правило задаётся у константы баланса (ROCKET_DAMAGE, HOLY_DPS…): одно и то же число растёт одинаково, где бы
его ни применяли, и экран выбора показывает и само число, и его рост. Два вида:
  {"add": 0.5}            — линейно: +0.5 за каждый уровень после 1-го;
  {"pct": 5}              — экспонента: ×1.05 за уровень;
  "every": N              — прибавка не каждый уровень, а раз в N уровней;
  "max": M                — потолок: и линия, и экспонента выходят на плато.
Чего нет в CAST_GROWTH — с уровнем не меняется.
"""
from . import config


def rule(name):
    return config.CAST_GROWTH.get(name) if isinstance(name, str) else None


def steps(spec, level):
    """Сколько раз уже сработал прирост на этом уровне."""
    return max(0, int(level) - 1) // max(1, spec.get("every", 1))


def scaled(name, level=1):
    """Число константы name на уровне level (с ростом и потолком)."""
    base = getattr(config, name)
    spec = rule(name)
    if not spec:
        return base
    k = steps(spec, level)
    v = base + spec["add"] * k if "add" in spec else base * (1 + spec.get("pct", 0) / 100) ** k
    if "max" in spec:
        v = min(v, spec["max"])
    return round(v, 2)


def of(name, owner):
    """Число константы для каста хозяина owner (маг, двойник, призыв — по уровню мага)."""
    level = getattr(owner, "level", None)
    if level is None:
        level = getattr(getattr(owner, "owner", None), "level", 1) or 1
    return scaled(name, level)


def growth_text(name, per="lvl"):
    """Как растёт: «+0.5/lvl, max 20», «+1 / 5 lvl», «+5%/lvl, max 12» — пусто, если не растёт."""
    spec = rule(name)
    if not spec:
        return ""
    every = spec.get("every", 1)
    step = f"/{per}" if every == 1 else f" / {every} {per}"
    if "add" in spec:
        text = f"+{spec['add']:g}{step}"
    else:
        text = f"+{spec['pct']:g}%{step}"
    if "max" in spec:
        text += f", max {spec['max']:g}"
    return text
