"""Обучение ИИ-бота (PPO, сеть-оценщик вариантов). PyTorch нужен только здесь (в игре — duel/ai_policy.py, numpy).

    .venv/bin/python tools/ai_train.py --name all-v2 --minutes 600                  # с нуля, за всех героев
    .venv/bin/python tools/ai_train.py --name all-v2 --minutes 600 --resume         # продолжить
    .venv/bin/python tools/ai_train.py --name all-v2 --minutes 4320 --resume --stop-on-plateau   # до плато (3 суток)

Сеть: оценка варианта = линейная часть по его признакам (веса видны: tools/ai_weights.py) + MLP по
[общие входы → --hidden, признаки варианта → --option-hidden] → --joint → 1. Value и выбор ячейки — от общих.
Сначала — подражание сложному боту на правилах (его выбор = ближайший вариант), потом PPO.

Награда — изменение перевеса (жизни, опыт, деньги и вещи, контроль поля; --reward-*) плюс итог партии.
Решение — раз в DECIDE_EVERY (0,5 с), --gamma по умолчанию — взгляд на HORIZON_S (4 мин).

Соперники: лёгкий, обычный и сложный боты вперемешку — чаще те, кому проигрывает (ничьи не в счёт); когда
против сложного побед > --promote, половина партий — против своих прошлых версий (снимки).

--minutes — время самого обучения: время проверок к нему добавляется (проверки не съедают обучение).
Проверки (раз в --eval-minutes, после конца прошлой; по умолчанию — по одной партии с каждым соперником):
партии против --eval-level, доля очков с 95 % доверительным интервалом,
Elo (сложный бот = ELO_ANCHOR), насколько изменились веса; лучшая по нижней границе интервала —
assets/ai/<имя>-best.json. PLATEAU_EVALS проверок подряд без улучшения — плато (--stop-on-plateau — остановиться).
Итог — assets/ai/<name>.json и ai_runs/<name>/ (log.csv, eval.jsonl, ckpt.pt для --resume).
"""
import argparse
import json
import math
import os
import pickle
import signal
import sys
import time
from collections import deque
from multiprocessing import Pipe, Process
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402

from duel import ai_runs, config, tuning  # noqa: E402
from duel.ai_env import N_ITEMS, Env, input_names  # noqa: E402
from duel.ai_policy import AI_DIR, FORMAT, Policy  # noqa: E402
from duel.config import DECIDE_EVERY, ELO_ANCHOR, HEROES, HORIZON_S, OPTION_MAX, PLATEAU_EVALS  # noqa: E402
from duel.config.bots import CKPT_EVERY, FINAL_EVAL_AFTER, PPO_BC_HALF, PPO_BC_WEIGHT, PPO_VALUE_WARMUP  # noqa: E402
from duel.heroes import PLAYABLE_HEROES  # noqa: E402

RUNS = ROOT / "ai_runs"
LEVELS = ("easy", "normal", "hard")


# ------------------------------------------------------------------ сеть

def _mlp(n_in, sizes):
    layers = []
    for h in sizes:
        layers += [nn.Linear(n_in, h), nn.Tanh()]
        n_in = h
    return nn.Sequential(*layers), n_in


class Net(nn.Module):
    def __init__(self, n_common, n_opt, hidden, option_hidden, joint):
        super().__init__()
        self.trunk, h = _mlp(n_common, hidden)
        self.enc, e = _mlp(n_opt, option_hidden)
        self.joint, j = _mlp(h + e, joint)
        self.score = nn.Linear(j, 1)
        self.linear = nn.Linear(n_opt, 1)
        self.item = nn.Linear(h, N_ITEMS)
        self.value = nn.Linear(h, 1)
        self.sizes = {"hidden": list(hidden), "option_hidden": list(option_hidden), "joint": list(joint)}

    def forward(self, common, opts, mask):
        """common [B, C], opts [B, K, O], mask [B, K] -> (оценки вариантов [B, K], логиты ячеек [B, 5], value [B])."""
        h = self.trunk(common)
        e = self.enc(opts)
        z = self.joint(torch.cat([h[:, None, :].expand(-1, opts.shape[1], -1), e], dim=-1))
        s = self.score(z).squeeze(-1) + self.linear(opts).squeeze(-1)
        return s.masked_fill(~mask, -1e9), self.item(h), self.value(h).squeeze(-1)


def masked(logits, mask):
    return logits.masked_fill(~mask, -1e9)


def remap_inputs(sd, key, old_names, new_names):
    """Входы поменялись (добавились, переставились): столбцы первого слоя key — по именам; новым — нули."""
    if list(old_names) == list(new_names):
        return False
    w = sd[key]
    pos = {n: i for i, n in enumerate(old_names)}
    out = torch.zeros(w.shape[0], len(new_names), dtype=w.dtype)
    kept = 0
    for j, n in enumerate(new_names):
        if n in pos:
            out[:, j] = w[:, pos[n]]
            kept += 1
    sd[key] = out
    print(f"входы {key}: было {len(old_names)}, стало {len(new_names)}, сохранено {kept} — новым нулевые веса")
    return True


def export(net, names, name, info, path=None):
    """Веса в JSON для игры (duel/ai_policy.py, формат 3)."""
    def layer(lin):
        return {"w": lin.weight.detach().cpu().numpy().round(6).tolist(),
                "b": lin.bias.detach().cpu().numpy().round(6).tolist()}

    def chain(seq):
        return [layer(m) for m in seq if isinstance(m, nn.Linear)]
    data = {"format": FORMAT, "name": name, "inputs": list(names[0]), "option_inputs": list(names[1]),
            **net.sizes, "trunk": chain(net.trunk), "opt_enc": chain(net.enc), "joint": chain(net.joint),
            "score": layer(net.score), "linear": layer(net.linear), "item_head": layer(net.item), "info": info}
    AI_DIR.mkdir(parents=True, exist_ok=True)
    path = path or AI_DIR / f"{name}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)
    return path


