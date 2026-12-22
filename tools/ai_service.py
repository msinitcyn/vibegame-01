"""Сервис обучения ИИ — «чёрный ящик»: запустил, когда машина свободна, остановил Ctrl+C.

    .venv/bin/python tools/ai_service.py            # работать (продолжает с того места, где остановились)
    .venv/bin/python tools/ai_service.py --status   # что сделано и что идёт

Что делать — tools/ai_service.json (его ведёт Claude; пользователь только запускает и останавливает).
Потоки (streams) — по кругу кусками; любой час работы одинаково ценен. Отчёт — ai_runs/service/<поколение>/report.md.
  ppo        — обучение ИИ по учебному плану (ppo.plan): задания по порядку — кто учится, против кого, на каких
               артах, цель (доля побед на проверке против hard); задание учится, пока не возьмёт цель или не
               застрянет (stuck проверок подряд без улучшения), тогда следующее; новое задание того же героя
               начинает с сети прошлого (--init), первое — с подражания; нет оценщика — поток пропускается;
  data       — сбор партий ботов на правилах для оценщика (tools/position_data.py), пока их меньше position.games;
  tournament — турнир ботов на правилах: кто выигрывает и почему (tools/service_lab.py);
  item       — «цена вещи»: насколько подарок арта или снаряжения поднимает долю побед (tools/service_lab.py).
Оценщик (tools/position_train.py) — вне очереди: данных не меньше position.min_games, а оценщика нет или
данных стало больше на position.retrain_growth.
Круг «оценщик ⇄ бот»: партии, которые ИИ-бот играет в PPO, пишутся в данные оценщика (--record-position);
после кванта PPO данных прибавилось — оценщик доучивается на смеси (партии ботов на правилах и ИИ, у ИИ вес
больше), и следующий квант бот учится уже по нему. Оценщик учится на настоящих исходах партий: если бот научился
«обманывать» его, новые партии это исправят. Награда бота — и за настоящую победу (±1).

Поколение (generation) — всё своё: данные ai_runs/position/<поколение>, оценщик assets/ai/position-<поколение>.json,
прогоны ai_runs/<поколение>-<герой>, состояние и журнал ai_runs/service/<поколение>/. Новое поколение начинает с нуля.
После каждого этапа оценщик и лучшие сети героев копируются в assets/ai/<publish>.json — их видит игра.

Ctrl+C: этап сохраняет сделанное (сбор — сыгранные партии, PPO — контрольную точку и итоговую проверку; ещё раз
Ctrl+C — без проверки), сервис записывает, сколько кванта прошло, и выходит. Следующий запуск дорабатывает остаток.
Этапы — отдельные процессы с nice; ядра — все, кроме одного (workers: "auto"). Второй экземпляр не запустится.
"""
import argparse
import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "tools" / "ai_service.json"
RUNS = ROOT / "ai_runs"
AI_DIR = ROOT / "assets" / "ai"
PYTHON = sys.executable
TICK = 60.0                    # раз в столько секунд — учёт кванта в состоянии (обрыв теряет не больше)
STREAMS = ("ppo", "data", "tournament", "item")   # потоки работы сервиса (по кругу, кусками)
PROGRESS_EVERY = 600.0         # раз в столько секунд — строка в консоль «работаю, вот последнее», чтобы было видно, что жив
# строки вывода этапа, которые сразу показываем в консоли (итоги, а не каждое обновление)
NEWS = ("проверка против", "подражание:", "продолжаю", "Traceback", "Error", "ошибка", "плато", "самоигра",
        "оценщик →", "данные ")


# ------------------------------------------------------------------ конфиг и пути

