"""Потоки сервиса обучения (tools/ai_service.py), которые не учат сеть, а меряют игру. Каждый — кусками по
времени, копит итоги в файл и продолжает с места остановки; отчёт строится по всему накопленному.

    tournament — турнир ботов на правилах (hard против hard, все пары героев по кругу): кто выигрывает и почему
                 (отчёт лаборатории duel/lab.py: пары героев, камбэки, снежный ком, экономика, артефакты);
    item       — «цена вещи»: партия без подарка и SERVICE_GIFTS партий с тем же началом, где одной стороне в
                 момент SERVICE_GRANT_AT дарят вещь — арт её героя или снаряжение (по кругу); насколько вещь
                 поднимает долю побед. Это причина, а не совпадение: «у кого больше шмота» само по себе
                 ничего не доказывает — больше покупает тот, кто и так выигрывает.

    .venv/bin/python tools/service_lab.py tournament --dir ai_runs/service/g3 --minutes 15
    .venv/bin/python tools/service_lab.py item --dir ai_runs/service/g3 --minutes 15
    .venv/bin/python tools/service_lab.py report --dir ai_runs/service/g3     # разделы отчёта в stdout

Сервис зовёт это сам; руками — только для отладки.
"""
import argparse
import json
import math
import os
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from duel import lab  # noqa: E402
from duel.config import GEAR_ITEMS, SERVICE_GIFTS, SERVICE_GRANT_AT, SERVICE_LAB_LEVEL  # noqa: E402

LIMIT = 900.0                     # партия не дольше, с (как в лаборатории)
BATCH = 24                        # партий за заход: между заходами — проверка времени и запись


def rows(path):
    try:
        return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def append(path, results):
    with open(path, "a", encoding="utf-8") as f:
        for r in results:
            r.pop("recorder", None)
            r.pop("match", None)
            r.pop("entry", None)
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")


def spec():
    return [SERVICE_LAB_LEVEL, "hero"]


def hero_pairs():
    """Все упорядоченные пары игровых героев (каждый с каждым и за обе стороны) — 30 штук."""
    from duel.heroes import PLAYABLE_HEROES
    return [(a, b) for a in PLAYABLE_HEROES for b in PLAYABLE_HEROES if a != b]


def tournament_jobs(done, n):
    """n партий, продолжая с done-й: пары героев по кругу, зёрна — по номеру партии (заново не повторяются)."""
    pairs = hero_pairs()
    return [{"seed": 700000 + done + i, "heroes": pairs[(done + i) % len(pairs)], "blue": spec(), "red": spec(),
             "set": [], "limit": LIMIT, "tag": "tournament", "mode": "1v1", "lives": 1} for i in range(n)]


def gifts(hero):
    """Что можно подарить магу героя: арты его магазина и снаряжение."""
    from duel.items import is_cast
    from duel.rules.economy import shop_items
    return [k for k in shop_items(hero)["land"] if is_cast(k)] + list(GEAR_ITEMS)


