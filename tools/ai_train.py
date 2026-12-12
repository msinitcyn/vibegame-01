"""Обучение ИИ-бота (PPO). PyTorch нужен только здесь — игре он не нужен (сеть в игре — duel/ai_policy.py).

    .venv/bin/python tools/ai_train.py --name fire-v1 --hero fire --minutes 30
    .venv/bin/python tools/ai_train.py --name fire-v1 --hero fire --minutes 60 --resume     # продолжить
    .venv/bin/python tools/ai_train.py --name all-v1 --minutes 120                         # за всех героев

Соперники: бот на правилах лёгкий → обычный → сложный (следующий — когда ИИ выигрывает у текущего больше
--promote); после сложного — пополам: сложный и свои прошлые версии (снимок раз в --snapshot обновлений).
Каждое обновление — строка журнала: решений, партий, побед %, у кого, награда, длина партии, энтропия.
Итог — assets/ai/<name>.json (веса для игры) и ai_runs/<name>/ (журнал, контрольная точка для --resume).
Проверить в лаборатории: .venv/bin/python tools/lab.py report --games 600 --blue ai:<name> --red hard
"""
import argparse
import json
import os
import signal
import sys
import time
from collections import deque
from multiprocessing import Pipe, Process
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from duel.config import HEROES  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402

from duel.ai_env import GOALS, N_ITEMS, Env, obs_size  # noqa: E402
from duel.ai_policy import AI_DIR, FORMAT  # noqa: E402
from duel import ai_runs, tuning  # noqa: E402
from duel.heroes import PLAYABLE_HEROES  # noqa: E402

RUNS = ROOT / "ai_runs"
LEVELS = ("easy", "normal", "hard")


# ------------------------------------------------------------------ сеть

class Net(nn.Module):
    def __init__(self, n_obs, hidden):
        super().__init__()
        layers, n = [], n_obs
        for h in hidden:
            layers += [nn.Linear(n, h), nn.Tanh()]
            n = h
        self.trunk = nn.Sequential(*layers)
        self.goal = nn.Linear(n, len(GOALS))
        self.item = nn.Linear(n, N_ITEMS)
        self.value = nn.Linear(n, 1)
        self.hidden = list(hidden)

    def forward(self, x):
        h = self.trunk(x)
        return self.goal(h), self.item(h), self.value(h).squeeze(-1)


def masked(logits, mask):
    return logits.masked_fill(~mask, -1e9)


def widen_input(sd, n_obs):
    """Сеть учена на более коротком наблюдении: новые входы дописаны в конец (duel/ai_env.py, OBS_EXTRA_*) —
    первому слою добавляются нулевые веса под них, выученное не трогается. True — расширили."""
    w = sd["trunk.0.weight"]
    old = w.shape[1]
    if old == n_obs:
        return False
    if old > n_obs:
        raise SystemExit(f"сеть ждёт {old} входов, а игра даёт {n_obs} — входы убывать не должны")
    sd["trunk.0.weight"] = torch.cat([w, torch.zeros(w.shape[0], n_obs - old, dtype=w.dtype)], dim=1)
    print(f"входов стало больше: {old} → {n_obs}; новым — нулевые веса, обучение продолжается")
    return True


def export(net, n_obs, name, info):
    """Веса в JSON для игры (duel/ai_policy.py: tanh-слои и две головы)."""
    def layer(lin):
        return {"w": lin.weight.detach().cpu().numpy().round(6).tolist(),
                "b": lin.bias.detach().cpu().numpy().round(6).tolist()}
    lins = [m for m in net.trunk if isinstance(m, nn.Linear)]
    data = {"format": FORMAT, "name": name, "obs": n_obs, "goals": list(GOALS), "hidden": net.hidden,
            "layers": [layer(lin) for lin in lins], "goal_head": layer(net.goal), "item_head": layer(net.item),
            "info": info}
    AI_DIR.mkdir(parents=True, exist_ok=True)
    path = AI_DIR / f"{name}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)
    return path


