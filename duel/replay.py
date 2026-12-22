"""Повтор партии: запись и воспроизведение.

Партия однозначно задаётся началом (зерно, жизни, герои) и командами игроков по тактам — матч не
берёт случайность ниоткуда, кроме своего генератора (на этом же стоит отпечаток партии, tools/fingerprint.py).
Поэтому запись — это начало партии и команды каждого такта, плюс тестовые команды (/give, /bot, /drops…),
которые меняют матч мимо команд. Файл — JSON в gzip, logs/replays/<дата>-<режим>-<зерно>.json.gz:

    {"format": 2, "version": "0.7.4", "mode": "net", "seed": 123, "hp": 10,
     "heroes": {"blue": "fire", "red": "frost"}, "players": {...},
     "ticks": [[такт, {"blue": {"move": [dx, dy], "fire": false, "melee": false, "slot": null,
                              "aim": 0.0, "reach": null, "buy": null, "pick": null, "swap": null}, ...}], ...],
     "actions": [[такт, цвет, {"do": "give", ...}], ...],                         # тестовые команды
     "result": {...summary() в конце...},
     "tuning": ["BASE_SPEED=140", ...]}                                            # лаборатория: другие числа

Формат 2 пишет команду словарём (имена полей сети), поэтому новое поле команды не сдвигает старые.
Формат 1 — прежний позиционный список (5–9 полей); он читается и дальше, без пересохранения файла.

Команда такта пишется, только если отличается от прошлой у этого игрока (идёт — не пишем каждый такт);
выстрел, удар и ячейка — разовые, поэтому такт с ними пишется всегда.

Партии лаборатории баланса (tools/lab.py replay) — тот же формат, режим "lab"; если в них подменены
параметры, они записаны в "tuning", и воспроизведение подменяет их так же (иначе партия разошлась бы).

Посмотреть: в игре «Настройки → Дополнительно → Смотреть повторы», или python main.py --replay ФАЙЛ (пробел — пауза, ←/→ — медленнее/быстрее, ↑ — +10 с, R — сначала).
Проверить без окна: python -m duel.replay ФАЙЛ — прогон и сверка итога с записанным.
"""
import gzip
import json
import time
from pathlib import Path

from . import testcmd, tuning
from .commands import Command
from .match import STEP, Match
from .wire import decode_command, encode_command

FORMAT = 2
KEEP = 50                         # сколько последних повторов хранить в папке


def pack(c):
    return encode_command(c)


def unpack(row):
    if isinstance(row, dict):                 # формат 2: поля по именам, неизвестное — мимо
        return decode_command(row)
    move, fire, melee, slot, aim = row[:5]    # формат 1: старый позиционный список
    reach = row[5] if len(row) > 5 else None          # старые повторы — без «до курсора»
    buy = row[6] if len(row) > 6 else None            # и без покупок
    pick = row[7] if len(row) > 7 else None           # выбор после гибели
    swap = tuple(row[8]) if len(row) > 8 and row[8] else None
    return Command(move=tuple(move), fire=fire, melee=melee, use_slot=slot, aim=aim, reach=reach,
                   buy=buy, pick=pick, swap=swap)


def config_snapshot():
    """Все числа и таблицы конфига как текст ({имя: repr}) — повтор играет с ними, даже если с тех пор их поменяли."""
    import ast
    from . import config
    out = {}
    for k, v in vars(config).items():
        if not k.isupper() or callable(v) or k.startswith("_"):
            continue
        r = repr(v)
        try:
            if ast.literal_eval(r) == v:
                out[k] = r
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            pass
    return out


def match_knobs():
    """Имена чисел конфига, от которых зависит ход партии: поле и баланс (с производными таблицами эффектов).
    Боты (их команды записаны), сеть, пути, картинки и обучение ИИ на повтор не влияют — их правка
    старые записи не ломает."""
    from . import config
    from .config import balance, field
    return set(field.__all__) | set(balance.__all__) | (set(config.__all__) - {
        n for m in config._EXPORTS for n in getattr(m, "__all__", ())})


def config_overrides(snapshot):
    """Что подменить, чтобы конфиг стал как в записи: {имя: значение} — только отличающиеся и только те,
    от которых зависит ход партии (match_knobs)."""
    import ast
    from . import config
    out = {}
    knobs = match_knobs()
    for k, r in (snapshot or {}).items():
        if k in knobs and hasattr(config, k) and repr(getattr(config, k)) != r:
            try:
                v = ast.literal_eval(r)
            except (ValueError, SyntaxError):
                continue
            if v != getattr(config, k):       # по значению: у множеств порядок в тексте меняется от запуска к запуску
                out[k] = v
    return out