def item_jobs(done, n):
    """Группы: партия без подарка и SERVICE_GIFTS с подарком — одно зерно и пара. Круг — все пары; на следующем
    круге одаривают другую сторону, через круг — следующие вещи: со временем каждая вещь каждого героя."""
    pairs = hero_pairs()
    size = 1 + SERVICE_GIFTS
    out = []
    k = done // size
    while len(out) < n:
        rnd = k // len(pairs)
        heroes = pairs[k % len(pairs)]
        to = ("blue", "red")[rnd % 2]
        kinds = gifts(heroes[0] if to == "blue" else heroes[1])
        base = {"seed": 800000 + k, "heroes": heroes, "blue": spec(), "red": spec(), "set": [], "limit": LIMIT,
                "mode": "1v1", "lives": 1}
        out.append({**base, "tag": "base", "grant": None})
        for g in range(SERVICE_GIFTS):
            kind = kinds[(SERVICE_GIFTS * (rnd // 2) + g) % len(kinds)]
            out.append({**base, "tag": kind, "grant": {"at": SERVICE_GRANT_AT, "to": to, "do": "give", "kind": kind}})
        k += 1
    return out


def stream(kind, folder, minutes, workers):
    path = Path(folder) / f"{kind}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    t_end = time.time() + minutes * 60
    lab._ctl["progress"] = lambda *a: None
    played = 0
    while time.time() < t_end:
        done = len(rows(path))
        jobs = tournament_jobs(done, BATCH) if kind == "tournament" else item_jobs(done, BATCH)
        try:
            res = lab.run(jobs, workers)
        except KeyboardInterrupt:
            break
        if kind == "item":                             # run — без порядка: группа подряд, первой — без подарка
            res.sort(key=lambda r: (r["seed"], r.get("grant") is not None))
        append(path, res)
        played += len(res)
        print(f"{kind}: партий {done + len(res)} (за этот кусок {played})", flush=True)
    return played


# ------------------------------------------------------------------ отчёт

def ci(p, n):
    return 1.96 * math.sqrt(max(p * (1 - p), 1e-9) / n) if n else 1.0


def tournament_report(folder, out):
    rs = rows(Path(folder) / "tournament.jsonl")
    if not rs:
        out.append("турнир ботов: партий ещё нет")
        return
    lines = []
    old = lab._say[0]
    lab._say[0] = lambda *a: lines.append(" ".join(str(x) for x in a))
    try:
        lab.report(rs, f"турнир ботов на правилах ({SERVICE_LAB_LEVEL} против {SERVICE_LAB_LEVEL})")
    finally:
        lab._say[0] = old
    import re
    named = []
    for x in lines:                               # артефакты — игровыми названиями, а не внутренними
        m = re.match(r"^(\s+)([a-z_]+)(\s+)(.*)$", x)
        if m and item_name(m[2]) != m[2]:
            x = f"{m[1]}{item_name(m[2]):18} {m[4]}"
        named.append(x)
    out.append("\n".join(named))


def item_name(kind):
    """Название вещи, как в игре (английское)."""
    if not hasattr(item_name, "names"):
        try:
            item_name.names = json.loads((Path(__file__).resolve().parent.parent / "assets" / "lang" / "en.json")
                                         .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            item_name.names = {}
    return item_name.names.get(f"item.{kind}", kind)


def item_report(folder, out):
    """По каждой вещи: доля побед одарённой стороны с подарком и в тех же партиях без него."""
    groups = {}
    for r in rows(Path(folder) / "item.jsonl"):
        groups.setdefault(r["seed"], []).append(r)
    stat = {}                       # вещь -> [побед с подарком, побед без, партий, герой, применений, ранг выше]
    early = total = 0
    for rs in groups.values():
        base = next((r for r in rs if not r.get("grant")), None)
        if base is None:
            continue
        for r in rs:
            g = r.get("grant")
            if not g:
                continue
            total += 1
            if base["length"] < (r.get("gift") or {}).get("at", g["at"]) or not r.get("gift"):
                early += 1                          # кончилась до подарка — ничего не говорит
                continue
            hero = r["heroes"][0] if g["to"] == "blue" else r["heroes"][1]
            s = stat.setdefault(g["kind"], [0, 0, 0, hero, 0, 0])
            s[0] += r["winner"] == g["to"]
            s[1] += base["winner"] == g["to"]
            s[2] += 1
            s[4] += r.get("used", {}).get(g["to"], {}).get(g["kind"], 0)
            s[5] += r["gift"].get("how") != "new"
    out.append(f"цена вещи: одной стороне на {SERVICE_GRANT_AT:.0f}-й секунде дарят вещь; сравнение — та же партия "
               f"без подарка (боты {SERVICE_LAB_LEVEL}). Партий с подарком {total}"
               + (f", из них {early} кончились до подарка — не в счёт" if early else ""))
    if not stat:
        out.append("  данных ещё нет")
        return
    out.append("  вещь (герой): побед с подарком → без, разница ± разброс; партий; применений за партию "
               "(0 — бот вещью не пользуется: цифра ничего не говорит о вещи); у скольких уже была (ранг выше)")
    for kind, (w, b, n, hero, used, had) in sorted(stat.items(), key=lambda x: -(x[1][0] - x[1][1]) / x[1][2]):
        p, q = w / n, b / n
        err = 1.96 * math.sqrt(max(p * (1 - p) + q * (1 - q), 0.25) / n)
        mark = "  ← заметно" if n >= 20 and abs(p - q) > err else ""
        out.append(f"  {item_name(kind):18} ({hero:5}): {100 * p:3.0f}% → {100 * q:3.0f}%, {100 * (p - q):+4.0f}% ± "
                   f"{100 * err:.0f}%; n={n}"
                   + ("" if kind in GEAR_ITEMS else f"; применений {used / n:.1f}; уже была {had}") + mark)


def ai_report(run_dir, out, title):
    rs = rows(Path(run_dir) / "eval.jsonl")
    if not rs:
        out.append(f"игра ИИ ({title}): проверочных партий ещё нет")
        return
    last = max(r["update"] for r in rs)
    cur = [r for r in rs if r["update"] == last and not str(r.get("level", "")).startswith("net:")]
    n = len(cur)
    wins = sum(r["result"] == "win" for r in cur)
    out.append(f"игра ИИ ({title}), последняя проверка — после {last} обновлений: {wins} побед из {n}, "
               f"длина партии {sum(r['length'] for r in cur) / max(1, n) / 60:.1f} мин")
    for who in ("ai", "bot"):
        bought, casts = Counter(), Counter()
        earned = spent = level = 0.0
        for r in cur:
            s = r[who]
            bought.update({b[0] for b in s.get("bought", [])})
            casts.update(c[0] for c in s.get("casts", []))
            earned += s.get("earned", 0)
            spent += s.get("spent", 0)
            level += s.get("level", 0)
        name = "ИИ" if who == "ai" else "бот"
        out.append(f"  {name}: заработал {earned / n:.0f}, потратил {spent / n:.0f}, уровень к концу {level / n:.1f}; "
                   f"покупает (доля партий): " + ", ".join(f"{k} {v / n:.0%}" for k, v in bought.most_common(6))
                   + "; кастов за партию: " + ", ".join(f"{k} {v / n:.1f}" for k, v in casts.most_common(5)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("tournament", "item", "report"))
    ap.add_argument("--dir", required=True)
    ap.add_argument("--minutes", type=float, default=15)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args(argv)
    if a.mode == "report":
        out = []
        item_report(a.dir, out)
        out.append("")
        tournament_report(a.dir, out)
        print("\n".join(out))
        return 0
    stream(a.mode, a.dir, a.minutes, a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