class NumpyPolicy:
    """Снимок сети для соперников в рабочих процессах — numpy быстрее чистого Python."""

    def __init__(self, data):
        self.layers = [(np.array(l["w"]), np.array(l["b"])) for l in data["layers"]]
        self.g = (np.array(data["goal_head"]["w"]), np.array(data["goal_head"]["b"]))
        self.i = (np.array(data["item_head"]["w"]), np.array(data["item_head"]["b"]))

    def act(self, obs, goal_mask, item_mask, temperature=0.0):
        x = np.asarray(obs)[:self.layers[0][0].shape[1]]   # снимок старше нынешних входов — новые дописаны в хвост
        for w, b in self.layers:
            x = np.tanh(w @ x + b)
        g = self.g[0] @ x + self.g[1]
        it = self.i[0] @ x + self.i[1]
        g[~np.asarray(goal_mask)] = -1e9
        it[~np.asarray(item_mask)] = -1e9
        return int(g.argmax()), int(it.argmax())


# ------------------------------------------------------------------ рабочие процессы

def _log_crash(where):
    """Ошибка в партии рабочего: трасса — в ai_runs/errors.log (обучение не останавливается)."""
    import traceback
    with open(RUNS / "errors.log", "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {where}\n{traceback.format_exc()}\n")


def worker(conn, n_envs, seed, hero):
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # Ctrl+C — главному процессу: он сам остановит рабочих
    torch.set_num_threads(1)
    envs = [Env(seed=seed * 1000 + k * 17, hero=hero) for k in range(n_envs)]
    snapshots = {}
    while True:
        cmd, arg = conn.recv()
        if cmd == "opponents":                    # список соперников по средам: (вид, арг)
            for env, spec in zip(envs, arg):
                if spec[0] == "policy":
                    if spec[1] not in snapshots:
                        snapshots[spec[1]] = NumpyPolicy(json.loads(Path(spec[1]).read_text(encoding="utf-8")))
                    env.opponent = ("policy", snapshots[spec[1]])
                else:
                    env.opponent = tuple(spec)
            conn.send(True)
        elif cmd == "reset":
            conn.send([env.reset() for env in envs])
        elif cmd == "step":
            out = []
            for env, a in zip(envs, arg):
                try:
                    obs, gm, im, r, done, result = env.step(a)
                except Exception:                 # noqa: BLE001 — ошибка правил в одной партии: в журнал, партия заново
                    _log_crash("партия ИИ")
                    obs, gm, im = env.reset()
                    out.append((obs, gm, im, 0.0, True, ("error", 0.0, "error")))
                    continue
                info = None
                if done:
                    info = (result, env.match.match_time, env.opponent[0] if env.opponent[0] != "policy" else "self")
                    obs, gm, im = env.reset()
                out.append((obs, gm, im, r, done, info))
            conn.send(out)
        elif cmd == "imitate":                    # бот на правилах играет — записываем его решения
            want, out = arg, []
            while len(out) < want:
                for env in envs:
                    try:
                        obs, gm, im = env.bot.observation()
                        *_, done, _, action = env.rule_step()
                    except Exception:             # noqa: BLE001
                        _log_crash("подражание")
                        env.reset()
                        continue
                    out.append((obs, gm, im, action[0], action[1]))
                    if done:
                        env.reset()
            conn.send(out)
        elif cmd == "close":
            return


class Pool:
    def __init__(self, workers, n_envs, hero, seed):
        self.conns, self.procs = [], []
        for w in range(workers):
            a, b = Pipe()
            p = Process(target=worker, args=(b, n_envs, seed + w, hero), daemon=True)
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


# ------------------------------------------------------------------ обучение