def load_config(path=CONFIG):
    """Конфиг с проверкой полей: ошибка — ValueError с понятным текстом."""
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{path}: не читается ({e})")
    need = {"generation": str, "position": dict, "ppo": dict, "streams": list}
    for key, kind in need.items():
        if not isinstance(cfg.get(key), kind):
            raise ValueError(f"{path}: нет поля {key} ({kind.__name__})")
    pos, ppo = cfg["position"], cfg["ppo"]
    for key in ("games", "retrain_growth"):
        if not isinstance(pos.get(key), (int, float)):
            raise ValueError(f"{path}: position.{key} — число")
    if not isinstance(ppo.get("plan"), list):
        raise ValueError(f"{path}: ppo.plan — список заданий")
    names = set()
    for t in ppo["plan"]:
        if not isinstance(t, dict) or not all(isinstance(t.get(k), str) for k in ("name", "hero", "title")) \
                or not isinstance(t.get("goal"), (int, float)):
            raise ValueError(f"{path}: у задания в ppo.plan нужны name, hero, title (строки) и goal (число)")
        if t["name"] in names:
            raise ValueError(f"{path}: задание {t['name']} в плане дважды")
        names.add(t["name"])
    for s in cfg["streams"]:
        if not isinstance(s, dict) or s.get("kind") not in STREAMS or not isinstance(s.get("minutes"), (int, float)):
            raise ValueError(f"{path}: поток в streams — {{kind: {'|'.join(STREAMS)}, minutes: число}}")
    return cfg


def workers(cfg):
    w = cfg.get("workers", "auto")
    return max(1, (os.cpu_count() or 2) - 1) if w == "auto" else max(1, int(w))


class Paths:
    """Где что лежит у поколения (runs и ai — подменяются в тестах)."""

    def __init__(self, gen, runs=RUNS, ai=AI_DIR):
        self.gen, self.runs, self.ai = gen, Path(runs), Path(ai)
        self.home = self.runs / "service" / gen
        self.state = self.home / "state.json"
        self.log = self.home / "service.log"
        self.lock = self.runs / "service" / "lock"
        self.data = self.runs / "position" / gen
        self.evaluator = self.ai / f"position-{gen}.json"
        self.report = self.data / f"report-position-{gen}" / "report.txt"

    def run(self, hero):
        return f"{self.gen}-{hero}"

    def best(self, hero):
        return self.ai / f"{self.run(hero)}-best.json"


# ------------------------------------------------------------------ состояние

def load_state(paths):
    try:
        return json.loads(paths.state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"current": None, "task": 0, "results": {}, "trained_on": 0, "tasks": {}, "last": None, "failures": 0}


def save_state(paths, state):
    """Атомарно: временный файл и замена — обрыв посреди записи не портит прежнее состояние."""
    paths.home.mkdir(parents=True, exist_ok=True)
    tmp = paths.state.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, paths.state)


def data_games(paths):
    """Сколько партий собрано для оценщика (номера партий из всех кусков)."""
    import numpy as np
    seen = set()
    for f in sorted(glob.glob(str(paths.data / "data-*.npz"))):
        try:
            with np.load(f) as z:
                seen.update(int(g) for g in np.unique(z["game"]))
        except (OSError, ValueError, KeyError):
            continue
    return len(seen)


# ------------------------------------------------------------------ замок

def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def take_lock(paths):
    """Замок одного экземпляра: занят живым процессом — False; замок мёртвого — перехватить."""
    paths.lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        pid = int(paths.lock.read_text().strip())
    except (OSError, ValueError):
        pid = 0
    if pid and pid != os.getpid() and _alive(pid):
        return False
    paths.lock.write_text(str(os.getpid()))
    return True


def drop_lock(paths):
    try:
        if int(paths.lock.read_text().strip()) == os.getpid():
            paths.lock.unlink()
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------------ план