def batch(obs_list, n_opt):
    """Наблюдения среды -> тензоры: общие [B, C], варианты [B, K, O] (дополнены нулями), маски."""
    B = len(obs_list)
    K = max(1, min(OPTION_MAX, max(len(o[1]) for o in obs_list)))
    common = torch.tensor(np.stack([o[0] for o in obs_list]), dtype=torch.float32)
    opts = torch.zeros(B, K, n_opt)
    mask = torch.zeros(B, K, dtype=torch.bool)
    for b, o in enumerate(obs_list):
        k = min(K, len(o[1]))
        if k:
            opts[b, :k] = torch.from_numpy(o[1][:k])
            mask[b, :k] = True
        else:
            mask[b, 0] = True
    im = torch.tensor(np.array([o[2] for o in obs_list]), dtype=torch.bool)
    return common, opts, mask, im


def pad_to(t, K, fill=0.0):
    """[B, k, ...] -> [B, K, ...] (дополнить по оси вариантов)."""
    if t.shape[1] == K:
        return t
    shape = list(t.shape)
    shape[1] = K - t.shape[1]
    return torch.cat([t, torch.full(shape, fill, dtype=t.dtype)], dim=1)


# ------------------------------------------------------------------ рабочие процессы

def _log_crash(where):
    """Ошибка в партии рабочего: трасса — в ai_runs/errors.log (обучение не останавливается)."""
    import traceback
    with open(RUNS / "errors.log", "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {where}\n{traceback.format_exc()}\n")


def _pack(obs):
    common, rows, im = obs
    return (np.asarray(common, dtype=np.float32),
            np.asarray(rows, dtype=np.float32).reshape(len(rows), -1) if rows else np.zeros((0, 1), np.float32), im)


class Recorder:
    """Партии ИИ-бота — в данные оценщика (папка tools/position_data.py): тот же формат npz, src="ai".
    Номера партий — случайные большие (не пересекаются с партиями ботов на правилах)."""
    CHUNK = 20

    def __init__(self, folder, seed):
        import random
        self.folder, self.buf, self.saved = Path(folder), [], 0
        self.rng = random.Random(seed * 7919 + int(time.time()))
        self.stamp = time.strftime("%Y%m%d-%H%M%S") + f"-ai{seed}"

    def add(self, game):
        snaps, blue_won, length, heroes = game
        self.buf.append((snaps, blue_won, heroes, (1 << 50) + self.rng.getrandbits(48)))
        if len(self.buf) >= self.CHUNK:
            self.flush()

    def flush(self):
        if not self.buf:
            return
        g = self.buf
        A = np.array([s[0] for x in g for s in x[0]], dtype=np.float16)
        B = np.array([s[1] for x in g for s in x[0]], dtype=np.float16)
        y = np.array([x[1] for x in g for _ in x[0]], dtype=np.int8)
        t = np.array([s[2] for x in g for s in x[0]], dtype=np.float32)
        game = np.array([x[3] for x in g for _ in x[0]], dtype=np.int64)
        heroes = np.array([x[2] for x in g for _ in x[0]])
        src = np.array(["ai"] * len(y))
        tmp = self.folder / f".data-{self.stamp}-{self.saved:03d}.npz"
        np.savez_compressed(tmp, a=A, b=B, y=y, t=t, game=game, heroes=heroes, src=src)
        os.replace(tmp, self.folder / f"data-{self.stamp}-{self.saved:03d}.npz")   # сервис не прочтёт полуфайл
        self.saved += 1
        self.buf = []


def parse_casts(text):
    """«fire=rapid,triple;frost=shield» → {"fire": ["rapid", "triple"], "frost": ["shield"]}; пусто — None."""
    out = {}
    for part in filter(None, (x.strip() for x in (text or "").split(";"))):
        hero, _, kinds = part.partition("=")
        out[hero.strip()] = [k.strip() for k in kinds.split(",") if k.strip()]
    return out or None


def worker(conn, n_envs, seed, hero, reward="weights", position="default", record=None, foe=None, casts=None):
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # Ctrl+C — главному процессу: он сам остановит рабочих
    torch.set_num_threads(1)
    envs = [Env(seed=seed * 1000 + k * 17, hero=hero, foe_hero=foe, reward=reward, position=position, casts=casts)
            for k in range(n_envs)]
    rec = Recorder(record, seed) if record else None
    for env in envs:
        env.record = config.EVAL_SNAPSHOT_EVERY if rec else 0.0
    snapshots = {}
    while True:
        cmd, arg = conn.recv()
        if cmd == "opponents":                    # список соперников по средам: (вид, арг)
            for env, spec in zip(envs, arg):
                if spec[0] == "policy":
                    if spec[1] not in snapshots:
                        snapshots[spec[1]] = Policy(json.loads(Path(spec[1]).read_text(encoding="utf-8")))
                    env.opponent = ("policy", snapshots[spec[1]])
                else:
                    env.opponent = tuple(spec)
            conn.send(True)
        elif cmd == "reset":
            conn.send([_pack(env.reset()) for env in envs])
        elif cmd == "step":
            out = []
            for env, a in zip(envs, arg):
                try:
                    obs, r, done, result = env.step(a)
                except Exception:                 # noqa: BLE001 — ошибка правил в одной партии: в журнал, партия заново
                    _log_crash("партия ИИ")
                    out.append((_pack(env.reset()), 0.0, True, ("error", 0.0, "error")))
                    continue
                info = None
                if done:
                    who = env.opponent[0] if env.opponent[0] != "policy" else "self"
                    info = (result, env.match.match_time, who)
                    if rec and env.finished:
                        rec.add(env.finished)     # партия ИИ — оценщику
                    obs = env.reset()
                out.append((_pack(obs), r, done, info))
            conn.send(out)
        elif cmd == "imitate":                    # бот на правилах играет — записываем его выбор
            want, out = arg, []
            for env in envs:
                env.opponent = ("hard", "hero") if env.opponent[0] == "policy" else env.opponent
            for env in envs:
                env.record = 0.0                  # подражание — партии бота на правилах, не ИИ: не записываем
            while len(out) < want:
                for env in envs:
                    try:
                        obs = env.bot.observation()
                        _, _, done, _, action = env.rule_step()
                    except Exception:             # noqa: BLE001
                        _log_crash("подражание")
                        env.reset()
                        continue
                    out.append((*_pack(obs), action[0], action[1]))
                    if done:
                        env.reset()
            for env in envs:
                env.record = config.EVAL_SNAPSHOT_EVERY if rec else 0.0
            conn.send(out)
        elif cmd == "close":
            if rec:
                rec.flush()
            conn.send(True)
            return


