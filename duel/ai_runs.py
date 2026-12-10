"""Прогоны обучения ИИ: запуск отдельным процессом, состояние, остановка, проверочные партии и их статистика.

Прогон — папка ai_runs/<имя>/ (в гит не попадает):

    run.json        паспорт: параметры, версия игры, коммит, подменённые числа, когда начат, pid
    status.json     состояние — обновляется по ходу: идёт / остановлен / закончен, обновлений, партий, побед
    log.csv         кривая обучения (строка на обновление сети)
    out.log         вывод процесса
    STOP            появился — прогон доучивает текущий шаг, сохраняет сеть и выходит
    net.json        сеть (тот же формат, что assets/ai/*.json)
    eval.jsonl      проверочные партии: строка на партию — итог и статистика (см. play_eval)
    eval/<имя>-uNNNN/   повторы проверочных партий (экран «Повторы» показывает их отдельно от обычных)

Процесс не зависит от игры: игру можно закрыть, перезапустить, играть — прогон считает дальше.
Аддон «Тренировка ИИ» (duel/addons_builtin/training.py) — запуск, список, остановка, отчёт.
"""
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "ai_runs"
TRAIN = ROOT / "tools" / "ai_train.py"
HEARTBEAT = 120.0                      # статус старше этого при «идёт» — процесс, видимо, умер


def run_dir(name):
    return RUNS / name


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def pid_alive(pid):
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
    except (OSError, ValueError):
        return False
    return True


def state(name):
    """Паспорт и состояние прогона: {"name", "run", "status", "alive"}; alive — процесс жив."""
    d = run_dir(name)
    run = read_json(d / "run.json", {}) or {}
    status = read_json(d / "status.json", {}) or {}
    alive = status.get("state") == "running" and pid_alive(run.get("pid")) \
        and time.time() - status.get("at", 0) < HEARTBEAT + 60 * float(run.get("eval_minutes", 10))
    return {"name": name, "run": run, "status": status, "alive": alive}


def list_runs():
    """Все прогоны, новые первыми."""
    try:
        dirs = [p for p in RUNS.iterdir() if p.is_dir() and (p / "run.json").exists()]
    except OSError:
        return []
    dirs.sort(key=lambda p: (read_json(p / "run.json", {}) or {}).get("started", 0), reverse=True)
    return [state(p.name) for p in dirs]