def next_stage(cfg, state, games, has_evaluator):
    """Следующий этап или None (делать нечего). Оценщик — вне очереди, как только данных достаточно и их стало
    заметно больше; иначе — потоки cfg["streams"] по кругу (state["stream"] — чей черёд), каждый своим куском.
    Поток, которому сейчас нечего делать (сбор — данных хватает, обучение — нет оценщика или план пройден),
    пропускается: любой час работы сервиса идёт на дело."""
    pos = cfg["position"]
    trained_on = state.get("trained_on", 0)
    enough = games >= pos.get("min_games", pos["games"])
    if games > 0 and enough and (not has_evaluator or games >= trained_on * (1 + pos["retrain_growth"]) + 1):
        return {"kind": "evaluator"}
    streams = cfg["streams"]
    start = state.get("stream", 0)
    for k in range(len(streams)):
        i = (start + k) % len(streams)
        s = streams[i]
        kind, minutes = s["kind"], float(s["minutes"])
        if kind == "data" and games < pos["games"]:
            return {"kind": "data", "minutes": minutes, "stream": i}
        if kind == "ppo":
            t = current_task(cfg, state)
            if has_evaluator and t is not None:
                return {"kind": "ppo", "task": t["name"], "hero": t["hero"], "title": t["title"],
                        "minutes": minutes, "stream": i}
        if kind in ("tournament", "item"):
            return {"kind": kind, "minutes": minutes, "stream": i}
    return None


def current_task(cfg, state):
    """Задание учебного плана, над которым идёт работа; план пройден — None."""
    plan = cfg["ppo"]["plan"]
    i = state.get("task", 0)
    return plan[i] if 0 <= i < len(plan) else None


def task_cfg(cfg, name):
    for t in cfg["ppo"]["plan"]:
        if t["name"] == name:
            return t
    raise KeyError(name)


def init_from(cfg, paths, task):
    """С какой сети начать задание: последнее прошлое задание того же героя, у которого есть сеть."""
    if (paths.runs / paths.run(task["name"]) / "ckpt.pt").exists():
        return None                                # уже идёт — продолжаем своё
    before = []
    for t in cfg["ppo"]["plan"]:
        if t["name"] == task["name"]:
            break
        before.append(t)
    for t in reversed(before):
        ck = paths.runs / paths.run(t["name"]) / "ckpt.pt"
        if t["hero"] == task["hero"] and ck.exists():
            return ck
    return None


def task_progress(paths, task):
    """(лучшая доля побед на проверке, проверок подряд без улучшения, проверок всего) — по eval_summary задания."""
    f = paths.runs / paths.run(task["name"]) / "eval_summary.jsonl"
    try:
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        rows = []
    best = max((r.get("score", 0.0) for r in rows), default=None)
    return best, (rows[-1].get("plateau", 0) if rows else 0), len(rows)


def task_verdict(paths, task):
    """«goal» — цель взята, «stuck» — застряло, None — учиться дальше."""
    best, plateau, n = task_progress(paths, task)
    if best is not None and n > 1 and best >= task["goal"]:     # нулевая проверка (до обучения) не в счёт
        return "goal"
    if plateau >= int(task.get("stuck", 10)):
        return "stuck"
    return None


def command(cfg, paths, stage, minutes_left):
    """Команда этапа (дочерний процесс)."""
    pos, w = cfg["position"], str(workers(cfg))
    if stage["kind"] == "data":
        return [PYTHON, str(ROOT / "tools" / "position_data.py"), "--name", paths.gen, "--games", str(pos["games"]),
                "--minutes", f"{minutes_left:.2f}", "--workers", w,
                "--max-time", str(pos.get("max_time", 900))] + [str(x) for x in pos.get("args", [])]
    if stage["kind"] == "evaluator":
        return [PYTHON, str(ROOT / "tools" / "position_train.py"), "--data", paths.gen,
                "--out", paths.evaluator.stem] + [str(x) for x in pos.get("train_args", [])]
    if stage["kind"] in ("tournament", "item"):
        return [PYTHON, str(ROOT / "tools" / "service_lab.py"), stage["kind"], "--dir", str(paths.home),
                "--minutes", f"{minutes_left:.2f}", "--workers", w]
    t = task_cfg(cfg, stage["task"])
    extra = []
    if t.get("foe"):
        extra += ["--foe", t["foe"]]
    if t.get("casts"):
        extra += ["--casts", ";".join(f"{h}={','.join(k)}" for h, k in t["casts"].items())]
    if t.get("eval_games"):
        extra += ["--eval-games", str(t["eval_games"])]
    init = init_from(cfg, paths, t)
    if init is not None:
        extra += ["--init", str(init)]
    return ([PYTHON, str(ROOT / "tools" / "ai_train.py"), "--name", paths.run(t["name"]), "--hero", t["hero"],
             "--minutes", f"{minutes_left:.2f}", "--workers", w, "--resume", "--reward", "position", "--no-final-eval", "--wall",
             "--position", str(paths.evaluator), "--record-position", str(paths.data)]
            + [str(x) for x in cfg["ppo"].get("args", [])] + extra + [str(x) for x in t.get("args", [])])