class Pool:
    def __init__(self, workers, n_envs, hero, seed, reward="weights", position="default", record=None, foe=None,
                 casts=None):
        self.conns, self.procs = [], []
        for w in range(workers):
            a, b = Pipe()
            p = Process(target=worker, args=(b, n_envs, seed + w, hero, reward, position, record, foe, casts),
                        daemon=True)
            p.start()
            self.conns.append(a)
            self.procs.append(p)
        self.n = workers * n_envs
        self.per = n_envs

    def call(self, cmd, args=None):
        for k, c in enumerate(self.conns):
            c.send((cmd, args if isinstance(args, int) else None if args is None else args[k * self.per:(k + 1) * self.per]))
        out = []
        for c in self.conns:
            r = c.recv()
            out += r if isinstance(r, list) else []
        return out

    def close(self):
        for c in self.conns:
            try:
                c.send(("close", None))
            except OSError:
                pass
        for c in self.conns:                      # рабочие дописывают записанные партии — подождать
            try:
                if c.poll(30):
                    c.recv()
            except (OSError, EOFError):
                pass


# ------------------------------------------------------------------ обучение

def imitate(net, opt, pool, n, n_opt, progress=lambda share: None, stop=lambda: False, epochs=6, keep=None):
    """Подражание: сеть учится выбирать тот же вариант (ближайший к делу сложного бота) и ячейку.
    keep — папка, куда складываются собранные решения кусками: остановили посередине — следующий запуск
    дособирает остаток, а не начинает заново. Вернёт True, если подражание закончено (сеть обучена)."""
    t0 = time.time()
    chunk = 2000 * len(pool.conns)
    data = []
    parts = sorted(keep.glob("imitate-*.pkl")) if keep else []
    for p in parts:
        data += pickle.loads(p.read_bytes())
    if data:
        print(f"подражание: продолжаю, уже собрано {len(data)} решений", flush=True)
        progress(min(1.0, len(data) / n))
    while len(data) < n and not stop():
        got = pool.call("imitate", max(1, min(chunk, n - len(data)) // len(pool.conns)))
        data += got
        if keep:
            tmp = keep / "imitate.tmp"
            tmp.write_bytes(pickle.dumps(got, protocol=5))
            tmp.replace(keep / f"imitate-{len(parts):04d}.pkl")
            parts.append(keep / f"imitate-{len(parts):04d}.pkl")
        progress(min(1.0, len(data) / n))
    if len(data) < n:                         # остановили — доучимся в следующий раз
        return False
    print(f"подражание: {len(data)} решений бота на правилах за {time.time() - t0:.0f} с", flush=True)
    ce = nn.CrossEntropyLoss()
    for epoch in range(epochs):
        perm = np.random.permutation(len(data))
        total = right = 0.0
        for s in range(0, len(data), 512):
            idx = perm[s:s + 512]
            common, opts, mask, im = batch([data[i][:3] for i in idx], n_opt)
            label = torch.tensor([min(data[i][3], opts.shape[1] - 1) for i in idx])
            item = torch.tensor([data[i][4] for i in idx])
            sl, il, _ = net(common, opts, mask)
            loss = ce(sl, label) + ce(masked(il, im), item)
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(idx)
            right += float((sl.argmax(-1) == label).sum())
        print(f"  эпоха {epoch + 1}: потеря {total / len(data):.3f}, вариант как у правил {100 * right / len(data):.0f}%",
              flush=True)
    for p in parts:                           # сеть обучена — куски больше не нужны
        p.unlink(missing_ok=True)
    return True


def wilson(score, n, z=1.96):
    """95 % доверительный интервал доли (score — очки: победа 1, ничья ½)."""
    if n <= 0:
        return 0.0, 1.0
    p = score / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - r) / d), min(1.0, (c + r) / d)


def elo(p):
    p = min(0.99, max(0.01, p))
    return ELO_ANCHOR + 400 * math.log10(p / (1 - p))


def flat_params(net):
    return torch.cat([p.detach().reshape(-1) for p in net.parameters()]).clone()


