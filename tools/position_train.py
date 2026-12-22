"""Обучение оценщика положения на снимках tools/position_data.py и отчёт: точность по минутам и графики.

    .venv/bin/python tools/position_train.py --data v1 --out position-v1
    .venv/bin/python tools/position_train.py --data v1 --report-only --out position-v1   # только отчёт

Сеть — σ(g(я) − g(соперник)) (duel/position_net.py), g — слои POSITION_HIDDEN. Проверочная выборка —
каждая 10-я партия целиком (снимки одной партии похожи: делить по снимкам — подглядывать).
Итог: assets/ai/<out>.json и ai_runs/position/<data>/report-<out>/ — report.txt (точность и потери по минутам
партии) и графики *.svg «ресурс → шанс победы» при прочих равных (положение — середина партии ботов hard).
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402

from duel.config import LAND_BURN_COOLDOWN, POSITION_AI_WEIGHT, POSITION_DECAY, POSITION_HIDDEN  # noqa: E402
from duel.config import POSITION_TD_LAMBDA, POSITION_TD_ROUNDS  # noqa: E402
from duel.position import input_names  # noqa: E402
from duel.position_net import PositionNet  # noqa: E402

DATA = ROOT / "ai_runs" / "position"
AI_DIR = ROOT / "assets" / "ai"


def load_data(folder, names):
    """Все снимки папки, столбцы — по нынешним именам входов (новых в старых данных — нули)."""
    old = json.loads((folder / "names.json").read_text(encoding="utf-8"))
    files = sorted(folder.glob("data-*.npz"))
    if not files:
        sys.exit(f"{folder}: нет данных — сначала tools/position_data.py --name {folder.name}")
    parts = {k: [] for k in ("a", "b", "y", "t", "game", "ai")}
    for f in files:
        d = np.load(f)
        for k in ("a", "b", "y", "t", "game"):
            parts[k].append(d[k])
        n = len(d["y"])                          # партии ИИ-бота (сервис обучения) — src="ai"; старые файлы — правила
        parts["ai"].append(d["src"] == "ai" if "src" in d.files else np.zeros(n, dtype=bool))
    data = {k: np.concatenate(v) for k, v in parts.items()}
    if old != names:
        at = {n: i for i, n in enumerate(old)}
        idx = [at.get(n, -1) for n in names]
        for k in ("a", "b"):
            src = data[k]
            dst = np.zeros((len(src), len(names)), dtype=np.float16)
            for j, i in enumerate(idx):
                if i >= 0:
                    dst[:, j] = src[:, i]
            data[k] = dst
    return data, len(files)


class G(nn.Module):
    def __init__(self, n, hidden):
        super().__init__()
        dims = [n, *hidden]
        layers = []
        for a, b in zip(dims, dims[1:]):
            layers += [nn.Linear(a, b), nn.ReLU()]
        layers.append(nn.Linear(dims[-1], 1))
        self.net = nn.Sequential(*layers)

    def forward(self, a, b):
        return (self.net(a) - self.net(b)).squeeze(-1)      # логит победы «я»

    def export(self, names, info):
        lins = [m for m in self.net if isinstance(m, nn.Linear)]
        layers = [(m.weight.detach().numpy().T.copy(), m.bias.detach().numpy().copy()) for m in lins]
        return PositionNet(names, layers, info)


def train(data, names, epochs, batch, lr, hidden, log, decay=1e-5, ai_weight=1.0):
    """Партии ИИ-бота (data["ai"]) весят ai_weight: оценщик держит в фокусе положения, куда ведёт игру ИИ."""
    val = data["game"] % 10 == 0
    tr = ~val
    A, B = torch.tensor(data["a"].astype(np.float32)), torch.tensor(data["b"].astype(np.float32))
    Y = torch.tensor(data["y"].astype(np.float32))
    W = torch.tensor(np.where(data["ai"], ai_weight, 1.0).astype(np.float32))
    ti, vi = torch.tensor(np.where(tr)[0]), torch.tensor(np.where(val)[0])
    g = G(len(names), hidden)
    opt = torch.optim.Adam(g.parameters(), lr=lr, weight_decay=decay)
    lossf = nn.BCEWithLogitsLoss()
    lossw = nn.BCEWithLogitsLoss(reduction="none")
    best, best_state, bad = 1e9, None, 0
    for ep in range(epochs):
        g.train()
        perm = ti[torch.randperm(len(ti))]
        tot = 0.0
        for k in range(0, len(perm), batch):
            i = perm[k:k + batch]
            loss = (lossw(g(A[i], B[i]), Y[i]) * W[i]).sum() / W[i].sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += loss.item() * len(i)
        g.eval()
        with torch.no_grad():
            vl = lossf(g(A[vi], B[vi]), Y[vi]).item() if len(vi) else tot / max(1, len(ti))
        log(f"  эпоха {ep + 1}: потери обучение {tot / max(1, len(ti)):.4f}, проверка {vl:.4f}")
        if vl < best - 1e-4:
            best, best_state, bad = vl, {k: v.clone() for k, v in g.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= 3:                         # три эпохи без улучшения проверки — хватит
                break
    if best_state is not None:
        g.load_state_dict(best_state)
    return g, val


def td_targets(data, p, lam):
    """Цели TD(λ): с конца партии назад G_t = (1−λ)·p(t+1) + λ·G_{t+1}, в последнем снимке — исход.
    Исход одной партии — монетка с перекосом; оценка следующего снимка усредняет похожие положения
    многих партий, поэтому смесь даёт меньше шума (опыт на g3: потери проверки 0.658 → 0.640)."""
    G, T, y = data["game"], data["t"], data["y"].astype(np.float32)
    order = np.lexsort((T, G))
    out = y.copy()
    for k in range(len(order) - 2, -1, -1):
        i, j = order[k], order[k + 1]
        if G[i] == G[j]:
            out[i] = (1 - lam) * p[j] + lam * out[j]
    return out


def train_td(data, names, epochs, batch, lr, hidden, log, decay, ai_weight, lam=POSITION_TD_LAMBDA,
             rounds=POSITION_TD_ROUNDS):
    """Обучение: сначала на исходе, потом rounds кругов на целях TD(λ) от предыдущей сети."""
    g, val = train(data, names, epochs, batch, lr, hidden, log, decay, ai_weight)
    A, B = torch.tensor(data["a"].astype(np.float32)), torch.tensor(data["b"].astype(np.float32))
    for r in range(rounds):
        g.eval()
        with torch.no_grad():
            p = torch.sigmoid(g(A, B)).numpy()
        log(f"круг TD(λ={lam:g}) {r + 1} из {rounds}")
        g, val = train({**data, "y": td_targets(data, p, lam)}, names, epochs, batch, lr, hidden, log, decay, ai_weight)
    return g, val


def by_end(net, data, val, log):
    """Точность по времени ДО КОНЦА партии: честнее, чем по минутам от начала (партии разной длины)."""
    G, T = data["game"], data["t"]
    end = {}
    for g, t in zip(G, T):
        end[g] = max(end.get(g, 0.0), float(t))
    left = np.array([end[g] - t for g, t in zip(G, T)])[val]
    a, b, y = data["a"][val].astype(np.float32), data["b"][val].astype(np.float32), data["y"][val]
    if not len(y):
        return
    p = net.win(a, b)
    log("до конца, с  снимков  угадано")
    for lo, hi in ((0, 30), (30, 60), (60, 120), (120, 180), (180, 300), (300, 480), (480, 10 ** 6)):
        sel = (left >= lo) & (left < hi)
        if sel.sum() >= 5:
            log(f"{lo:4d}–{hi if hi < 10 ** 6 else '':<5} {int(sel.sum()):7d}  {float(((p[sel] > 0.5) == (y[sel] == 1)).mean()):7.0%}")


def by_minute(net, data, val, log):
    """Точность и потери на проверочной выборке по минутам партии."""
    a, b, y, t = data["a"][val].astype(np.float32), data["b"][val].astype(np.float32), data["y"][val], data["t"][val]
    if not len(y):
        log("проверочной выборки нет (мало партий)")
        return {}
    p = net.win(a, b)
    rows = {}
    log("минута  снимков  угадано  потери")
    for lo in range(0, int(t.max()) + 60, 60):
        sel = (t >= lo) & (t < lo + 60)
        if sel.sum() < 5:
            continue
        pp = np.clip(p[sel], 1e-6, 1 - 1e-6)
        acc = float(((pp > 0.5) == (y[sel] == 1)).mean())
        ll = float(-(y[sel] * np.log(pp) + (1 - y[sel]) * np.log(1 - pp)).mean())
        rows[lo // 60] = (int(sel.sum()), acc, ll)
        log(f"{lo // 60:6d}  {int(sel.sum()):7d}  {acc:7.0%}  {ll:.3f}")
    pp = np.clip(p, 1e-6, 1 - 1e-6)
    log(f"всего: угадано {float(((pp > 0.5) == (y == 1)).mean()):.0%}, "
        f"потери {float(-(y * np.log(pp) + (1 - y) * np.log(1 - pp)).mean()):.3f} (0.693 — монетка)")
    return rows


# ------------------------------------------------------------------ графики

def base_position(seed=11, at=240.0):
    """Положение для графиков: партия двух ботов hard, середина (at секунд; кончилась раньше — следующее зерно)."""
    from duel.brain import SmartBot
    from duel.commands import Command
    from duel.match import STEP, Match
    from duel.position import MageView, SharedView
    for s in range(seed, seed + 50):
        m = Match(seed=s, heroes={"blue": "fire", "red": "frost"})
        bots = {pid: SmartBot(m, pid, "hard", s + k) for k, pid in enumerate(("blue", "red"))}
        while m.match_time < at and not m.winner:
            m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
        if not m.winner and m.blue.dead_at is None and m.red.dead_at is None:
            break
    return MageView.of(m, m.blue), MageView.of(m, m.red), SharedView.of(m)


def curves(net, me, foe, sh):
    """{график: (подпись x, [(x, шанс)])} — меняется одно, остальное как в base_position."""
    from duel.position import pair_inputs

    def win(fn_me=None, fn_foe=None, fn_sh=None):
        m2, f2, s2 = me.copy(), foe.copy(), sh.copy()
        for fn, v in ((fn_me, m2), (fn_foe, f2), (fn_sh, s2)):
            if fn:
                fn(v)
        a, b = pair_inputs(m2, f2, s2)
        return float(net.win(np.array([a]), np.array([b]))[0])

    def setter(attr, x):
        return lambda v: setattr(v, attr, x)
    out = {
        "ammo": ("мои патроны", [(x, win(setter("ammo", x))) for x in (0, 2, 5, 10, 20, 40, 60, 100, 200, 400)]),
        "hp": ("мои жизни, доля", [(x, win(setter("hp", me.max_hp * x))) for x in np.linspace(0.05, 1.0, 12)]),
        "money": ("мои деньги", [(x, win(lambda v, x=x: (setattr(v, "money", x),
                                                          setattr(v, "wealth", me.wealth - me.money + x))))
                                 for x in (0, 50, 100, 200, 400, 800, 1600)]),
        "level": ("мой уровень", [(x, win(lambda v, x=x: setattr(v, "level", x))) for x in range(1, 11)]),
        "foe_hp": ("жизни соперника, доля", [(x, win(None, setter("hp", foe.max_hp * x))) for x in np.linspace(0.05, 1.0, 12)]),
        "foe_burn_cd": ("перезарядка «Жжения» соперника, с",
                        [(x, win(None, setter("land_burn_cd", x))) for x in np.linspace(0, LAND_BURN_COOLDOWN, 8)]),
        "time": ("время партии, с (ресурсы те же)", [(x, win(None, None, setter("time", x))) for x in range(0, 901, 100)]),
    }
    return out


def svg(title, xlabel, pts):
    W, H, L, R, T, Bm = 520, 320, 60, 20, 40, 50
    xs = [p[0] for p in pts]
    x0, x1 = min(xs), max(xs) if max(xs) > min(xs) else min(xs) + 1

    def sx(x):
        return L + (x - x0) / (x1 - x0) * (W - L - R)

    def sy(y):
        return T + (1 - y) * (H - T - Bm)
    path = " ".join(f"{'M' if i == 0 else 'L'}{sx(x):.1f},{sy(y):.1f}" for i, (x, y) in enumerate(pts))
    grid = "".join(f'<line x1="{L}" x2="{W - R}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" stroke="#ddd"/>'
                   f'<text x="{L - 6}" y="{sy(v) + 4:.1f}" text-anchor="end" font-size="11">{v:.0%}</text>'
                   for v in (0, 0.25, 0.5, 0.75, 1.0))
    ticks = "".join(f'<text x="{sx(x):.1f}" y="{H - Bm + 16}" text-anchor="middle" font-size="11">{x:g}</text>'
                    for x in xs[:: max(1, len(xs) // 8)])
    dots = "".join(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="3" fill="#1f5fbf"/>' for x, y in pts)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif">'
            f'<rect width="100%" height="100%" fill="white"/>'
            f'<text x="{W / 2}" y="22" text-anchor="middle" font-size="14">{title}</text>{grid}{ticks}'
            f'<path d="{path}" fill="none" stroke="#1f5fbf" stroke-width="2"/>{dots}'
            f'<text x="{W / 2}" y="{H - 12}" text-anchor="middle" font-size="12">{xlabel}</text></svg>')


def report(net, folder, log):
    me, foe, sh = base_position()
    log(f"графики: положение — fire против frost, {sh.time:.0f} с, жизни {me.hp:.0f}/{me.max_hp:.0f} против "
        f"{foe.hp:.0f}/{foe.max_hp:.0f}, деньги {me.money:.0f} против {foe.money:.0f}")
    for key, (xlabel, pts) in curves(net, me, foe, sh).items():
        (folder / f"{key}.svg").write_text(svg(f"шанс победы: {xlabel}", xlabel, pts), encoding="utf-8")
        log(f"  {xlabel}: " + ", ".join(f"{x:.3g}→{y:.1%}" for x, y in pts))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="v1", help="папка данных: ai_runs/position/<data>")
    ap.add_argument("--out", default=None, help="имя оценщика: assets/ai/<out>.json (по умолчанию position-<data>)")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--hidden", default=",".join(str(h) for h in POSITION_HIDDEN))
    ap.add_argument("--decay", type=float, default=POSITION_DECAY, help="затухание весов (против переобучения)")
    ap.add_argument("--ai-weight", type=float, default=POSITION_AI_WEIGHT, help="вес снимков из партий ИИ-бота")
    ap.add_argument("--td-lambda", type=float, default=POSITION_TD_LAMBDA, help="TD(λ): доля исхода в цели")
    ap.add_argument("--td-rounds", type=int, default=POSITION_TD_ROUNDS, help="кругов TD (0 — учиться на исходе)")
    ap.add_argument("--report-only", action="store_true", help="не учить, только отчёт по готовому оценщику")
    a = ap.parse_args()
    torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
    out = a.out or f"position-{a.data}"
    folder = DATA / a.data
    rep = folder / f"report-{out}"
    rep.mkdir(parents=True, exist_ok=True)
    lines = []

    def log(s):
        print(s, flush=True)
        lines.append(s)
    names = input_names()
    data, files = load_data(folder, names)
    games = len(np.unique(data["game"]))
    ai_games = len(np.unique(data["game"][data["ai"]]))
    log(f"данные {a.data}: {files} файлов, {games} партий (из них ИИ-бота {ai_games}), {len(data['y'])} снимков, "
        f"синий выиграл {data['y'].mean():.0%}; входов {len(names)}")
    path = AI_DIR / f"{out}.json"
    val = data["game"] % 10 == 0
    if a.report_only:
        net = PositionNet.load(path, names)
    else:
        t0 = time.time()
        hidden = tuple(int(x) for x in a.hidden.split(","))
        g, val = train_td(data, names, a.epochs, a.batch, a.lr, hidden, log, a.decay, a.ai_weight, a.td_lambda,
                          a.td_rounds)
        net = g.export(names, {"data": a.data, "games": games, "ai_games": ai_games, "snapshots": int(len(data["y"])),
                               "hidden": list(hidden), "trained": time.strftime("%Y-%m-%d %H:%M")})
        net.save(path)
        log(f"оценщик → {path} ({(time.time() - t0) / 60:.1f} мин)")
    by_minute(net, data, val, log)
    by_end(net, data, val, log)
    report(net, rep, log)
    (rep / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"отчёт → {rep}")


if __name__ == "__main__":
    main()