def publish(cfg, paths):
    """Оценщик и лучшие сети героев — в assets/ai/<publish>.json (атомарно: игра не прочтёт полуфайл)."""
    pairs = []
    if cfg["position"].get("publish"):
        pairs.append((paths.evaluator, paths.ai / f"{cfg['position']['publish']}.json"))
    for t in cfg["ppo"]["plan"]:                   # по порядку: позднее задание того же героя перекрывает раннее
        if t.get("publish"):
            pairs.append((paths.best(t["name"]), paths.ai / f"{t['publish']}.json"))
    done = []
    for src, dst in pairs:
        if not src.exists():
            continue
        tmp = dst.with_suffix(".tmp")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        done.append(dst.name)
    return done


# ------------------------------------------------------------------ запуск этапа

class Runner:
    """Этап — дочерний процесс в своей группе (Ctrl+C терминала до него не доходит): останавливает его сервис.
    Первый Ctrl+C/SIGTERM — бережно: у PPO — файл STOP (ai_train доделывает обновление, сохраняет контрольную точку
    и проверяет), у остальных — SIGINT (сбор сохраняет сыгранное). Второй — SIGINT и PPO (без итоговой проверки).
    Не уложился в stop_timeout — убить."""

    def __init__(self, cfg, log):
        self.cfg, self.log = cfg, log
        self.stopping = False
        self.signals = 0
        self.child = None
        self.stop_file = None

    def on_signal(self, signum, frame):
        self.signals += 1
        if self.signals == 1:
            print("\nостановка: этап сохраняет сделанное… (подождите; ещё раз Ctrl+C — быстрее)", flush=True)
        self.stopping = True
        if self.child is None or self.child.poll() is not None:
            return
        if self.signals == 1 and self.stop_file is not None:
            self.stop_file.parent.mkdir(parents=True, exist_ok=True)
            self.stop_file.touch()
        else:
            self.child.send_signal(signal.SIGINT)

    def run(self, argv, on_tick, tick=TICK, stop_file=None, title=""):
        """Запустить и дождаться. on_tick(секунд с прошлого раза) — учёт. Вернёт код возврата.
        Пока этап идёт, в консоль: важные строки его вывода (NEWS) — сразу, а раз в PROGRESS_EVERY —
        «работаю столько-то» с последней строкой, чтобы долгий этап не выглядел зависшим."""
        n = int(self.cfg.get("nice", 10))
        self.stop_file = stop_file
        with open(self.log, "a", encoding="utf-8") as out:
            out.write(f"\n$ {' '.join(argv)}\n")
            out.flush()
            watch = Progress(self.log, out.tell(), title)
            self.child = subprocess.Popen(argv, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                                          preexec_fn=(lambda: os.nice(n)) if n else None)
            last = time.time()
            stop_at = None
            while True:
                try:
                    code = self.child.wait(timeout=min(tick, 5.0))
                    break
                except subprocess.TimeoutExpired:
                    pass
                now = time.time()
                watch.poll(now)
                if now - last >= tick:
                    on_tick(now - last)
                    last = now
                # срок на остановку — по монотонным часам: сон ноутбука (крышка) их не двигает, и после
                # пробуждения этап не убивается за «просроченную» остановку, которой он почти не успел заняться
                mono = time.monotonic()
                if self.stopping and stop_at is None:
                    stop_at = mono + float(self.cfg.get("stop_timeout", 900))
                if stop_at is not None and mono > stop_at:
                    try:
                        os.killpg(self.child.pid, signal.SIGKILL)     # вместе с рабочими процессами этапа
                    except ProcessLookupError:
                        pass
            on_tick(time.time() - last)
            watch.poll(time.time(), final=True)
            self.child = None
            return code


