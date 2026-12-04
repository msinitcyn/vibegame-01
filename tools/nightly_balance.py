"""Ночной пайплайн: обучить ИИ за все фракции, проверить их и откалибровать экономику.

Один запуск делает всё и пишет логи в отдельную папку:

    .venv/bin/python tools/nightly_balance.py --minutes 45 --out logs/nightly

Этапы:
  1. train  — для каждого героя своя сеть assets/ai/<prefix>-<hero>.json (--resume продолжит);
  2. eval   — каждая сеть против hard-бота, результат в eval/<hero>.json;
  3. economy — ИИ-боты играют друг с другом (пары героев), цены и MONEY_DROP подкручиваются
              эвристикой economy.propose; по умолчанию пишется только кандидат в out/economy/,
              с --apply — сразу в duel/config/balance.py.

По умолчанию экономика НЕ применяется к игре: сначала смотрите summary.md и candidate.
Остановка Ctrl-C безопасна: готовые сети и state.json остаются, повтор с --resume продолжит.
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:  # Linux/macOS: не даём двум пайплайнам писать одни и те же сети
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from duel.config import HEROES  # noqa: E402

AI_DIR = ROOT / "assets" / "ai"
TOOLS = ROOT / "tools"


class AlreadyRunning(RuntimeError):
    """Второй nightly_balance с тем же --name-prefix уже держит блокировку."""


def acquire_lock(prefix):
    """Взять блокировку на набор сетей <prefix>-*; вернуть открытый файл (держать до конца).

    Два одновременных запуска с одним префиксом пишут один и тот же ckpt.pt и один и тот же
    assets/ai/<prefix>-<герой>.json, а также делят ядра — обучение замедляется вдвое, а итоговая
    сеть зависит от того, кто записал файл последним. Поэтому второй запуск лучше остановить.
    """
    if fcntl is None:
        return None
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", prefix or "night")
    path = ROOT / "ai_runs" / f".nightly-{safe}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    f = path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.seek(0)
        pid = f.read().strip() or "?"
        f.close()
        raise AlreadyRunning(pid) from None
    f.seek(0)
    f.truncate()
    f.write(f"{os.getpid()}\n")
    f.flush()
    return f


def stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def pct(value):
    return "—" if value is None else f"{100 * value:.0f}%"


def network_ready(path):
    """Сеть действительно доучена, а не снимок посреди обучения.

    ai_train пишет в assets/ai/<name>.json каждый --snapshot обновлений, и у такого снимка
    в info нет minutes. Если считать любой JSON готовой сетью, прерванный/чужой запуск
    заставит пайплайн пропустить героя и взять недоделанную сеть.
    """
    try:
        info = json.loads(path.read_text(encoding="utf-8")).get("info") or {}
    except (OSError, ValueError):
        return False
    return "minutes" in info


def parse_eval(text):
    """Победы из вывода ai_eval.py: (ИИ, бот на правилах), доли 0..1.

    В логе две строки, и раньше бралась последняя — победы бота на правилах, а не ИИ:
        ИИ night-fire          за fire против hard: побед 33% (n=81, ничьих 19)
        бот на правилах        за fire против hard: побед 12% (n=95, ничьих 5)
    """
    def find(pattern):
        m = re.search(pattern, text, re.MULTILINE)
        return int(m.group(1)) / 100 if m else None

    return (find(r"^ИИ\s+.*?:\s*побед\s+(\d+)%"),
            find(r"^бот на правилах\s+.*?:\s*побед\s+(\d+)%"))


class Night:
    def __init__(self, a):
        self.a = a
        self.out = Path(a.out).resolve()
        self.out.mkdir(parents=True, exist_ok=True)
        self.log_path = self.out / "nightly.log"
        self.state_path = self.out / "state.json"
        self.state = self._load()
        self.heroes = list(HEROES) if a.heroes == "all" else [h.strip() for h in a.heroes.split(",") if h.strip()]
        bad = [h for h in self.heroes if h not in HEROES]
        if bad:
            raise SystemExit(f"неизвестные герои: {', '.join(bad)}")
        self.t0 = time.time()

    def _load(self):
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"started": stamp(), "train": {}, "eval": {}, "economy": {}, "errors": []}

    def save(self):
        self.state_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def log(self, text=""):
        line = f"[{stamp()}] {text}"
        print(line, flush=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def name(self, hero):
        return f"{self.a.name_prefix}-{hero}"

    def ai_path(self, hero):
        return AI_DIR / f"{self.name(hero)}.json"

    def run(self, cmd, log_path):
        """Запустить дочерний процесс, построчно писать его вывод в общий и отдельный лог."""
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log("  $ " + " ".join(str(c) for c in cmd))
        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"\n[{stamp()}] $ {' '.join(str(c) for c in cmd)}\n")
            f.flush()
            p = subprocess.Popen([str(c) for c in cmd], cwd=ROOT, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1)
            last = time.time()
            for line in p.stdout:
                f.write(line)
                f.flush()
                # в общий лог — не каждую строку обучения, иначе он разрастается; краткий прогресс раз в 30 с
                if time.time() - last > 30 or line.startswith(("сеть:", "проверить:", "Traceback", "Error")):
                    self.log("  " + line.rstrip())
                    last = time.time()
            rc = p.wait()
        self.log(f"  код {rc}; лог: {log_path}")
        return rc

    # ------------------------------------------------------------------ train
    def train(self):
        self.log(f"=== 1/3 train: {len(self.heroes)} сетей по {self.a.minutes:g} мин")
        ok = True
        for hero in self.heroes:
            name, path = self.name(hero), self.ai_path(hero)
            if path.exists() and network_ready(path) and not self.a.retrain:
                self.log(f"  {hero}: уже есть {path.name}, пропускаю (--retrain — заново)")
                self.state["train"][hero] = {"ok": True, "skipped": True, "path": str(path)}
                self.save()
                continue
            cmd = [sys.executable, TOOLS / "ai_train.py", "--name", name, "--hero", hero,
                   "--minutes", str(self.a.minutes), "--workers", str(self.a.train_workers),
                   "--imitate", str(self.a.imitate)]
            ckpt = ROOT / "ai_runs" / name / "ckpt.pt"
            if self.a.resume and ckpt.exists() and not self.a.retrain:
                cmd.append("--resume")
            t = time.time()
            self.log(f"  {hero}: учу {name} ({self.a.minutes:g} мин)…")
            rc = self.run(cmd, self.out / "train" / f"{hero}.log")
            self.state["train"][hero] = {"ok": rc == 0 and path.exists(), "seconds": round(time.time() - t, 1),
                                         "path": str(path), "rc": rc}
            self.save()
            if not (rc == 0 and path.exists()):
                self.log(f"  ОШИБКА обучения {hero}; пайплайн остановлен")
                ok = False
                break
        return ok

    # ------------------------------------------------------------------ eval
    def evaluate(self):
        self.log(f"=== 2/3 eval: ИИ против hard, {self.a.eval_games} партий на героя")
        out = {}
        for hero in self.heroes:
            name = self.name(hero)
            if not self.ai_path(hero).exists():
                self.log(f"  {hero}: нет сети, пропускаю")
                out[hero] = {"ok": False, "win": None}
                continue
            cmd = [sys.executable, TOOLS / "ai_eval.py", "--name", name, "--hero", hero,
                   "--opponent", "hard", "--games", str(self.a.eval_games)]
            t = time.time()
            log_path = self.out / "eval" / f"{hero}.log"
            rc = self.run(cmd, log_path)
            text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
            win, rule_win = parse_eval(text)
            if rc != 0:
                win = rule_win = None
            out[hero] = {"ok": win is not None, "win": win, "rule_win": rule_win,
                         "seconds": round(time.time() - t, 1), "rc": rc}
            self.log(f"  {hero}: ИИ {pct(win)}, бот на правилах {pct(rule_win)}")
        self.state["eval"] = out
        self.save()
        weak = [h for h, v in out.items() if v.get("win") is not None and v["win"] < self.a.min_ai_win]
        if weak:
            self.log(f"  слабые сети (<{100 * self.a.min_ai_win:.0f}%): {', '.join(weak)}")
        return out

    # ------------------------------------------------------------------ economy
    def pairs(self):
        all_pairs = [(a, b) for a in self.heroes for b in self.heroes if a != b]
        if self.a.economy_pairs == "all":
            return all_pairs
        n = min(int(self.a.economy_pairs), len(all_pairs))
        rng = random.Random(self.a.seed)
        # все герои должны встретиться: сначала по одному на героя, остальное — случайно
        chosen, used = [], set()
        for a, b in all_pairs:
            if a not in used:
                chosen.append((a, b))
                used.add(a)
        rest = [p for p in all_pairs if p not in chosen]
        rng.shuffle(rest)
        chosen += rest[:max(0, n - len(chosen))]
        return chosen[:n]

    def economy(self):
        from duel import config, economy
        self.log(f"=== 3/3 economy: ИИ-боты, {self.a.economy_games} партий на раунд, "
                 f"{self.a.economy_rounds} раунд(а)")
        missing = [h for h in self.heroes if not self.ai_path(h).exists()]
        if missing:
            self.log(f"  нет сетей: {', '.join(missing)} — экономика пропущена")
            return False
        pairs = self.pairs()
        # делаем пары так, чтобы на каждую пришлось целое число партий
        base = max(4, self.a.economy_games // max(1, len(pairs)))
        prices, drop = dict(config.ITEM_PRICES), int(config.MONEY_DROP)
        reports = []
        self.state["economy"] = {"pairs": [list(p) for p in pairs], "rounds": [], "prices": dict(prices),
                                 "drop": drop}
        self.save()
        for rnd in range(1, self.a.economy_rounds + 1):
            self.log(f"  раунд {rnd}: цены/дроп {drop}, партий {base * len(pairs)}")
            rs = []
            for i, (ha, hb) in enumerate(pairs):
                blue = (f"ai:{self.name(ha)}", "hero")
                red = (f"ai:{self.name(hb)}", "hero")

                def progress(done, total, seconds, i=i, ha=ha, hb=hb):
                    if done and (done == total or done % 50 == 0):
                        self.log(f"    {ha}-{hb}: {done}/{total}, {seconds:.0f} с")

                rs += economy.evaluate(prices, drop, blue, red, games=base, seed=self.a.seed + 1000 * rnd + i,
                                       workers=self.a.workers, limit=self.a.limit, progress=progress)
            rep = economy.analyze(rs)
            lines = economy.report_lines(rep, prices, drop)
            (self.out / "economy" / f"round-{rnd}.txt").parent.mkdir(parents=True, exist_ok=True)
            (self.out / "economy" / f"round-{rnd}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            for line in lines:
                self.log("    " + line)
            new, drop, notes = economy.propose(rep, prices, drop)
            for n in notes:
                self.log("    " + n)
            prices = new
            reports.append({"round": rnd, "report": rep, "prices": dict(prices), "drop": drop, "notes": notes})
            self.state["economy"].update({"rounds": reports, "prices": dict(prices), "drop": drop})
            self.save()
        candidate = self.out / "economy" / "config.candidate.py"
        shutil.copyfile(economy.config_path(), candidate)
        economy.apply_to_config(prices, drop, path=candidate, live=False)
        (self.out / "economy" / "prices.json").write_text(
            json.dumps({"ITEM_PRICES": prices, "MONEY_DROP": drop}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        if self.a.apply:
            economy.apply_to_config(prices, drop, live=True)
            self.log("  ВАЖНО: кандидат применён в duel/config/balance.py (--apply)")
        else:
            self.log(f"  кандидат: {candidate} (в игру НЕ применён; --apply — применить)")
        return True

    def summary(self):
        lines = ["# Ночная тренировка и экономика", "", f"Начало: {self.state.get('started')}",
                 f"Конец: {stamp()}", f"Папка: `{self.out}`", "", "## Сети", ""]
        for h in self.heroes:
            tr = self.state["train"].get(h, {})
            ev = self.state["eval"].get(h, {})
            win = ev.get("win")
            rule = ev.get("rule_win")
            lines.append(f"- **{h}**: {'готово' if tr.get('ok') else 'нет'} "
                         f"(`{self.name(h)}`), против hard: ИИ {pct(win)}, бот {pct(rule)}")
        lines += ["", "## Экономика", ""]
        eco = self.state.get("economy") or {}
        if eco.get("rounds"):
            for r in eco["rounds"]:
                lines.append(f"- раунд {r['round']}: дроп {r['drop']}, покупок "
                             f"{r['report'].get('purchases', 0):.1f}, заработано {r['report'].get('earned', 0):.0f}")
            lines += ["", f"Кандидат: `{self.out / 'economy' / 'config.candidate.py'}`", ""]
            if self.a.apply:
                lines.append("**Применён в `duel/config/balance.py`.**")
            else:
                lines.append("В игру не применён.")
        else:
            if eco.get("skipped"):
                lines.append(f"Пропущена: {eco['skipped']}.")
            else:
                lines.append("Не запускалась.")
        for err in self.state.get("errors", []):
            lines.append(f"- ошибка: {err}")
        (self.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def run_all(self):
        self.log(f"старт: герои {', '.join(self.heroes)}; папка {self.out}")
        if not self.a.skip_train and not self.train():
            return 1
        ev = None
        if not self.a.skip_eval:
            ev = self.evaluate()
        if not self.a.skip_economy:
            weak = [h for h, v in (ev or {}).items()
                    if v.get("win") is not None and v["win"] < self.a.min_ai_win]
            if weak and not self.a.allow_weak_ai:
                reason = f"слабые сети {', '.join(weak)}"
                self.log(f"экономика пропущена: {reason}; "
                         f"смотрите eval/ или запустите с --allow-weak-ai")
                self.state["economy"] = {"skipped": reason}
                self.save()
            else:
                self.economy()
        self.summary()
        self.log(f"готово за {(time.time() - self.t0) / 60:.1f} мин; итог: {self.out / 'summary.md'}")
        return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="logs/nightly", help="папка логов и кандидата")
    ap.add_argument("--heroes", default="all", help="all или список: fire,frost,...")
    ap.add_argument("--name-prefix", default="night", help="имена сетей: <prefix>-<hero>")
    ap.add_argument("--minutes", type=float, default=45, help="минут обучения на каждого героя")
    ap.add_argument("--train-workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--imitate", type=int, default=150000, help="решений подражания перед PPO (0 — с нуля)")
    ap.add_argument("--eval-games", type=int, default=100, help="партий против hard на героя")
    ap.add_argument("--min-ai-win", type=float, default=0.30, help="порог допуска к экономике")
    ap.add_argument("--allow-weak-ai", action="store_true", help="считать экономику даже при слабых сетях")
    ap.add_argument("--economy-games", type=int, default=600, help="всего партий на один раунд экономики")
    ap.add_argument("--economy-pairs", default="12", help="12, all или число пар героев")
    ap.add_argument("--economy-rounds", type=int, default=2)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--limit", type=float, default=300.0, help="лимит партии в лаборатории, с")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--resume", action="store_true", help="продолжить готовые сети/чекпоинты")
    ap.add_argument("--retrain", action="store_true", help="переучить даже готовые сети")
    ap.add_argument("--apply", action="store_true", help="применить кандидата в duel/config/balance.py (по умолчанию только файл)")
    ap.add_argument("--skip-train", action="store_true")
    ap.add_argument("--skip-eval", action="store_true")
    ap.add_argument("--skip-economy", action="store_true")
    a = ap.parse_args(argv)
    if a.heroes != "all":
        a.heroes = ",".join(h.strip() for h in a.heroes.split(",") if h.strip())
    try:
        lock = acquire_lock(a.name_prefix)
    except AlreadyRunning as exc:
        print(f"уже идёт nightly_balance с сетями '{a.name_prefix}' (pid {exc}); "
              f"второй запуск писал бы те же ckpt/сети. Дождитесь его или остановите.", file=sys.stderr)
        return 2
    night = None
    try:
        night = Night(a)
        return night.run_all()
    except KeyboardInterrupt:
        if night is not None:
            night.log("Ctrl-C: состояние сохранено, повторите с --resume")
            night.save()
        return 130
    finally:
        if lock is not None:
            lock.close()


if __name__ == "__main__":
    from multiprocessing import freeze_support
    freeze_support()
    sys.exit(main())