def start(name, hero, minutes, sets=(), extra=()):
    """Запустить обучение отдельным процессом (переживает закрытие игры). Возвращает Popen."""
    d = run_dir(name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "STOP").unlink(missing_ok=True)
    argv = [sys.executable, str(TRAIN), "--name", name, "--minutes", str(minutes)]
    if hero:
        argv += ["--hero", hero]
    for s in sets:
        argv += ["--set", s]
    argv += list(extra)
    out = open(d / "out.log", "a", encoding="utf-8")
    kw = {"start_new_session": True} if os.name != "nt" else {
        "creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)}
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    return subprocess.Popen(argv, cwd=str(ROOT), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            env=env, **kw)


def stop(name):
    """Попросить прогон остановиться: он доучит шаг, сохранит сеть и выйдет."""
    (run_dir(name) / "STOP").write_text(str(time.time()), encoding="utf-8")


def stop_requested(name):
    return (run_dir(name) / "STOP").exists()


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def git_dirty():
    try:
        return bool(subprocess.run(["git", "status", "--porcelain", "-uno"], cwd=str(ROOT), capture_output=True,
                                   text=True, timeout=5).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------------ проверочная партия (в рабочем процессе)

class Tracker:
    """Статистика партии по событиям матча: фарм, покупки, касты (где и когда), мана, позиции, урон по источникам.
    Звать step(events) после каждого шага матча; итог — result(pid)."""

    def __init__(self, m):
        from .match import STEP
        self.m = m
        self.st = {p.id: {"zones": Counter(), "kills": 0, "bought": [], "sold": [], "casts": [],
                          "no_mana": 0, "burns": 0, "dmg_by": Counter(), "mana_sum": 0.0, "samples": 0,
                          "farm_at": {}, "grid": Counter()} for p in m.players}
        self.every = int(1.0 / STEP)
        self.tick = 0
        self.hp = {p.id: p.hp for p in m.players}

    def step(self, events):
        from .entities import zone_at
        m, st = self.m, self.st
        t = round(m.match_time, 1)
        for ev in events:
            kind = ev[0]
            if kind == "money" and len(ev) > 3 and ev[3] == "kill" and ev[1] in st:
                st[ev[1]]["kills"] += 1
            elif kind == "buy" and ev[1] in st:
                st[ev[1]]["bought"].append([ev[2], t])
            elif kind == "sold_cast" and ev[1] in st:
                st[ev[1]]["sold"].append([ev[2], t])
            elif kind == "no_mana" and ev[1] in st:
                st[ev[1]]["no_mana"] += 1
            elif kind == "land_burn" and ev[1] in st:
                st[ev[1]]["burns"] += 1
        for p in m.players:
            s = st[p.id]
            used = m.stats[p.id]["used"]
            if sum(used.values()) > len(s["casts"]):     # новые касты — с местом и временем
                seen = Counter(k for k, *_ in s["casts"])
                for k, n in used.items():
                    for _ in range(n - seen.get(k, 0)):
                        s["casts"].append([k, t, round(p.x), round(p.y), zone_kind(zone_at(p.x, p.y), p.team)])
            lost = self.hp[p.id] - p.hp
            if lost > 0:
                s["dmg_by"][damage_source(m, p)] += lost
            self.hp[p.id] = p.hp
        if self.tick % self.every == 0:
            for p in m.players:
                s = st[p.id]
                s["zones"][zone_kind(zone_at(p.x, p.y), p.team)] += 1
                s["grid"][f"{int(p.x // 100)},{int(p.y // 100)}"] += 1
                s["mana_sum"] += getattr(p, "mana", 0)
                s["samples"] += 1
                s["farm_at"][int(m.match_time // 60) + 1] = m.stats[p.id]["earned"]
        self.tick += 1

    def result(self, pid):
        m, s = self.m, self.st[pid]
        p = m.player(pid)
        return {"hero": p.hero,
                "hp": max(0, p.hp), "level": p.level, "kills": s["kills"],
                "earned": m.stats[pid]["earned"], "spent": m.stats[pid]["spent"], "money": p.money,
                "bought": s["bought"], "sold": s["sold"], "casts": s["casts"], "no_mana": s["no_mana"],
                "burns": s["burns"], "dmg_taken": dict(s["dmg_by"]),
                "zones": {k: round(v / max(1, s["samples"]), 3) for k, v in s["zones"].items()},
                "grid": dict(s["grid"]), "mana_avg": round(s["mana_sum"] / max(1, s["samples"]), 1),
                "max_mana": p.max_mana, "farm_at": s["farm_at"], "items": [k for k in p.inventory.kinds() if k],
                "gear": list(p.inventory.gear)}


def play_eval(job):
    """Проверочная партия: ИИ (сеть из job["net"], без случайности) против бота на правилах job["level"].
    Итог — статистика за ИИ и за бота; повтор — в job["save_dir"]. Всё, что знаем о партии, — из событий матча."""
    from . import tuning
    from .ai_env import AiBot, MAX_TIME
    from .ai_policy import load
    from .brain import SmartBot
    from .commands import Command
    from .lab import compact
    from .match import STEP, Match
    from .replay import Recorder, summary as replay_summary

    undo = tuning.apply(tuning.parse(job.get("set")))
    try:
        hero, foe_hero, side = job["hero"], job["foe"], job["side"]
        other = "red" if side == "blue" else "blue"
        m = Match(seed=job["seed"], heroes={side: hero, other: foe_hero})
        ai = AiBot(m, side, "normal", job["seed"] * 7 + 1, policy=fast_policy(job["net"], load))
        bot = SmartBot(m, other, job.get("level", "hard"), job["seed"] * 7 + 2)
        bots = {side: ai, other: bot}
        rec = Recorder(m, "lab", players={side: f"AI {job['run']}", other: f"bot {job.get('level', 'hard')}"},
                       tuning=list(job.get("set") or []))
        tr = Tracker(m)
        for _ in range(int(job.get("max_time", MAX_TIME) / STEP)):
            commands = {pid: compact(Command(*b.act())) for pid, b in bots.items()}
            rec.tick(commands)
            tr.step(m.step(STEP, commands))
            if m.winner:
                break
        w = getattr(m.winner, "id", m.winner)
        result = "win" if w == side else "loss" if w == other else "draw"
        saved = None
        if job.get("save_dir"):
            path = rec.save(job["save_dir"], m, sub="", keep=0)
            if path:
                saved = {"replay": path.name, "entry": replay_summary(rec.data(m))}
        out = {"run": job["run"], "update": job["update"], "hero": hero, "foe": foe_hero, "side": side,
               "seed": job["seed"], "level": job.get("level", "hard"), "result": result,
               "length": round(m.match_time, 1), "set": list(job.get("set") or [])}
        out["ai"], out["bot"] = tr.result(side), tr.result(other)
        if saved:
            out["replay"] = saved["replay"]
            out["entry"] = saved["entry"]
        return out
    finally:
        undo()


_policies = {}


def fast_policy(path, load):
    """Сеть для проверки: на numpy (в разы быстрее чистого Python), без numpy — обычная из ai_policy."""
    if path in _policies:
        return _policies[path]
    try:
        import numpy as np
    except ImportError:
        _policies[path] = load(path)
        return _policies[path]
    data = read_json(path)

    class NumpyPolicy:
        layers = [(np.array(layer["w"]), np.array(layer["b"])) for layer in data["layers"]]
        g = (np.array(data["goal_head"]["w"]), np.array(data["goal_head"]["b"]))
        i = (np.array(data["item_head"]["w"]), np.array(data["item_head"]["b"]))

        def act(self, obs, goal_mask, item_mask, temperature=0.0):
            x = np.asarray(obs[:self.layers[0][0].shape[1]], dtype=float)   # новые входы — в хвосте: старой сети не нужны
            for w, b in self.layers:
                x = np.tanh(w @ x + b)
            g = self.g[0] @ x + self.g[1]
            it = self.i[0] @ x + self.i[1]
            g[~np.asarray(goal_mask)] = -1e9
            it[~np.asarray(item_mask)] = -1e9
            return int(g.argmax()), int(it.argmax())

    _policies[path] = NumpyPolicy()
    return _policies[path]


def zone_kind(zone, team):
    """Зона глазами мага: своя / чужая / центр / нейтральная."""
    if zone == team:
        return "own"
    if zone == "mixed":
        return "center"
    if zone in ("blue", "red"):
        return "foe"
    return "neutral"


def damage_source(m, p):
    """Чем, скорее всего, ранили мага в этот такт (для разбивки урона): земля, мобы или соперник."""
    if m.danger(p)[0] > 0:
        return "land"
    if any(x.alive and x.target is p and math.hypot(x.x - p.x, x.y - p.y) < 160 for x in m.mobs):
        return "mobs"
    return "foe"


# ------------------------------------------------------------------ отчёт

def read_evals(name):
    out = []
    try:
        with open(run_dir(name) / "eval.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def report(name):
    """Отчёт прогона строками: паспорт, состояние, динамика побед по проверкам, статистика последней проверки."""
    s = state(name)
    run, st = s["run"], s["status"]
    lines = [f"прогон {name}: герой {run.get('hero') or 'любой'}, версия {run.get('version', '?')}"
             f" ({run.get('commit', '?')}{' + правки' if run.get('dirty') else ''})"]
    if run.get("set"):
        lines.append("подменено: " + " ".join(run["set"]))
    state_ru = {"running": "идёт", "stopped": "остановлен", "finished": "закончен"}.get(st.get("state"), "?")
    if st.get("state") == "running" and not s["alive"]:
        state_ru = "прервался"
    if st.get("phase") and s["alive"]:
        share = st.get("phase_share")
        lines.append(f"этап: {st['phase']}" + (f" — {100 * share:.0f}%" if share is not None else ""))
    lines.append(f"{state_ru}: обновлений {st.get('updates', 0)}, партий {st.get('games', 0)}, "
                 f"{st.get('minutes', 0):.0f} мин, соперник в обучении {st.get('opponent', '?')}, "
                 f"побед в обучении {100 * st.get('win', 0):.0f}%")
    tail = log_tail(name)
    evals = read_evals(name)
    if not evals:
        lines += ["", "проверок ещё не было", "", "последние строки вывода:"] + tail
        return lines
    by_update = defaultdict(list)
    for e in evals:
        by_update[e["update"]].append(e)
    foes = sorted({e["foe"] for e in evals})
    lines += ["", "ДИНАМИКА — побед ИИ над сильным ботом, % (проверка = после стольких обновлений);"
                  " всего — победы/ничьи/поражения",
              "обновл.  " + "".join(f"{f[:7]:>8}" for f in foes) + "         всего  длит."]
    for u in sorted(by_update):
        es = by_update[u]
        row = f"{u:>7}  "
        for f in foes:
            fe = [e for e in es if e["foe"] == f]
            row += f"{_pct(fe):>8}" if fe else f"{'—':>8}"
        wdl = "/".join(str(sum(e["result"] == k for e in es)) for k in ("win", "draw", "loss"))
        row += f"{wdl:>14}  {sum(e['length'] for e in es) / len(es):4.0f}с"
        lines.append(row)
    last = by_update[max(by_update)]
    lines += ["", f"ПОСЛЕДНЯЯ ПРОВЕРКА (обновление {max(by_update)}, партий {len(last)}) — ИИ / бот"]
    for who in ("ai", "bot"):
        lines += _side_report(who, last)
    lines += ["", "последние строки вывода:"] + tail
    return lines


def log_tail(name, n=8):
    try:
        with open(run_dir(name) / "out.log", encoding="utf-8", errors="replace") as f:
            return ["  " + line.rstrip() for line in f.readlines()[-n:]]
    except OSError:
        return []


def _pct(es):
    n = len(es)
    w = sum(e["result"] == "win" for e in es)
    return f"{100 * w / n:.0f}" if n else "—"


def _avg(vals):
    vals = list(vals)
    return sum(vals) / len(vals) if vals else 0.0


def _side_report(who, es, name=None):
    name = name or {"ai": "ИИ", "bot": "бот"}[who]
    sides = [e[who] for e in es]
    out = [f"  {name}: мобов {_avg(s['kills'] for s in sides):.1f}, заработал {_avg(s['earned'] for s in sides):.0f},"
           f" уровень {_avg(s['level'] for s in sides):.1f}, мана в среднем {_avg(s['mana_avg'] for s in sides):.0f},"
           f" жжений {_avg(s['burns'] for s in sides):.1f}, не хватило маны {_avg(s['no_mana'] for s in sides):.1f}"]
    farm = defaultdict(list)
    for s in sides:
        for minute, v in s["farm_at"].items():
            farm[int(minute)].append(v)
    if farm:
        out.append("    заработано к минуте: " + ", ".join(f"{k}: {_avg(v):.0f}" for k, v in sorted(farm.items())))
    zones = Counter()
    for s in sides:
        zones.update(s["zones"])
    if zones:
        out.append("    где стоит: " + ", ".join(f"{k} {100 * v / len(sides):.0f}%" for k, v in zones.most_common()))
    bought = Counter(k for s in sides for k, _ in s["bought"])
    if bought:
        out.append("    покупки (на партию): " + ", ".join(f"{k} {v / len(sides):.1f}" for k, v in bought.most_common(10)))
    casts = Counter(k for s in sides for k, *_ in s["casts"])
    if casts:
        out.append("    касты (на партию): " + ", ".join(f"{k} {v / len(sides):.1f}" for k, v in casts.most_common(10)))
        where = Counter(c[4] for s in sides for c in s["casts"])
        out.append("    где кастует: " + ", ".join(f"{k} {100 * v / sum(where.values()):.0f}%" for k, v in where.most_common()))
    dmg = Counter()
    for s in sides:
        dmg.update(s["dmg_taken"])
    if dmg:
        out.append("    получил урона (на партию): " + ", ".join(f"{k} {v / len(sides):.0f}" for k, v in dmg.most_common()))
    return out


def human_games(net=None, since=None, last=None):
    """Партии человека против ИИ из папки повторов игры: пересчитать каждую и собрать статистику (Tracker).
    net — имя сети (ai:имя), None — любая; since — "ЧЧ:ММ" сегодня или "ГГГГММДД-ЧЧММ" (старые записи без
    отметки «кто за кого» — тоже: красный считается ботом); last — только последние столько."""
    import gzip
    from .replay import Player, folder
    files = sorted(folder().glob("*.json.gz"))
    if since:
        stamp = since if "-" in since else time.strftime("%Y%m%d-") + since.replace(":", "")
        files = [f for f in files if f.name[:13] >= stamp.replace(":", "")[:13]]
    out = []
    for f in files:
        try:
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if data.get("mode") != "test":
            continue
        players = data.get("players") or {}
        bot = players.get("red", "bot ?" if since else "")
        if not bot.startswith("bot ") or (players and players.get("blue") != "human"):
            continue
        level = bot[4:]
        if net and level not in (net, f"ai:{net}"):
            continue
        if not since and not level.startswith("ai:"):
            continue
        player = Player(data)
        tr = Tracker(player.match)
        while not player.done:
            tr.step(player.step())
        m = player.match
        player.close()
        w = getattr(m.winner, "id", m.winner)
        rec = data.get("result") or {}
        want = rec.get("winner")
        out.append({"file": f.name, "net": level, "result": "win" if w == "red" else "loss" if w == "blue" else "draw",
                    "length": round(m.match_time, 1), "same": w == want and abs(m.match_time - rec.get("time", m.match_time)) < 1,
                    "ai": tr.result("red"), "bot": tr.result("blue")})
    return out[-last:] if last else out


def human_report(games):
    """Текст: каждая партия строкой и сводка ИИ / человек."""
    if not games:
        return ["партий против ИИ не нашёл"]
    lines = [f"ПАРТИИ ЧЕЛОВЕКА ПРОТИВ ИИ: {len(games)}  (ИИ: побед/ничьих/поражений "
             + "/".join(str(sum(g["result"] == k for g in games)) for k in ("win", "draw", "loss")) + ")", ""]
    for g in games:
        a, h = g["ai"], g["bot"]
        res = {"win": "ИИ выиграл", "loss": "ты выиграл", "draw": "ничья"}[g["result"]]
        warn = "" if g["same"] else "  (!) пересчёт разошёлся с записью"
        lines.append(f"{g['file'][:15]}  ты {h['hero']:<6} против ИИ {a['hero']:<6} ({g['net']}): {res}, "
                     f"{g['length']:.0f} с{warn}")
        for name, s in (("    ИИ", a), ("    ты", h)):
            casts = Counter(k for k, *_ in s["casts"])
            lines.append(f"{name}: мобов {s['kills']}, заработал {s['earned']}, ур. {s['level']}, "
                         f"мана ср. {s['mana_avg']:.0f}/{s['max_mana']}, кастов {len(s['casts'])}"
                         + (f" ({', '.join(f'{k} {v}' for k, v in casts.most_common())})" if casts else "")
                         + f", не хватило маны {s['no_mana']}, жжений {s['burns']}")
    lines += ["", "СВОДКА"]
    lines += _side_report("ai", games, "ИИ")
    lines += _side_report("bot", games, "ты")
    return lines


def eval_folders():
    """Папки повторов проверочных партий всех прогонов, новые первыми (для экрана «Повторы»)."""
    out = []
    try:
        for d in RUNS.iterdir():
            ev = d / "eval"
            if ev.is_dir():
                out += [p for p in ev.iterdir() if p.is_dir()]
    except OSError:
        pass
    return sorted(out, key=lambda p: p.stat().st_mtime, reverse=True)