def imitate(net, opt, pool, n, progress=lambda share: None, stop=lambda: False, epochs=6):
    """Подражание: сеть учится выбирать то же дело и ячейку, что бот на правилах (с учителем, быстро) —
    PPO стартует с его уровня, а не со случайного."""
    t0 = time.time()
    chunk = 4000 * len(pool.conns)
    data = []
    while len(data) < n and not stop():       # частями — чтобы был виден прогресс и работала остановка
        data += pool.call("imitate", max(1, min(chunk, n - len(data)) // len(pool.conns)))
        progress(min(1.0, len(data) / n))
    if not data:
        return
    obs = torch.tensor(np.array([d[0] for d in data]), dtype=torch.float32)
    gm = torch.tensor(np.array([d[1] for d in data]), dtype=torch.bool)
    im = torch.tensor(np.array([d[2] for d in data]), dtype=torch.bool)
    g = torch.tensor([d[3] for d in data])
    it = torch.tensor([d[4] for d in data])
    print(f"подражание: {len(data)} решений бота на правилах за {time.time() - t0:.0f} с", flush=True)
    ce = nn.CrossEntropyLoss()
    for epoch in range(epochs):
        perm = torch.randperm(len(data))
        total = right = 0.0
        for s in range(0, len(data), 1024):
            idx = perm[s:s + 1024]
            gl, il, _ = net(obs[idx])
            gl, il = masked(gl, gm[idx]), masked(il, im[idx])
            loss = ce(gl, g[idx]) + ce(il, it[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(idx)
            right += float((gl.argmax(-1) == g[idx]).sum())
        print(f"  эпоха {epoch + 1}: потеря {total / len(data):.3f}, дело как у правил {100 * right / len(data):.0f}%",
              flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--name", required=True)
    ap.add_argument("--hero", choices=HEROES, help="учить за этого героя (по умолчанию — за случайного): " + ", ".join(HEROES))
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--envs", type=int, default=8, help="сред на процесс")
    ap.add_argument("--rollout", type=int, default=128, help="решений на среду за обновление")
    ap.add_argument("--hidden", default="128,128")
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--batch", type=int, default=1024)
    ap.add_argument("--gamma", type=float, default=0.997, help="горизонт: 0,997 — около 50 с партии")
    ap.add_argument("--lam", type=float, default=0.95)
    ap.add_argument("--clip", type=float, default=0.2)
    ap.add_argument("--entropy", type=float, default=0.01)
    ap.add_argument("--promote", type=float, default=0.6, help="доля побед, после которой — соперник сильнее")
    ap.add_argument("--snapshot", type=int, default=25, help="раз в столько обновлений — снимок для самоигры")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--refresh", type=int, default=0,
                    help="с --resume: перед обучением освежить подражание боту на столько решений (2 эпохи) —"
                         " вспомнить покупки и т. п., не теряя выученного")
    ap.add_argument("--from", dest="init_from", default=None,
                    help="начать с сети другого прогона (например общей за всех героев) — без подражания")
    ap.add_argument("--imitate", type=int, default=60000,
                    help="сначала — решений бота на правилах для подражания (0 — учиться с нуля)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--strategies", default="hero",
                    help="стратегии бота-соперника по средам через запятую: hero,rush,kite,farm,turtle")
    ap.add_argument("--vs", choices=("mix", "self", "bot"), default="mix",
                    help="после сложного: mix — пополам бот и свои снимки, self — только снимки, bot — только бот")
    ap.add_argument("--set", action="append", default=[], help="подменить число на весь прогон: ИМЯ=знач")
    ap.add_argument("--eval-every", type=int, default=0,
                    help="проверка раз в столько обновлений (0 — по времени: --eval-minutes)")
    ap.add_argument("--eval-minutes", type=float, default=60, help="проверка раз в столько минут (если --eval-every 0)")
    ap.add_argument("--eval-games", type=int, default=6, help="проверочных партий на каждого соперника")
    ap.add_argument("--save-games", type=int, default=4,
                    help="сколько проверочных партий сохранять повторами (0 — не сохранять)")
    ap.add_argument("--save-every", type=float, default=60,
                    help="повторы проверки — не чаще чем раз в столько минут (первая и итоговая — всегда)")
    ap.add_argument("--eval-level", default="hard", help="бот в проверке")
    ap.add_argument("--max-time", type=float, default=600.0, help="предел партии, с: дольше — поражение обоим")
    ap.add_argument("--draw", type=float, default=-2.0, help="награда, если кончилось время (хуже поражения −1)")
    ap.add_argument("--time-tax", type=float, default=0.0,
                    help="штраф за каждую секунду партии (0,002 — за 10 минут −1,2): тянуть невыгодно на любом горизонте")
    ap.add_argument("--deal", type=float, default=1.0, help="урон сопернику весит во столько раз больше полученного")
    ap.add_argument("--mutual", type=float, default=0.5, help="награда, если погибли оба разом")
    ap.add_argument("--money", type=float, default=0.0005, help="награда за монету (было 0.003 — копил, не тратил)")
    a = ap.parse_args(argv)
    torch.manual_seed(a.seed)
    torch.set_num_threads(1)
    tuning.apply(tuning.parse(a.set))        # до рабочих процессов: они наследуют подменённые числа
    import duel.ai_env as ai_env_module
    ai_env_module.MAX_TIME, ai_env_module.DRAW_REWARD, ai_env_module.MUTUAL_REWARD = a.max_time, a.draw, a.mutual
    ai_env_module.REWARD_TIME, ai_env_module.REWARD_DEAL = a.time_tax, a.deal
    ai_env_module.REWARD_MONEY = a.money
    run = RUNS / a.name
    run.mkdir(parents=True, exist_ok=True)
    (run / "STOP").unlink(missing_ok=True)
    from duel.logs import version
    passport = ai_runs.read_json(run / "run.json", {}) or {}
    passport.update({"name": a.name, "hero": a.hero, "set": a.set, "args": vars(a), "pid": os.getpid(),
                     "version": version(), "commit": ai_runs.git_commit(), "dirty": ai_runs.git_dirty(),
                     "eval_minutes": 10})
    passport.setdefault("started", time.time())
    ai_runs.write_json(run / "run.json", passport)

    def phase(text, share=None):
        """Состояние до обучения (подражание, проверка): аддон показывает этап сразу, а не нули."""
        old = ai_runs.read_json(run / "status.json", {}) or {}
        old.update({"state": "running", "at": time.time(), "phase": text, "phase_share": share})
        ai_runs.write_json(run / "status.json", old)
        print(f"[{time.strftime('%H:%M:%S')}] {text}" + (f" — {100 * share:.0f}%" if share is not None else ""),
              flush=True)

    print(f"прогон {a.name}: герой {a.hero or 'любой'}, {a.minutes:g} мин обучения, {a.workers} процесса; "
          f"папка {run}", flush=True)
    phase("запуск процессов")
    n_obs = obs_size()
    net = Net(n_obs, [int(x) for x in a.hidden.split(",")])
    opt = torch.optim.Adam(net.parameters(), lr=a.lr)
    state = {"level": 0, "updates": 0, "decisions": 0, "games": 0, "seconds": 0.0, "snapshots": []}
    if a.resume and (run / "ckpt.pt").exists():
        ck = torch.load(run / "ckpt.pt", weights_only=False)
        if widen_input(ck["net"], n_obs):                   # у игры появились новые входы (хвост наблюдения)
            net.load_state_dict(ck["net"])                  # оптимизатор — заново: у первого слоя другая форма
        else:
            net.load_state_dict(ck["net"])
            opt.load_state_dict(ck["opt"])
        state.update(ck["state"])
        print(f"продолжаю: обновлений {state['updates']}, решений {state['decisions']}, соперник {LEVELS[min(state['level'], len(LEVELS) - 1)]}"
              + (" + свои прошлые версии" if state["level"] >= len(LEVELS) else ""))
    elif a.init_from:
        src = RUNS / a.init_from / "ckpt.pt"
        ck = torch.load(src, weights_only=False)
        widen_input(ck["net"], n_obs)
        net.load_state_dict(ck["net"])
        state["level"] = ck["state"].get("level", 0)       # соперник — с того же уровня, что у исходной сети
        state["snapshots"] = list(ck["state"].get("snapshots", []))   # и её прошлые версии — для самоигры
        a.imitate = 0                                       # уже умеет — подражание не нужно
        print(f"начинаю с сети прогона {a.init_from} (соперник {LEVELS[min(state['level'], len(LEVELS) - 1)]})")
    pool = Pool(a.workers, a.envs, a.hero, a.seed + state["updates"])
    recent = deque(maxlen=200)            # итоги последних партий: (итог, у кого)
    log = open(run / "log.csv", "a", encoding="utf-8")
    if log.tell() == 0:
        log.write("update,decisions,games,minutes,opponent,win,draw,reward,length,entropy,value_loss\n")

    strategies = [s.strip() for s in a.strategies.split(",") if s.strip()] or ["hero"]

    def opponents():
        """Соперник каждой среды: текущий уровень; после сложного — половина против своих снимков."""
        level = LEVELS[min(state["level"], len(LEVELS) - 1)]
        out = []
        for k in range(pool.n):
            if state["level"] >= len(LEVELS) and state["snapshots"] and a.vs != "bot" and (k % 2 or a.vs == "self"):
                out.append(("policy", state["snapshots"][(k if a.vs == "self" else k // 2) % len(state["snapshots"])]))
            else:
                out.append((level, strategies[k % len(strategies)]))
        return out

    pool.call("opponents", opponents())
    obs_list = pool.call("reset")
    refresh = bool(a.refresh and state["updates"])
    if (a.imitate and not state["updates"]) or refresh:
        phase("подражание боту", 0.0)
        t_im = time.time()

        def im_progress(share):
            left = (time.time() - t_im) * (1 - share) / max(share, 1e-6)
            phase(f"подражание боту, осталось ~{left / 60:.0f} мин", share)
        imitate(net, opt, pool, a.refresh if refresh else a.imitate, im_progress,
                lambda: ai_runs.stop_requested(a.name), epochs=2 if refresh else 6)
        obs_list = pool.call("reset")
    t_end = time.time() + a.minutes * 60
    t0 = time.time()
    last = {"win": 0.0, "level": LEVELS[min(state["level"], len(LEVELS) - 1)]}

    def status(kind, text="обучение"):
        ai_runs.write_json(run / "status.json", {
            "state": kind, "at": time.time(), "phase": text, "updates": state["updates"], "games": state["games"],
            "decisions": state["decisions"], "minutes": round((time.time() - t0) / 60 + state["seconds"] / 60, 1),
            "opponent": last["level"], "win": round(last["win"], 3), "ends_at": t_end})

    saved_at = [None]                         # когда последний раз сохраняли повторы проверки

    def evaluate(final=False):
        """Проверка, которая не роняет обучение: ошибка — в журнал, обучение идёт дальше."""
        try:
            run_eval(final)
        except KeyboardInterrupt:
            raise
        except Exception:                     # noqa: BLE001 — ночной прогон не должен падать из-за проверки
            import traceback
            msg = traceback.format_exc()
            with open(run / "errors.log", "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] проверка после {state['updates']} обновлений\n{msg}\n")
            print(f"  проверка упала (подробности — {run / 'errors.log'}), обучение продолжается", flush=True)

    def run_eval(final=False):
        """Проверка: сеть без случайности против бота на каждого соперника — итоги и статистика в eval.jsonl,
        повторы (--save-games штук, не чаще --save-every минут) — в eval/<имя>-uNNNN/."""
        status("running", "проверка против бота")
        print(f"[{time.strftime('%H:%M:%S')}] проверка против {a.eval_level} после {state['updates']} обновлений…",
              flush=True)
        info = {k: state[k] for k in ("updates", "decisions", "games")}
        info.update(hero=a.hero)
        path = export(net, n_obs, a.name, info)
        net_copy = run / "net.json"
        net_copy.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        save_dir = run / "eval" / f"{a.name}-u{state['updates']:04d}"
        save = a.save_games > 0 and (final or saved_at[0] is None or time.time() - saved_at[0] >= a.save_every * 60)
        heroes = [a.hero] if a.hero else list(PLAYABLE_HEROES)
        jobs, k = [], 0
        for h in heroes:
            for f in PLAYABLE_HEROES:
                if f == h:
                    continue
                for g in range(a.eval_games):
                    k += 1
                    jobs.append({"run": a.name, "update": state["updates"], "net": str(net_copy), "hero": h, "foe": f,
                                 "side": "blue" if g % 2 == 0 else "red", "seed": 900000 + k, "level": a.eval_level,
                                 "set": a.set, "save_dir": None, "max_time": a.max_time})
        if save:                              # повторы — у save_games партий, вразброс по соперникам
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
        wins = sum(r["result"] == "win" for r in results)
        print(f"  проверка против {a.eval_level}: побед {wins} из {len(results)} за {time.time() - t:.0f} с", flush=True)

    status("running")
    last_eval = [time.time()]                 # когда была последняя проверка (для --eval-minutes)

    def eval_due():
        if a.eval_every:
            return state["updates"] % a.eval_every == 0
        return bool(a.eval_minutes) and time.time() - last_eval[0] >= a.eval_minutes * 60

    if (a.eval_every or a.eval_minutes) and not state["updates"] and not ai_runs.stop_requested(a.name):
        evaluate()                            # нулевая проверка: с чего начали (после подражания)
        status("running")
    try:
        while time.time() < t_end and not ai_runs.stop_requested(a.name):
            buf = {k: [] for k in ("obs", "gm", "im", "g", "it", "logp", "val", "rew", "done")}
            ep_lengths = []
            for _ in range(a.rollout):
                obs = torch.tensor(np.array([o[0] for o in obs_list]), dtype=torch.float32)
                gm = torch.tensor(np.array([o[1] for o in obs_list]), dtype=torch.bool)
                im = torch.tensor(np.array([o[2] for o in obs_list]), dtype=torch.bool)
                with torch.no_grad():
                    gl, il, v = net(obs)
                    dg = torch.distributions.Categorical(logits=masked(gl, gm))
                    di = torch.distributions.Categorical(logits=masked(il, im))
                    g, it = dg.sample(), di.sample()
                    logp = dg.log_prob(g) + di.log_prob(it)
                out = pool.call("step", list(zip(g.tolist(), it.tolist())))
                for k, name in ((obs, "obs"), (gm, "gm"), (im, "im"), (g, "g"), (it, "it"), (logp, "logp"), (v, "val")):
                    buf[name].append(k)
                buf["rew"].append(torch.tensor([o[3] for o in out], dtype=torch.float32))
                buf["done"].append(torch.tensor([float(o[4]) for o in out]))
                for o in out:
                    if o[5] is not None:
                        result, length, who = o[5]
                        if result == "error":         # партия упала (errors.log) — в счёт не идёт
                            continue
                        recent.append((result, who))
                        ep_lengths.append(length)
                        state["games"] += 1
                obs_list = [(o[0], o[1], o[2]) for o in out]
                state["decisions"] += pool.n
            # GAE
            with torch.no_grad():
                last_v = net(torch.tensor(np.array([o[0] for o in obs_list]), dtype=torch.float32))[2]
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
            flat = {k: torch.cat(v) if k not in ("rew", "done") else None for k, v in buf.items()}
            adv_f, ret_f = adv.reshape(-1), ret.reshape(-1)
            adv_f = (adv_f - adv_f.mean()) / (adv_f.std() + 1e-8)
            n = adv_f.shape[0]
            ent_sum = vloss_sum = 0.0
            steps = 0
            for _ in range(a.epochs):
                perm = torch.randperm(n)
                for s in range(0, n, a.batch):
                    idx = perm[s:s + a.batch]
                    gl, il, v = net(flat["obs"][idx])
                    dg = torch.distributions.Categorical(logits=masked(gl, flat["gm"][idx]))
                    di = torch.distributions.Categorical(logits=masked(il, flat["im"][idx]))
                    logp = dg.log_prob(flat["g"][idx]) + di.log_prob(flat["it"][idx])
                    ratio = torch.exp(logp - flat["logp"][idx])
                    pg = -torch.min(ratio * adv_f[idx], torch.clamp(ratio, 1 - a.clip, 1 + a.clip) * adv_f[idx]).mean()
                    vloss = ((v - ret_f[idx]) ** 2).mean()
                    ent = (dg.entropy() + di.entropy()).mean()
                    loss = pg + 0.5 * vloss - a.entropy * ent
                    opt.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                    opt.step()
                    ent_sum += float(ent.detach())
                    vloss_sum += float(vloss.detach())
                    steps += 1
            state["updates"] += 1
            # итоги, расписание соперников
            vs_rule = [r for r, who in recent if who != "self"]
            win = sum(r == "win" for r in vs_rule) / len(vs_rule) if vs_rule else 0.0
            draw = sum(r == "draw" for r in vs_rule) / len(vs_rule) if vs_rule else 0.0
            level = LEVELS[min(state["level"], len(LEVELS) - 1)]
            minutes = (time.time() - t0) / 60 + state["seconds"] / 60
            mean_r = float(torch.stack(buf["rew"]).sum()) / max(1, len(ep_lengths))
            line = (f"{state['updates']},{state['decisions']},{state['games']},{minutes:.1f},{level},{win:.3f},{draw:.3f},"
                    f"{mean_r:.3f},{(sum(ep_lengths) / len(ep_lengths)) if ep_lengths else 0:.1f},"
                    f"{ent_sum / steps:.3f},{vloss_sum / steps:.4f}")
            log.write(line + "\n")
            log.flush()
            last.update(win=win, level=level)
            status("running")
            if eval_due():
                last_eval[0] = time.time()
                evaluate()
            print(f"обн. {state['updates']:4}  решений {state['decisions']:>9}  партий {state['games']:>6}  "
                  f"{minutes:5.1f} мин  против {level:6}  побед {100 * win:3.0f}%  энтропия {ent_sum / steps:.2f}",
                  flush=True)
            if len(vs_rule) >= 150 and win + draw / 2 > a.promote and state["level"] < len(LEVELS):
                state["level"] += 1
                recent.clear()
                print(f"  → соперник сильнее: {LEVELS[min(state['level'], len(LEVELS) - 1)]}"
                      + (" + свои прошлые версии" if state["level"] >= len(LEVELS) else ""), flush=True)
                pool.call("opponents", opponents())
            if state["updates"] % a.snapshot == 0:
                info = {k: state[k] for k in ("updates", "decisions", "games")}
                info.update(hero=a.hero, opponent=level, win_vs_rule=round(win, 3))
                path = export(net, n_obs, a.name, info)
                if state["level"] >= len(LEVELS):
                    snap = run / f"snap-{state['updates']}.json"
                    snap.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
                    state["snapshots"] = (state["snapshots"] + [str(snap)])[-5:]
                    pool.call("opponents", opponents())
                torch.save({"net": net.state_dict(), "opt": opt.state_dict(),
                            "state": {**state, "seconds": minutes * 60}}, run / "ckpt.pt")
    except KeyboardInterrupt:                 # Ctrl+C: сохранить, проверить и выйти (как кнопка «Остановить»)
        print("\nостановка: сохраняю сеть и делаю итоговую проверку (ещё раз Ctrl+C — без проверки)…", flush=True)
        (run / "STOP").touch()
    finally:
        minutes = (time.time() - t0) / 60 + state["seconds"] / 60
        info = {k: state[k] for k in ("updates", "decisions", "games")}
        info.update(hero=a.hero, minutes=round(minutes, 1), opponent=LEVELS[min(state["level"], len(LEVELS) - 1)])
        path = export(net, n_obs, a.name, info)
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "state": {**state, "seconds": minutes * 60}},
                   run / "ckpt.pt")
        pool.close()
        log.close()
        stopped = ai_runs.stop_requested(a.name)
        try:
            if state["updates"] and time.time() - last_eval[0] > 60:     # итоговая — если последняя не только что
                evaluate(final=True)          # итоговая проверка — по последней сети
        except KeyboardInterrupt:
            print("итоговая проверка пропущена", flush=True)
        status("stopped" if stopped else "finished")
        (run / "STOP").unlink(missing_ok=True)
        print(f"\nсеть: {path}\nпроверить: .venv/bin/python tools/lab.py report --games 600 --blue ai:{a.name} --red hard")


if __name__ == "__main__":
    main()