def opponent_shares(stats):
    """Доли уровней бота по поражениям: кому чаще проигрывает — с тем чаще играет (ничьи не в счёт)."""
    out = {}
    for lv in LEVELS:
        w, lose = stats[lv]["win"], stats[lv]["loss"]
        out[lv] = 0.15 + (lose + 1) / (w + lose + 2)
    total = sum(out.values())
    return {lv: v / total for lv, v in out.items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", required=True)
    ap.add_argument("--hero", choices=HEROES, help="учить за этого героя (по умолчанию — за случайного): " + ", ".join(HEROES))
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--envs", type=int, default=6, help="сред на процесс")
    ap.add_argument("--rollout", type=int, default=64, help="решений на среду за обновление")
    ap.add_argument("--hidden", default="512,512", help="общие входы: слои")
    ap.add_argument("--option-hidden", default="256", help="признаки варианта: слои")
    ap.add_argument("--joint", default="256", help="после объединения: слои")
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--batch", type=int, default=512)
    ap.add_argument("--gamma", type=float, default=1 - DECIDE_EVERY / HORIZON_S,
                    help=f"горизонт: по умолчанию взгляд на {HORIZON_S} с партии")
    ap.add_argument("--lam", type=float, default=0.95)
    ap.add_argument("--clip", type=float, default=0.2)
    ap.add_argument("--entropy", type=float, default=0.01)
    ap.add_argument("--promote", type=float, default=0.55, help="доля побед над сложным, после которой — самоигра")
    ap.add_argument("--snapshot", type=int, default=25, help="раз в столько обновлений — снимок для самоигры")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--imitate", type=int, default=40000,
                    help="сначала — решений бота на правилах для подражания (0 — учиться с нуля)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--strategies", default="hero",
                    help="стратегии бота-соперника по средам через запятую: hero,rush,kite,farm,turtle")
    ap.add_argument("--vs", choices=("mix", "self", "bot"), default="mix",
                    help="после сложного: mix — пополам бот и свои снимки, self — только снимки, bot — только бот")
    ap.add_argument("--set", action="append", default=[], help="подменить число на весь прогон: ИМЯ=знач")
    ap.add_argument("--wall", action="store_true",
                    help="--minutes — на весь запуск, с подражанием и проверками (сервис: кусок не растягивается)")
    ap.add_argument("--no-final-eval", action="store_true",
                    help="без итоговой проверки в конце (сервис: проверки идут по расписанию через все запуски)")
    ap.add_argument("--init", default=None, help="ckpt.pt прошлого задания: начать с этой сети, без подражания")
    ap.add_argument("--foe", choices=HEROES, default=None, help="соперник всегда этот герой (учебный план)")
    ap.add_argument("--casts", default="", help="фиксированные арты: герой=каст,каст;герой=… (лавка продаёт только их)")
    ap.add_argument("--eval-minutes", type=float, default=60, help="проверка раз в столько минут")
    ap.add_argument("--record-position", default=None,
                    help="папка данных оценщика (ai_runs/position/<поколение>): партии ИИ-бота — туда, оценщику")
    ap.add_argument("--eval-games", type=int, default=1,
                    help="проверочных партий на каждую пару героев (основное — обучение: проверка короткая)")
    ap.add_argument("--eval-self", type=int, default=0, help="и столько партий против лучшей прошлой сети (Elo)")
    ap.add_argument("--save-games", type=int, default=4, help="сколько проверочных партий сохранять повторами")
    ap.add_argument("--save-every", type=float, default=60, help="повторы проверки — не чаще раза в столько минут")
    ap.add_argument("--eval-level", default="hard", help="бот в проверке")
    ap.add_argument("--stop-on-plateau", action="store_true", help=f"остановиться после {PLATEAU_EVALS} проверок без улучшения")
    ap.add_argument("--max-time", type=float, default=config.AI_MAX_TIME,
                    help="страховка от зависшей партии, с: дошло — итог по перевесу (ничьих нет)")
    ap.add_argument("--time-tax", type=float, default=0.0, help="штраф за каждую секунду партии")
    for k in ("hp", "xp", "wealth", "land"):
        ap.add_argument(f"--reward-{k}", type=float, default=getattr(config, f"REWARD_{k.upper()}"),
                        help=f"вес перевеса: {k} (по умолчанию REWARD_{k.upper()})")
    ap.add_argument("--reward", choices=("position", "weights"), default="position",
                    help="награда: position — изменение шанса победы по оценщику положения; weights — перевес "
                         "с весами --reward-*")
    ap.add_argument("--position", default=None,
                    help="файл оценщика положения (по умолчанию assets/ai/<POSITION_FILE>.json)")
    a = ap.parse_args(argv)
    casts = parse_casts(a.casts)
    from duel.ai_env import POSITION_DIR
    if a.position is None:                   # не указан: по награде position — файл по умолчанию (обязателен),
        a.position = str(POSITION_DIR / f"{config.POSITION_FILE}.json") if a.reward == "position" else "default"
    #                                          по weights — оценщик для признаков вариантов, если есть
    if a.reward == "position" and not Path(a.position).exists():
        sys.exit(f"награда по оценщику положения, а файла {a.position} нет.\n"
                 f"  собрать данные: .venv/bin/python tools/position_data.py --name v1 --games 3000\n"
                 f"  обучить:        .venv/bin/python tools/position_train.py --data v1 --out {config.POSITION_FILE}\n"
                 f"  или учить по-старому: --reward weights")
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    torch.set_num_threads(max(1, min(4, (os.cpu_count() or 2) // 2)))
    tuning.apply(tuning.parse(a.set))        # до рабочих процессов: они наследуют подменённые числа
    for k in ("hp", "xp", "wealth", "land"):
        setattr(config, f"REWARD_{k.upper()}", getattr(a, f"reward_{k}"))
    import duel.ai_env as ai_env_module
    ai_env_module.MAX_TIME = a.max_time
    ai_env_module.REWARD_TIME = a.time_tax
    run = RUNS / a.name
    run.mkdir(parents=True, exist_ok=True)
    (run / "STOP").unlink(missing_ok=True)
    from duel.logs import version
    passport = ai_runs.read_json(run / "run.json", {}) or {}
    passport.update({"name": a.name, "hero": a.hero, "set": a.set, "args": vars(a), "pid": os.getpid(),
                     "version": version(), "commit": ai_runs.git_commit(), "dirty": ai_runs.git_dirty(),
                     "eval_minutes": a.eval_minutes, "format": FORMAT})
    passport.setdefault("started", time.time())
    ai_runs.write_json(run / "run.json", passport)

    def phase(text, share=None):
        old = ai_runs.read_json(run / "status.json", {}) or {}
        old.update({"state": "running", "at": time.time(), "phase": text, "phase_share": share})
        ai_runs.write_json(run / "status.json", old)
        print(f"[{time.strftime('%H:%M:%S')}] {text}" + (f" — {100 * share:.0f}%" if share is not None else ""),
              flush=True)

    print(f"прогон {a.name}: герой {a.hero or 'любой'}, {a.minutes:g} мин, {a.workers} процессов, gamma {a.gamma:.4f}; "
          f"папка {run}", flush=True)
    phase("запуск процессов")
    names = input_names()
    n_common, n_opt = len(names[0]), len(names[1])
    sizes = [[int(x) for x in s.split(",") if x] for s in (a.hidden, a.option_hidden, a.joint)]
    net = Net(n_common, n_opt, *sizes)
    opt = torch.optim.Adam(net.parameters(), lr=a.lr)
    print(f"входов: общих {n_common}, у варианта {n_opt}; весов в сети {sum(p.numel() for p in net.parameters()):,}",
          flush=True)
    state = {"updates": 0, "decisions": 0, "games": 0, "seconds": 0.0, "snapshots": [], "selfplay": False,
             "best_lb": -1.0, "plateau": 0, "evals": 0, "imitated": False, "eval_seconds": 0.0,
             "vs": {lv: {"win": 0, "loss": 0} for lv in LEVELS}}
    if a.resume and (run / "ckpt.pt").exists():
        ck = torch.load(run / "ckpt.pt", weights_only=False)
        old = ck.get("names", names)
        changed = remap_inputs(ck["net"], "trunk.0.weight", old[0], names[0])
        changed |= remap_inputs(ck["net"], "enc.0.weight", old[1], names[1])
        changed |= remap_inputs(ck["net"], "linear.weight", old[1], names[1])
        net.load_state_dict(ck["net"])
        if not changed:
            opt.load_state_dict(ck["opt"])
        state.update(ck["state"])
        print(f"продолжаю: обновлений {state['updates']}, решений {state['decisions']}"
              + (", самоигра" if state["selfplay"] else ""), flush=True)
    elif a.init and Path(a.init).exists():    # новое задание учебного плана — с сети прошлого, без подражания
        ck = torch.load(a.init, weights_only=False)
        old = ck.get("names", names)
        remap_inputs(ck["net"], "trunk.0.weight", old[0], names[0])
        remap_inputs(ck["net"], "enc.0.weight", old[1], names[1])
        remap_inputs(ck["net"], "linear.weight", old[1], names[1])
        net.load_state_dict(ck["net"])
        state["imitated"] = True               # подражания не будет; критик всё равно сначала доучится
        torch.save({"net": net.state_dict(), "names": names}, run / "imitation.pt")   # якорь — прошлое задание
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "names": names, "state": state},
                   run / "ckpt.pt")
        print(f"начинаю с сети {a.init}", flush=True)
    record = None
    if a.record_position:                     # партии ИИ — в данные оценщика, если входы те же
        from duel.position import input_names as position_names
        folder = Path(a.record_position)
        names_file = folder / "names.json"
        if names_file.exists() and json.loads(names_file.read_text(encoding="utf-8")) != position_names():
            print(f"{folder}: входы оценщика другие — партии ИИ не записываю", flush=True)
        else:
            folder.mkdir(parents=True, exist_ok=True)
            names_file.write_text(json.dumps(position_names()), encoding="utf-8")
            record = str(folder)
    pool = Pool(a.workers, a.envs, a.hero, a.seed + state["updates"], a.reward, a.position, record, a.foe, casts)
    recent = deque(maxlen=300)            # итоги последних партий: (итог, у кого)
    log = open(run / "log.csv", "a", encoding="utf-8")
    if log.tell() == 0:
        log.write("update,decisions,games,minutes,win,win_easy,win_normal,win_hard,reward,length,entropy,value_loss\n")
    strategies = [s.strip() for s in a.strategies.split(",") if s.strip()] or ["hero"]

    def opponents():
        """Соперник каждой среды: уровни вперемешку по долям; в самоигре — половина против снимков."""
        shares = opponent_shares(state["vs"])
        out = []
        acc, cuts = 0.0, []
        for lv in LEVELS:
            acc += shares[lv]
            cuts.append((acc, lv))
        for k in range(pool.n):
            if state["selfplay"] and state["snapshots"] and a.vs != "bot" and (k % 2 or a.vs == "self"):
                out.append(("policy", state["snapshots"][k % len(state["snapshots"])]))
                continue
            x = (k + 0.5) / pool.n
            lv = next(lv for c, lv in cuts if x <= c + 1e-9)
            out.append((lv, strategies[k % len(strategies)]))
        return out

    pool.call("opponents", opponents())
    obs_list = pool.call("reset")
    t_wall = time.time() + a.minutes * 60      # --wall: весь запуск (подражание и проверки тоже) — не дольше этого
    if a.imitate and not state["updates"] and not state["imitated"]:
        phase("подражание боту", 0.0)
        t_im = time.time()

        def im_progress(share):
            left = (time.time() - t_im) * (1 - share) / max(share, 1e-6)
            phase(f"подражание боту, осталось ~{left / 60:.0f} мин", share)
        state["imitated"] = imitate(net, opt, pool, a.imitate, n_opt, im_progress,
                                    lambda: ai_runs.stop_requested(a.name) or (a.wall and time.time() > t_wall),
                                    keep=run)
        if not state["imitated"] and a.wall:  # время куска вышло посреди подражания: собранное — на диске, дальше потом
            print("время куска вышло во время подражания — продолжу в следующий раз", flush=True)
            pool.close()
            log.close()
            return 0
        if state["imitated"]:                 # сразу на диск: оборвётся дальше — подражание не повторять
            torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "names": names, "state": state},
                       run / "ckpt.pt")
            torch.save({"net": net.state_dict(), "names": names}, run / "imitation.pt")   # якорь для KL
        pool.call("opponents", opponents())
        obs_list = pool.call("reset")
    t_end = [t_wall if a.wall else time.time() + a.minutes * 60]   # без --wall проверки сдвигают срок (evaluate)
    t0 = time.time()
    last = {"win": 0.0}
    prev_params = [flat_params(net)]

    def status(kind, text="обучение"):
        ai_runs.write_json(run / "status.json", {
            "state": kind, "at": time.time(), "phase": text, "updates": state["updates"], "games": state["games"],
            "decisions": state["decisions"], "minutes": round((time.time() - t0) / 60 + state["seconds"] / 60, 1),
            "opponent": "mix" + ("+self" if state["selfplay"] else ""), "win": round(last["win"], 3),
            "ends_at": t_end[0], "best_lb": state["best_lb"], "plateau": state["plateau"]})

    saved_at = [None]

    def evaluate(final=False):
        started = time.time()
        try:
            return run_eval(final)
        except KeyboardInterrupt:
            raise
        except Exception:                     # noqa: BLE001 — ночной прогон не должен падать из-за проверки
            import traceback
            with open(run / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] проверка после {state['updates']} обновлений\n"
                        f"{traceback.format_exc()}\n")
            print(f"  проверка упала (подробности — {run / 'errors.log'}), обучение продолжается", flush=True)
            return None
        finally:
            if not final and not a.wall:
                t_end[0] += time.time() - started   # время проверки — не за счёт обучения

    def run_eval(final=False):
        """Проверка: сеть без случайности против бота; итоги — eval.jsonl, сводка — eval_summary.jsonl."""
        status("running", "проверка")
        print(f"[{time.strftime('%H:%M:%S')}] проверка против {a.eval_level} после {state['updates']} обновлений…",
              flush=True)
        info = {k: state[k] for k in ("updates", "decisions", "games")}
        info.update(hero=a.hero)
        path = export(net, names, a.name, info)
        net_copy = run / "net.json"
        net_copy.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        save_dir = run / "eval" / f"{a.name}-u{state['updates']:04d}"
        save = a.save_games > 0 and (final or saved_at[0] is None or time.time() - saved_at[0] >= a.save_every * 60)
        heroes = [a.hero] if a.hero else list(PLAYABLE_HEROES)
        jobs, k = [], 0
        best_path = AI_DIR / f"{a.name}-best.json"
        for h in heroes:
            for f in ([a.foe] if a.foe else PLAYABLE_HEROES):
                if f == h:
                    continue
                for g in range(a.eval_games):
                    k += 1
                    jobs.append({"run": a.name, "update": state["updates"], "net": str(net_copy), "position": a.position, "hero": h, "foe": f,
                                 # стороны — по очереди (и при одной партии на соперника)
                                 "side": "blue" if k % 2 == 0 else "red", "seed": 900000 + k, "level": a.eval_level,
                                 "set": a.set, "save_dir": None, "max_time": a.max_time, "casts": casts})
        if a.eval_self and best_path.exists():
            for g in range(a.eval_self):
                h = heroes[g % len(heroes)]
                f = [x for x in PLAYABLE_HEROES if x != h][g % (len(PLAYABLE_HEROES) - 1)]
                jobs.append({"run": a.name, "update": state["updates"], "net": str(net_copy), "position": a.position, "hero": h, "foe": f,
                             "side": "blue" if g % 2 == 0 else "red", "seed": 950000 + g,
                             "level": f"net:{best_path}", "set": a.set, "save_dir": None, "max_time": a.max_time,
                             "casts": casts})
        if save:
            saved_at[0] = time.time()
            step = max(1, len(jobs) // a.save_games)
            for job in jobs[::step][:a.save_games]:
                job["save_dir"] = str(save_dir)
        from multiprocessing import get_context
        from duel.lab import lower_priority, save_index
        t = time.time()
        with get_context("spawn").Pool(a.workers, initializer=lower_priority) as ep:
            results = list(ep.imap_unordered(ai_runs.play_eval, jobs, chunksize=2))
        if save:
            save_index(save_dir, [r for r in results if "entry" in r])
        with open(run / "eval.jsonl", "a", encoding="utf-8") as f:
            for r in results:
                r.pop("entry", None)
                f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
        vs_bot = [r for r in results if not str(r["level"]).startswith("net:")]
        vs_self = [r for r in results if str(r["level"]).startswith("net:")]
        score = sum(r["result"] == "win" for r in vs_bot)
        n = len(vs_bot)
        lo, hi = wilson(score, n)
        p = score / max(1, n)
        now = flat_params(net)
        delta = float((now - prev_params[0]).norm() / (prev_params[0].norm() + 1e-9))
        prev_params[0] = now
        summary = {"update": state["updates"], "minutes": round((time.time() - t0) / 60 + state["seconds"] / 60, 1),
                   "games": n, "score": round(p, 3), "ci": [round(lo, 3), round(hi, 3)], "elo": round(elo(p)),
                   "weights_change": round(delta, 4), "at": time.time()}
        if vs_self:
            s2 = sum(r["result"] == "win" for r in vs_self)
            summary["vs_best"] = round(s2 / len(vs_self), 3)
        state["evals"] += 1
        if lo > state["best_lb"]:
            state["best_lb"] = lo
            state["plateau"] = 0
            best_path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
            summary["best"] = True
        else:
            state["plateau"] += 1
        summary["plateau"] = state["plateau"]
        with open(run / "eval_summary.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(summary, ensure_ascii=False) + "\n")
        print(f"  проверка против {a.eval_level}: очков {100 * p:.0f}% из {n} партий "
              f"(95 %: {100 * lo:.0f}–{100 * hi:.0f}%), Elo {elo(p):.0f}, веса изменились на {100 * delta:.1f}%"
              + (f", против лучшей {100 * summary['vs_best']:.0f}%" if vs_self else "")
              + (" — новая лучшая" if summary.get("best") else f" — без улучшения {state['plateau']} раз подряд")
              + f"  ({time.time() - t:.0f} с)", flush=True)
        return summary

    status("running")
    anchor = None                             # сеть сразу после подражания: возле неё держимся первое время (KL)
    if (run / "imitation.pt").exists():
        ck_im = torch.load(run / "imitation.pt", weights_only=False)
        if ck_im.get("names") == names:
            anchor = Net(n_common, n_opt, *sizes)
            anchor.load_state_dict(ck_im["net"])
            anchor.eval()
            for prm in anchor.parameters():
                prm.requires_grad_(False)

    def trained():
        """Секунды обучения за все запуски — по ним, а не по часам этого запуска, назначаются проверки:
        короткие запуски вперемешку с остановками тоже доходят до проверки."""
        return time.time() - t0 + state["seconds"]

    def eval_due():
        return bool(a.eval_minutes) and trained() - state["eval_seconds"] >= a.eval_minutes * 60

    if a.eval_minutes and not state["updates"] and not ai_runs.stop_requested(a.name):
        evaluate()                            # нулевая проверка: с чего начали (после подражания)
        state["eval_seconds"] = trained()     # следующая — через eval_minutes после конца этой (проверка бывает долгой)
        status("running")
    plateau_stop = False
    try:
        while time.time() < t_end[0] and not ai_runs.stop_requested(a.name) and not plateau_stop:
            buf = {k: [] for k in ("common", "opts", "mask", "im", "a", "it", "logp", "val", "rew", "done")}
            ep_lengths = []
            for _ in range(a.rollout):
                common, opts, mask, im = batch(obs_list, n_opt)
                with torch.no_grad():
                    sl, il, v = net(common, opts, mask)
                    da = torch.distributions.Categorical(logits=sl)
                    di = torch.distributions.Categorical(logits=masked(il, im))
                    act, it = da.sample(), di.sample()
                    logp = da.log_prob(act) + di.log_prob(it)
                out = pool.call("step", list(zip(act.tolist(), it.tolist())))
                for k, name in ((common, "common"), (opts, "opts"), (mask, "mask"), (im, "im"), (act, "a"), (it, "it"),
                                (logp, "logp"), (v, "val")):
                    buf[name].append(k)
                buf["rew"].append(torch.tensor([o[1] for o in out], dtype=torch.float32))
                buf["done"].append(torch.tensor([float(o[2]) for o in out]))
                for o in out:
                    if o[3] is not None:
                        result, length, who = o[3]
                        if result == "error":
                            continue
                        recent.append((result, who))
                        if who in state["vs"]:
                            state["vs"][who][result] += 1
                        ep_lengths.append(length)
                        state["games"] += 1
                obs_list = [o[0] for o in out]
                state["decisions"] += pool.n
            with torch.no_grad():
                last_v = net(*batch(obs_list, n_opt)[:3])[2]
            T = a.rollout
            adv = torch.zeros(T, pool.n)
            gae = torch.zeros(pool.n)
            for t in reversed(range(T)):
                nv = last_v if t == T - 1 else buf["val"][t + 1]
                nonterm = 1.0 - buf["done"][t]
                delta = buf["rew"][t] + a.gamma * nv * nonterm - buf["val"][t]
                gae = delta + a.gamma * a.lam * nonterm * gae
                adv[t] = gae
            ret = adv + torch.stack(buf["val"])
            K = max(x.shape[1] for x in buf["opts"])
            flat = {"common": torch.cat(buf["common"]),
                    "opts": torch.cat([pad_to(x, K) for x in buf["opts"]]),
                    "mask": torch.cat([pad_to(x, K, False) for x in buf["mask"]]),
                    "im": torch.cat(buf["im"]), "a": torch.cat(buf["a"]), "it": torch.cat(buf["it"]),
                    "logp": torch.cat(buf["logp"])}
            adv_f, ret_f = adv.reshape(-1), ret.reshape(-1)
            adv_f = (adv_f - adv_f.mean()) / (adv_f.std() + 1e-8)
            n = adv_f.shape[0]
            ent_sum = vloss_sum = 0.0
            steps = 0
            warm = state["imitated"] and state["updates"] < PPO_VALUE_WARMUP   # учим только критика
            bc = PPO_BC_WEIGHT * 0.5 ** (state["updates"] / PPO_BC_HALF) if anchor is not None else 0.0
            if warm and state["updates"] == 0:
                print(f"  первые {PPO_VALUE_WARMUP} обновлений — только оценка ценности (выбор стоит на месте)",
                      flush=True)
            for _ in range(a.epochs):
                perm = torch.randperm(n)
                for s in range(0, n, a.batch):
                    idx = perm[s:s + a.batch]
                    sl, il, v = net(flat["common"][idx], flat["opts"][idx], flat["mask"][idx])
                    da = torch.distributions.Categorical(logits=sl)
                    di = torch.distributions.Categorical(logits=masked(il, flat["im"][idx]))
                    logp = da.log_prob(flat["a"][idx]) + di.log_prob(flat["it"][idx])
                    ratio = torch.exp(logp - flat["logp"][idx])
                    pg = -torch.min(ratio * adv_f[idx], torch.clamp(ratio, 1 - a.clip, 1 + a.clip) * adv_f[idx]).mean()
                    vloss = ((v - ret_f[idx]) ** 2).mean()
                    ent = (da.entropy() + di.entropy()).mean()
                    if warm:
                        loss = 0.5 * vloss
                    else:
                        loss = pg + 0.5 * vloss - a.entropy * ent
                        if bc > 0.01:             # держаться возле подражания: KL(якорь ‖ сеть) по выбору и ячейке
                            with torch.no_grad():
                                rsl, ril, _ = anchor(flat["common"][idx], flat["opts"][idx], flat["mask"][idx])
                            ra = torch.distributions.Categorical(logits=rsl)
                            ri = torch.distributions.Categorical(logits=masked(ril, flat["im"][idx]))
                            kl = torch.distributions.kl_divergence(ra, da) + torch.distributions.kl_divergence(ri, di)
                            loss = loss + bc * kl.mean()
                    opt.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                    opt.step()
                    ent_sum += float(ent.detach())
                    vloss_sum += float(vloss.detach())
                    steps += 1
            state["updates"] += 1
            vs_rule = [r for r, who in recent if who != "self"]
            win = sum(r == "win" for r in vs_rule) / len(vs_rule) if vs_rule else 0.0
            by = {}
            for lv in LEVELS:
                rs = [r for r, who in recent if who == lv]
                by[lv] = sum(r == "win" for r in rs) / len(rs) if rs else 0.0
            minutes = (time.time() - t0) / 60 + state["seconds"] / 60
            mean_r = float(torch.stack(buf["rew"]).sum()) / max(1, len(ep_lengths))
            log.write(f"{state['updates']},{state['decisions']},{state['games']},{minutes:.1f},{win:.3f},"
                      f"{by['easy']:.3f},{by['normal']:.3f},{by['hard']:.3f},{mean_r:.3f},"
                      f"{(sum(ep_lengths) / len(ep_lengths)) if ep_lengths else 0:.1f},"
                      f"{ent_sum / steps:.3f},{vloss_sum / steps:.4f}\n")
            log.flush()
            last.update(win=win)
            status("running")
            print(f"обн. {state['updates']:4}  решений {state['decisions']:>9}  партий {state['games']:>6}  "
                  f"{minutes:6.1f} мин  побед {100 * win:3.0f}% (лёгкий {100 * by['easy']:3.0f}, обычный "
                  f"{100 * by['normal']:3.0f}, сложный {100 * by['hard']:3.0f})  "
                  f"энтропия {ent_sum / steps:.2f}", flush=True)
            if state["updates"] % 5 == 0:      # доли соперников — по свежим итогам
                pool.call("opponents", opponents())
            hard = [r for r, who in recent if who == "hard"]
            if not state["selfplay"] and len(hard) >= 100 and sum(r == "win" for r in hard) / len(hard) > a.promote:
                state["selfplay"] = True
                print("  → побед над сложным больше порога: дальше половина партий — против своих снимков", flush=True)
            if eval_due():
                evaluate()
                state["eval_seconds"] = trained()  # отсчёт — от конца проверки: долгая проверка не тянет за собой следующую
                if a.stop_on_plateau and state["plateau"] >= PLATEAU_EVALS:
                    print(f"  плато: {PLATEAU_EVALS} проверок без улучшения — останавливаюсь", flush=True)
                    plateau_stop = True
            if state["updates"] % CKPT_EVERY == 0:   # часто на диск: выключили компьютер — потеряно немного
                torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "names": names,
                            "state": {**state, "seconds": trained()}}, run / "ckpt.pt")
            if state["updates"] % a.snapshot == 0:
                info = {k: state[k] for k in ("updates", "decisions", "games")}
                info.update(hero=a.hero, win_vs_rule=round(win, 3))
                path = export(net, names, a.name, info)
                if state["selfplay"]:
                    snap = run / f"snap-{state['updates']}.json"
                    snap.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
                    state["snapshots"] = (state["snapshots"] + [str(snap)])[-5:]
                    pool.call("opponents", opponents())
                torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "names": names,
                            "state": {**state, "seconds": minutes * 60}}, run / "ckpt.pt")
    except KeyboardInterrupt:
        print("\nостановка: сохраняю сеть и делаю итоговую проверку (ещё раз Ctrl+C — без проверки)…", flush=True)
        (run / "STOP").touch()
    finally:
        minutes = (time.time() - t0) / 60 + state["seconds"] / 60
        info = {k: state[k] for k in ("updates", "decisions", "games")}
        info.update(hero=a.hero, minutes=round(minutes, 1))
        path = export(net, names, a.name, info)
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "names": names,
                    "state": {**state, "seconds": minutes * 60}}, run / "ckpt.pt")
        pool.close()
        log.close()
        stopped = ai_runs.stop_requested(a.name)
        try:
            # итоговая — только если с прошлой проверки обучались заметно: короткий запуск не ждёт её зря
            if state["updates"] and a.eval_minutes and not a.no_final_eval \
                    and minutes * 60 - state["eval_seconds"] > FINAL_EVAL_AFTER:
                evaluate(final=True)
        except KeyboardInterrupt:
            print("итоговая проверка пропущена", flush=True)
        status("stopped" if stopped else "finished")
        (run / "STOP").unlink(missing_ok=True)
        print(f"\nсеть: {path}\nлучшая: {AI_DIR / (a.name + '-best.json')}\n"
              f"веса: .venv/bin/python tools/ai_weights.py {a.name}")


if __name__ == "__main__":
    main()
