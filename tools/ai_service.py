"""Сервис обучения ИИ — «чёрный ящик»: запустил, когда машина свободна, остановил Ctrl+C.

    .venv/bin/python tools/ai_service.py            # работать (продолжает с того места, где остановились)
    .venv/bin/python tools/ai_service.py --status   # что сделано и что идёт

Что учить — tools/ai_service.json (его ведёт Claude). По кругу, квантами времени:
  1. данных оценщика меньше position.games — сбор партий ботов на правилах (tools/position_data.py, квант
     position.data_minutes);
  2. данных хватает, а оценщика нет (или данных стало больше на position.retrain_growth) — обучение оценщика
     (tools/position_train.py);
  3. иначе — PPO за героев по очереди (tools/ai_train.py --resume, квант ppo.slice_minutes).
Круг «оценщик ⇄ бот»: партии, которые ИИ-бот играет в PPO, пишутся в данные оценщика (--record-position);
после кванта PPO данных прибавилось — оценщик доучивается на смеси (партии ботов на правилах и ИИ, у ИИ вес
больше), и следующий квант бот учится уже по нему. Оценщик учится на настоящих исходах партий: если бот научился
«обманывать» его, новые партии это исправят. Награда бота — и за настоящую победу (±1).
Пока данных не хватает, кванты сбора и PPO чередуются; без оценщика PPO нет.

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


# ------------------------------------------------------------------ конфиг и пути

def load_config(path=CONFIG):
    """Конфиг с проверкой полей: ошибка — ValueError с понятным текстом."""
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{path}: не читается ({e})")
    need = {"generation": str, "position": dict, "ppo": dict}
    for key, kind in need.items():
        if not isinstance(cfg.get(key), kind):
            raise ValueError(f"{path}: нет поля {key} ({kind.__name__})")
    pos, ppo = cfg["position"], cfg["ppo"]
    for key in ("games", "data_minutes", "retrain_growth"):
        if not isinstance(pos.get(key), (int, float)):
            raise ValueError(f"{path}: position.{key} — число")
    if not isinstance(ppo.get("slice_minutes"), (int, float)) or not isinstance(ppo.get("heroes"), list):
        raise ValueError(f"{path}: ppo.slice_minutes — число, ppo.heroes — список")
    for h in ppo["heroes"]:
        if not isinstance(h, dict) or not isinstance(h.get("hero"), str):
            raise ValueError(f"{path}: у героя в ppo.heroes нет поля hero")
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
        return {"current": None, "next_hero": 0, "trained_on": 0, "heroes": {}, "last": None, "failures": 0}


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
    """Следующий этап: {"kind": "data"|"evaluator"|"ppo", "hero"?, "minutes"?} или None (делать нечего)."""
    pos, heroes = cfg["position"], cfg["ppo"]["heroes"]
    short = games < pos["games"]
    if short and (not has_evaluator or not heroes or state.get("last") != "data"):
        return {"kind": "data", "minutes": float(pos["data_minutes"])}
    trained_on = state.get("trained_on", 0)
    if games > 0 and not short and (not has_evaluator or games >= trained_on * (1 + pos["retrain_growth"]) + 1):
        return {"kind": "evaluator"}
    if has_evaluator and heroes:
        i = state.get("next_hero", 0) % len(heroes)
        return {"kind": "ppo", "hero": heroes[i]["hero"], "minutes": float(cfg["ppo"]["slice_minutes"])}
    if short:
        return {"kind": "data", "minutes": float(pos["data_minutes"])}
    return None


def hero_cfg(cfg, hero):
    for h in cfg["ppo"]["heroes"]:
        if h["hero"] == hero:
            return h
    return {"hero": hero, "args": []}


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
    h = hero_cfg(cfg, stage["hero"])
    return ([PYTHON, str(ROOT / "tools" / "ai_train.py"), "--name", paths.run(stage["hero"]), "--hero", stage["hero"],
             "--minutes", f"{minutes_left:.2f}", "--workers", w, "--resume", "--reward", "position",
             "--position", str(paths.evaluator), "--record-position", str(paths.data)]
            + [str(x) for x in cfg["ppo"].get("args", [])] + [str(x) for x in h.get("args", [])])


def publish(cfg, paths):
    """Оценщик и лучшие сети героев — в assets/ai/<publish>.json (атомарно: игра не прочтёт полуфайл)."""
    pairs = []
    if cfg["position"].get("publish"):
        pairs.append((paths.evaluator, paths.ai / f"{cfg['position']['publish']}.json"))
    for h in cfg["ppo"]["heroes"]:
        if h.get("publish"):
            pairs.append((paths.best(h["hero"]), paths.ai / f"{h['publish']}.json"))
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

    def run(self, argv, on_tick, tick=TICK, stop_file=None):
        """Запустить и дождаться. on_tick(секунд с прошлого раза) — учёт. Вернёт код возврата."""
        n = int(self.cfg.get("nice", 10))
        self.stop_file = stop_file
        with open(self.log, "a", encoding="utf-8") as out:
            out.write(f"\n$ {' '.join(argv)}\n")
            out.flush()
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
                if now - last >= tick:
                    on_tick(now - last)
                    last = now
                if self.stopping and stop_at is None:
                    stop_at = now + float(self.cfg.get("stop_timeout", 900))
                if stop_at is not None and now > stop_at:
                    try:
                        os.killpg(self.child.pid, signal.SIGKILL)     # вместе с рабочими процессами этапа
                    except ProcessLookupError:
                        pass
            on_tick(time.time() - last)
            self.child = None
            return code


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
    return f"PPO за {stage['hero']}"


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
                if stage["kind"] == "ppo":
                    state["next_hero"] = state.get("next_hero", 0) + 1
                stage = None
            if stage is None:
                stage = next_stage(cfg, state, data_games(paths), paths.evaluator.exists())
                if stage is None:
                    say(paths, "делать нечего: данные собраны, оценщик есть, героев в конфиге нет")
                    return 0
                stage = {**stage, "done": 0.0}
                state["current"] = stage
                save_state(paths, state)
            left = stage.get("minutes", 0) - stage.get("done", 0)
            say(paths, describe(stage) + (f": {left:.0f} мин" if "minutes" in stage else ""))

            def tick(sec, stage=stage):
                stage["done"] = round(stage.get("done", 0) + sec / 60, 2)
                if stage.get("hero"):
                    h = state["heroes"].setdefault(stage["hero"], {"minutes": 0.0})
                    h["minutes"] = round(h["minutes"] + sec / 60, 2)
                save_state(paths, state)

            stop_file = None
            if stage["kind"] == "ppo":                   # STOP от прошлого обрыва остановил бы PPO сразу
                stop_file = paths.runs / paths.run(stage["hero"]) / "STOP"
                stop_file.unlink(missing_ok=True)
            code = runner.run(command(cfg, paths, stage, max(1.0, left)), tick, stop_file=stop_file)
            spent = "minutes" in stage and stage.get("done", 0) >= stage["minutes"]
            if runner.stopping and not spent:            # прервали — квант доработаем в следующий раз
                stage.pop("failed", None)
                if stage["kind"] == "evaluator":
                    state["current"] = None              # оценщик учится заново целиком
                save_state(paths, state)
                say(paths, f"остановлено: {describe(stage)}" + (f", прошло {stage['done']:.0f} из {stage['minutes']:.0f} мин"
                                                               if "minutes" in stage else ""))
                break
            state["current"] = None
            state["last"] = stage["kind"]
            if code == 0:
                state["failures"] = 0
                if stage["kind"] == "evaluator":
                    state["trained_on"] = data_games(paths)
                if stage["kind"] == "ppo":
                    state["next_hero"] = state.get("next_hero", 0) + 1
                done = publish(cfg, paths)
                got = (f"; партий {data_games(paths)} из {cfg['position']['games']}"     # видно, что сбор движется
                       if stage["kind"] == "data" else "")
                say(paths, f"готово: {describe(stage)}{got}" + (f"; выложено: {', '.join(done)}" if done else ""))
            else:
                state["failures"] = state.get("failures", 0) + 1
                if stage["kind"] == "ppo":
                    state["next_hero"] = state.get("next_hero", 0) + 1
                say(paths, f"ошибка: {describe(stage)}, код {code} — подробности в {paths.log}")
                if state["failures"] >= int(cfg.get("max_failures", 3)):
                    save_state(paths, state)
                    say(paths, f"{state['failures']} ошибки подряд — останавливаюсь, нужен Claude")
                    return 2
            save_state(paths, state)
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
    for h in cfg["ppo"]["heroes"]:
        hero = h["hero"]
        mins = state.get("heroes", {}).get(hero, {}).get("minutes", 0)
        ev = _last_eval(paths, hero)
        line = f"  {hero}: обучено {mins / 60:.1f} ч"
        if ev:
            line += f", последняя проверка {100 * ev.get('score', 0):.0f}% побед" + (" (лучшая)" if ev.get("best") else "")
        if paths.best(hero).exists():
            line += f", лучшая сеть → {h.get('publish') or paths.best(hero).name}"
        out.append(line)
    size = sum(_size(p) for p in [paths.data, paths.home] + [paths.runs / paths.run(h["hero"]) for h in cfg["ppo"]["heroes"]]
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