class Recorder:
    """Пишет партию: start() в первом такте, tick(commands) — каждый такт, action() — тестовые команды."""

    def __init__(self, match, mode, **extra):
        self.head = {"format": FORMAT, "mode": mode, "seed": match.seed,
                     "hp": match.start_hp, "heroes": {p.id: p.hero for p in match.players},
                     "config": config_snapshot(), **extra}
        if match.lives > 1:
            self.head["lives"] = match.lives
        if match.mode != "1v1":
            self.head["team"] = match.mode          # 2×2 (нет поля — 1×1, как в старых записях)
        if getattr(match, "cast_pool", None):
            self.head["casts"] = {t: sorted(k) for t, k in match.cast_pool.items()}   # фиксированные арты
        self.ticks, self.actions = [], []
        self.n = 0                    # тактов записано (номер следующего)
        self.last = {}

    def tick(self, commands):
        changed = {}
        for pid, c in commands.items():
            row = pack(c)
            one_shot = (row["fire"] or row["melee"] or row.get("burn") or row["slot"] is not None
                        or row["buy"] or row["pick"] or row["swap"])
            if one_shot or self.last.get(pid) != row:
                changed[pid] = row
            # разовые нажатия не «держатся»: в следующем такте остаются движение, прицел и reach
            self.last[pid] = {**row, "fire": False, "melee": False, "burn": False, "slot": None,
                              "buy": None, "pick": None, "swap": None}
        if changed:
            self.ticks.append([self.n, changed])
        self.n += 1

    def action(self, pid, msg):
        """Тестовая команда перед тактом n (применяется до шага, как и в игре)."""
        self.actions.append([self.n, pid, msg])

    def data(self, match=None):
        out = {**self.head, "ticks": self.ticks, "actions": self.actions, "length": self.n}
        if match is not None:
            out["result"] = match.summary()
        return out

    def save(self, folder, match=None, sub="replays", keep=None):
        """Записать в folder/sub (sub="" — прямо в folder; старые сверх keep (по умолчанию KEEP) — удалить,
        keep=0 — хранить все).
        Возвращает путь или None."""
        try:
            from .logs import version
            folder = Path(folder) / sub if sub else Path(folder)
            folder.mkdir(parents=True, exist_ok=True)
            name = time.strftime("%Y%m%d-%H%M%S") + f"-{self.head['mode']}-{self.head['seed']}.json.gz"
            path = folder / name
            k = 2
            while path.exists():                  # та же секунда и то же зерно — не затирать
                path = folder / name.replace(".json.gz", f"-{k}.json.gz")
                k += 1
            data = {**self.data(match), "version": version()}
            with gzip.open(path, "wt", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            keep = KEEP if keep is None else keep
            if keep:
                for old in sorted(folder.glob("*.json.gz"))[:-keep]:
                    old.unlink(missing_ok=True)
            return path
        except OSError:
            return None


def folder(cfg=None):
    """Папка повторов игры: из настроек («Дополнительно → Папка с повторами»), пусто — logs/replays."""
    from . import logs, settings
    cfg = settings.load() if cfg is None else cfg
    custom = (cfg.get("replay_dir") or "").strip()
    return Path(custom).expanduser() if custom else logs.log_dir() / "replays"


INDEX = "index.json"               # оглавление папки (лаборатория пишет): {имя файла: summary()} — список сразу


def lab_root():
    """Где лаборатория хранит повторы прогонов: по папке на прогон."""
    from . import logs
    return logs.log_dir() / "lab-replays"


def folders(cfg=None):
    """Папки для экрана «Повторы»: повторы игры, потом проверки тренировок ИИ и прогоны лаборатории (новые первыми)."""
    out = [folder(cfg)]
    try:
        from .ai_runs import eval_folders
        out += eval_folders()
    except (ImportError, OSError):
        pass
    try:
        out += sorted((p for p in lab_root().iterdir() if p.is_dir()), reverse=True)
    except OSError:
        pass
    return out


def summary(data):
    """Строка списка повторов по записи: режим, герои, игроки, победитель, длительность, числа."""
    res = data.get("result") or {}
    if not isinstance(res, dict):
        res = {}
    heroes = data.get("heroes") or {}
    if not isinstance(heroes, dict):
        heroes = {}
    if not all(isinstance(heroes.get(pid), str) for pid in ("blue", "red")):
        # старые записи (0.11.x) хранили в heroes тройки на драфт — для списка берём итоговых героев
        final = res.get("heroes") or {}
        if isinstance(final, dict):
            heroes = {**heroes, **{pid: h for pid, h in final.items() if isinstance(h, str)}}
    players = data.get("players") or {}
    if not isinstance(players, dict):
        players = {}
    return {"mode": data.get("mode", ""), "heroes": heroes, "players": players,
            "winner": res.get("winner"), "time": res.get("time", data.get("length", 0) / 60),
            "tuning": data.get("tuning") or []}


def read_index(path):
    try:
        with open(Path(path) / INDEX, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_index(path, entries):
    """Атомарно: игра может читать оглавление, пока лаборатория его дописывает."""
    tmp = Path(path) / (INDEX + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False)
        tmp.replace(Path(path) / INDEX)
    except OSError:
        pass


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


class Player:
    """Воспроизведение: свой матч с тем же началом, шаг за шагом теми же командами."""

    def __init__(self, data):
        self.data = data
        self.length = int(data.get("length", 0))
        self.undo = None
        self.restart()

    def restart(self):
        d = self.data
        if self.undo is None:                 # числа партии (как были при записи; лаборатория) — до создания матча
            undo_cfg = tuning.apply(config_overrides(d.get("config")))
            try:
                undo_set = tuning.apply(tuning.parse(d.get("tuning") or []))
            except (KeyError, ValueError):
                undo_cfg()
                raise

            def undo():
                undo_set()
                undo_cfg()
            self.undo = undo
        hp = d.get("hp", 10)                  # None — жизни героев (новые записи)
        self.match = Match(None if hp is None else int(hp), int(d["seed"]), d.get("heroes"), d.get("team", "1v1"),
                           lives=int(d.get("lives", 1)))
        if d.get("casts"):
            self.match.cast_pool = {t: set(k) for t, k in d["casts"].items()}
        self.n = 0
        self.ti = self.ai = 0
        self.held = {}                # текущая «держащаяся» команда игрока (движение и прицел)

    @property
    def done(self):
        return self.n >= self.length or bool(self.match.winner)

    def step(self):
        """Один такт повтора. Возвращает события матча."""
        d = self.data
        actions = d.get("actions", [])
        while self.ai < len(actions) and actions[self.ai][0] <= self.n:
            _, pid, msg = actions[self.ai]
            testcmd.run(self.match, None, pid, msg)     # бот повтора не нужен: его команды записаны
            self.ai += 1
        ticks = d.get("ticks", [])
        now = {}
        if self.ti < len(ticks) and ticks[self.ti][0] == self.n:
            now = ticks[self.ti][1]
            self.ti += 1
        commands = {}
        for pid in (p.id for p in self.match.players):     # 2×2 — все четверо
            if pid in now:
                c = unpack(now[pid])
                commands[pid] = c
                # на следующем такте держатся только движение и прицел; разовые поля — нет
                self.held[pid] = encode_command(Command(move=c.move, aim=c.aim, reach=c.reach))
            elif pid in self.held:
                commands[pid] = unpack(self.held[pid])
        self.n += 1
        return self.match.step(STEP, commands)

    def run(self):
        while not self.done:
            self.step()
        return self.match

    def close(self):
        """Вернуть подменённые параметры (повтор закрыт)."""
        if self.undo:
            self.undo()
            self.undo = None


def check(path):
    """Прогнать повтор без окна и сравнить итог с записанным. Возвращает (совпало, текст)."""
    data = load(path)
    player = Player(data)
    m = player.run()
    player.close()
    got, want = m.summary(), data.get("result")
    if want is None:
        return True, f"записанного итога нет; прогон: победил {got['winner']}, {got['time']} с"
    keys = ("winner", "time", "hp", "wave")
    same = all(got.get(k) == want.get(k) for k in keys)
    diff = "" if same else "; ".join(f"{k}: было {want.get(k)}, стало {got.get(k)}" for k in keys
                                     if got.get(k) != want.get(k))
    return same, (f"совпало: победил {got['winner']}, {got['time']} с" if same else f"РАСХОЖДЕНИЕ: {diff}")


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="python -m duel.replay", description="Проверить повтор партии без окна")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args(argv)
    bad = 0
    for f in args.files:
        ok, text = check(f)
        bad += not ok
        print(f"{f}: {text}")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