class Progress:
    """Следит за выводом этапа в журнале: важное — в консоль сразу, раз в PROGRESS_EVERY — «жив, вот последнее»."""

    def __init__(self, log, start, title, every=PROGRESS_EVERY, out=print, clock=time.time):
        self.log, self.pos, self.title, self.every, self.out = Path(log), start, title, every, out
        self.started = self.shown = clock()
        self.last_line = ""
        self.read_at = 0.0

    def poll(self, now, final=False):
        if now - self.read_at < 20 and not final:        # журнал читаем не чаще раза в 20 с
            return
        self.read_at = now
        try:
            with open(self.log, "rb") as f:
                f.seek(self.pos)
                chunk = f.read()
        except OSError:
            return
        cut = chunk.rfind(b"\n") + 1                      # неполную последнюю строку — в следующий раз
        self.pos += cut
        for raw in chunk[:cut].decode("utf-8", "replace").splitlines():
            line = raw.strip()
            if not line:
                continue
            self.last_line = line
            if any(w in line for w in NEWS):
                self.out(time.strftime("%Y-%m-%d %H:%M ") + "  " + line[:200], flush=True)
        if not final and now - self.shown >= self.every:
            self.shown = now
            mins = (now - self.started) / 60
            self.out(time.strftime("%Y-%m-%d %H:%M ") + f"  работаю: {self.title}, {mins:.0f} мин"
                     + (f" — {self.last_line[:160]}" if self.last_line else ""), flush=True)


def write_report(cfg, paths):
    """Отчёт для разбора с Claude — ai_runs/service/<поколение>/report.md: статус, игра ИИ по заданиям,
    оценщик, «цена ресурса», турнир ботов. Обновляется после каждого куска; ошибка отчёта сервис не роняет."""
    try:
        sys.path.insert(0, str(ROOT / "tools"))
        import service_lab
        out = [f"# Отчёт сервиса обучения — {time.strftime('%Y-%m-%d %H:%M')}", "", "```", status(cfg, paths), "```", ""]
        out.append("## Игра ИИ по заданиям")
        for t in cfg["ppo"]["plan"]:
            run = paths.runs / paths.run(t["name"])
            if (run / "eval.jsonl").exists():
                service_lab.ai_report(run, out, t["title"])
        out += ["", "## Оценщик положения", "```"]
        try:
            text = paths.report.read_text(encoding="utf-8").splitlines()
            keep = [x for x in text if not x.lstrip().startswith("эпоха")]
            out += keep[-40:]
        except OSError:
            out.append("отчёта оценщика ещё нет")
        out += ["```", "", "## Цена вещи"]
        service_lab.item_report(paths.home, out)
        out += ["", "## Турнир ботов на правилах", "```"]
        service_lab.tournament_report(paths.home, out)
        out.append("```")
        tmp = paths.home / "report.tmp"
        tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
        os.replace(tmp, paths.home / "report.md")
    except Exception as e:                                # noqa: BLE001 — отчёт вторичен
        with open(paths.log, "a", encoding="utf-8") as f:
            f.write(f"отчёт не собрался: {e!r}\n")


def say(paths, text):
    line = time.strftime("%Y-%m-%d %H:%M ") + text
    print(line, flush=True)
    paths.home.mkdir(parents=True, exist_ok=True)
    with open(paths.log, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def describe(stage):
    if stage["kind"] == "data":
        return "сбор партий для оценщика"
    if stage["kind"] == "evaluator":
        return "обучение оценщика"
    if stage["kind"] == "tournament":
        return "турнир ботов на правилах"
    if stage["kind"] == "item":
        return "опыт «цена вещи»"
    return f"задание «{stage.get('title') or stage.get('task') or stage.get('hero')}»"


def next_stream(state, stage):
    if "stream" in stage:
        state["stream"] = stage["stream"] + 1


def check_task(cfg, paths, state):
    """После кванта задания: цель взята или застряло — следующее задание плана (с записью в журнал)."""
    t = current_task(cfg, state)
    if t is None:
        return
    verdict = task_verdict(paths, t)
    if verdict is None:
        return
    best, _, _ = task_progress(paths, t)
    state.setdefault("results", {})[t["name"]] = {"verdict": verdict, "best": best}
    state["task"] = state.get("task", 0) + 1
    nxt = current_task(cfg, state)
    say(paths, (f"задание «{t['title']}»: цель взята ({100 * best:.0f}% ≥ {100 * t['goal']:.0f}%)" if verdict == "goal"
                else f"задание «{t['title']}» застряло (лучшая {100 * (best or 0):.0f}%, цель {100 * t['goal']:.0f}%) — "
                     "иду дальше, обсудим с Claude")
         + (f"; дальше: «{nxt['title']}»" if nxt else "; учебный план пройден"))


def serve(cfg, paths, runner=None, once=False):
    """Главный круг. once — один этап (тесты). Вернёт код выхода."""
    if not take_lock(paths):
        print(f"сервис уже работает (замок {paths.lock}) — второй не запускаю")
        return 1
    runner = runner or Runner(cfg, paths.log)
    old = {s: signal.signal(s, runner.on_signal) for s in (signal.SIGINT, signal.SIGTERM)}
    try:
        state = load_state(paths)
        say(paths, f"сервис обучения: поколение {paths.gen}, процессов {workers(cfg)}")
        while not runner.stopping:
            stage = state.get("current")
            if stage is not None and "minutes" in stage and stage.get("done", 0) >= stage["minutes"]:
                state["current"], state["last"] = None, stage["kind"]   # квант прошёл целиком до остановки — засчитан
                next_stream(state, stage)
                if stage["kind"] == "ppo":
                    check_task(cfg, paths, state)
                stage = None
            if stage is None:
                stage = next_stage(cfg, state, data_games(paths), paths.evaluator.exists())
                if stage is None:
                    say(paths, "учебный план пройден, данные собраны, оценщик есть — делать нечего, нужен Claude")
                    return 0
                stage = {**stage, "done": 0.0}
                state["current"] = stage
                save_state(paths, state)
            left = stage.get("minutes", 0) - stage.get("done", 0)
            say(paths, describe(stage) + (f": {left:.0f} мин" if "minutes" in stage else ""))

            def tick(sec, stage=stage):
                stage["done"] = round(stage.get("done", 0) + sec / 60, 2)
                if stage.get("task"):
                    h = state.setdefault("tasks", {}).setdefault(stage["task"], {"minutes": 0.0})
                    h["minutes"] = round(h["minutes"] + sec / 60, 2)
                save_state(paths, state)

            stop_file = None
            if stage["kind"] == "ppo":                   # STOP от прошлого обрыва остановил бы PPO сразу
                stop_file = paths.runs / paths.run(stage["task"]) / "STOP"
                stop_file.unlink(missing_ok=True)
            code = runner.run(command(cfg, paths, stage, max(1.0, left)), tick, stop_file=stop_file,
                              title=describe(stage))
            spent = "minutes" in stage and stage.get("done", 0) >= stage["minutes"]
            if runner.stopping and not spent:            # прервали — квант доработаем в следующий раз
                stage.pop("failed", None)
                if stage["kind"] == "evaluator":
                    state["current"] = None              # оценщик учится заново целиком
                save_state(paths, state)
                say(paths, f"остановлено: {describe(stage)}" + (f", прошло {stage['done']:.0f} из {stage['minutes']:.0f} мин"
                                                               if "minutes" in stage else ""))
                write_report(cfg, paths)
                break
            state["current"] = None
            state["last"] = stage["kind"]
            next_stream(state, stage)                    # и при ошибке: сломанный поток не держит остальные
            if code == 0:
                state["failures"] = 0
                if stage["kind"] == "evaluator":
                    state["trained_on"] = data_games(paths)
                if stage["kind"] == "ppo":
                    check_task(cfg, paths, state)
                done = publish(cfg, paths)
                got = (f"; партий {data_games(paths)} из {cfg['position']['games']}"     # видно, что сбор движется
                       if stage["kind"] == "data" else "")
                say(paths, f"готово: {describe(stage)}{got}" + (f"; выложено: {', '.join(done)}" if done else ""))
            else:
                state["failures"] = state.get("failures", 0) + 1
                say(paths, f"ошибка: {describe(stage)}, код {code} — подробности в {paths.log}")
                if state["failures"] >= int(cfg.get("max_failures", 3)):
                    save_state(paths, state)
                    say(paths, f"{state['failures']} ошибки подряд — останавливаюсь, нужен Claude")
                    return 2
            save_state(paths, state)
            write_report(cfg, paths)
            if once or runner.stopping:                  # остановили, когда квант уже весь прошёл — он засчитан
                break
        return 0
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        drop_lock(paths)


# ------------------------------------------------------------------ статус

def _accuracy(paths):
    try:
        for line in paths.report.read_text(encoding="utf-8").splitlines():
            if line.startswith("всего:"):
                return line[len("всего:"):].strip()
    except OSError:
        pass
    return None


def _last_eval(paths, hero):
    f = paths.runs / paths.run(hero) / "eval_summary.jsonl"
    try:
        lines = f.read_text(encoding="utf-8").strip().splitlines()
        return json.loads(lines[-1]) if lines else None
    except (OSError, ValueError):
        return None


def _size(path):
    total = 0
    for p in Path(path).rglob("*"):
        if p.is_file():
            total += p.stat().st_size
    return total


def status(cfg, paths):
    """Текст статуса: ничего не запускает."""
    state = load_state(paths)
    out = [f"поколение {paths.gen}"]
    try:
        pid = int(paths.lock.read_text().strip())
        out.append(f"сервис работает (pid {pid})" if _alive(pid) else "сервис не запущен")
    except (OSError, ValueError):
        out.append("сервис не запущен")
    cur = state.get("current")
    if cur:
        out.append("сейчас: " + describe(cur) + (f", прошло {cur.get('done', 0):.0f} из {cur['minutes']:.0f} мин"
                                                   if "minutes" in cur else ""))
    games = data_games(paths)
    out.append(f"партий для оценщика: {games} из {cfg['position']['games']}")
    acc = _accuracy(paths)
    if paths.evaluator.exists():
        out.append(f"оценщик: обучен на {state.get('trained_on', 0)} партиях" + (f", {acc}" if acc else ""))
    else:
        out.append("оценщика ещё нет")
    out.append("учебный план:")
    at = state.get("task", 0)
    for i, t in enumerate(cfg["ppo"]["plan"]):
        mins = state.get("tasks", {}).get(t["name"], {}).get("minutes", 0)
        best, plateau, n = task_progress(paths, t)
        res = state.get("results", {}).get(t["name"])
        mark = "сейчас" if i == at else ("готово" if res and res["verdict"] == "goal" else
                                          "застряло" if res else "впереди")
        line = f"  {i + 1}. {t['title']} — {mark}, цель {100 * t['goal']:.0f}%"
        if mins or n:
            line += f"; обучено {mins / 60:.1f} ч, проверок {n}"
            if best is not None:
                line += f", лучшая {100 * best:.0f}%"
            ev = _last_eval(paths, t["name"])
            if ev and i == at:
                line += f", последняя {100 * ev.get('score', 0):.0f}%"
        out.append(line)
    size = sum(_size(p) for p in [paths.data, paths.home] + [paths.runs / paths.run(t["name"]) for t in cfg["ppo"]["plan"]]
               if Path(p).exists())
    out.append(f"на диске у поколения: {size / 2 ** 30:.1f} ГБ")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="что сделано и что идёт (ничего не запускает)")
    ap.add_argument("--config", default=str(CONFIG), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    try:
        cfg = load_config(a.config)
    except ValueError as e:
        print(e)
        return 2
    paths = Paths(cfg["generation"])
    if a.status:
        print(status(cfg, paths))
        return 0
    return serve(cfg, paths)


if __name__ == "__main__":
    sys.exit(main())
