"""Сеть ИИ-бота в игре: оценщик вариантов (формат 3). Считает на numpy; без numpy — на чистом Python (медленнее).

Веса — JSON из tools/ai_train.py (assets/ai/<имя>.json):

    {"format": 3, "name": "all-v2",
     "inputs": [имена общих входов], "option_inputs": [имена признаков варианта],
     "trunk": [{"w", "b"}, ...],           // общие входы -> h (tanh)
     "opt_enc": [{"w", "b"}, ...],         // признаки варианта -> e (tanh)
     "joint": [{"w", "b"}, ...],           // [h, e] -> ... (tanh)
     "score": {"w", "b"},                  // -> оценка варианта (1 число)
     "linear": {"w", "b"},                 // линейная часть по признакам варианта: веса видны (tools/ai_weights.py)
     "item_head": {"w", "b"},              // h -> какую ячейку применить (0 — никакую, 1–4)
     "info": {...}}

Оценка варианта = linear(признаки) + score(joint([trunk(общие), opt_enc(признаки)])).
Входы сопоставляются по именам: нового входа у сети нет — он не читается, входа сети нет в игре — ему 0.
Старые форматы (1: дело + ячейка) не загружаются — ValueError (игра тогда ставит бота на правилах).

Policy.act(common, rows, item_mask, temperature=0) -> (номер варианта, номер ячейки).
"""
import json
import math
import random

from .config import ASSETS

try:
    import numpy as np
except ImportError:                    # pragma: no cover — сборка без numpy
    np = None

AI_DIR = ASSETS / "ai"
FORMAT = 3
N_ITEMS = 5


def _softmax_pick(scores, temperature, rng, allowed=None):
    idx = [i for i in range(len(scores)) if allowed is None or allowed[i]]
    if not idx:
        return 0
    if temperature <= 0:
        return max(idx, key=lambda i: scores[i])
    top = max(scores[i] for i in idx)
    weights = [math.exp((scores[i] - top) / temperature) for i in idx]
    return rng.choices(idx, weights)[0]


class Policy:
    def __init__(self, data, seed=1):
        if data.get("format") != FORMAT:
            raise ValueError(f"формат весов {data.get('format')}, нужен {FORMAT}")
        for key in ("inputs", "option_inputs", "trunk", "opt_enc", "joint", "score", "linear", "item_head"):
            if key not in data:
                raise ValueError(f"в весах нет {key}")
        self.data = data
        self.name = data.get("name", "?")
        self.inputs, self.option_inputs = list(data["inputs"]), list(data["option_inputs"])
        self.rng = random.Random(seed)
        self._bound = None
        self.check_shapes()
        if np is not None:
            arr = lambda l: (np.asarray(l["w"], dtype=np.float32), np.asarray(l["b"], dtype=np.float32))   # noqa: E731
            self.trunk = [arr(layer) for layer in data["trunk"]]
            self.enc = [arr(layer) for layer in data["opt_enc"]]
            self.joint = [arr(layer) for layer in data["joint"]]
            self.score_l, self.lin, self.item = arr(data["score"]), arr(data["linear"]), arr(data["item_head"])

    # ------------------------------------------------------------------ проверки

    def check_shapes(self):
        """Слои сходятся по размерам; ValueError — нет."""
        d = self.data

        def chain(layers, width, what):
            for k, layer in enumerate(layers):
                w, b = layer.get("w"), layer.get("b")
                if not isinstance(w, list) or not isinstance(b, list) or len(w) != len(b) or not w \
                        or any(not isinstance(row, list) or len(row) != width for row in w):
                    raise ValueError(f"{what} {k}: размеры не сходятся")
                width = len(w)
            return width
        h = chain(d["trunk"], len(self.inputs), "trunk")
        e = chain(d["opt_enc"], len(self.option_inputs), "opt_enc")
        j = chain(d["joint"], h + e, "joint")
        if chain([d["score"]], j, "score") != 1 or chain([d["linear"]], len(self.option_inputs), "linear") != 1:
            raise ValueError("оценка варианта — не одно число")
        if chain([d["item_head"]], h, "item_head") != N_ITEMS:
            raise ValueError("голова ячеек — не той ширины")

    def bind(self, common_names, option_names):
        """Сопоставить входы игры с входами сети по именам (один раз на набор имён)."""
        key = (id(common_names), id(option_names))
        if self._bound is not None and self._bound[0] == key:
            return
        ci = {n: i for i, n in enumerate(common_names)}
        oi = {n: i for i, n in enumerate(option_names)}
        cmap = [ci.get(n, -1) for n in self.inputs]
        omap = [oi.get(n, -1) for n in self.option_inputs]
        self._bound = (key, cmap, omap)

    def _take(self, vals, idx):
        return [vals[i] if i >= 0 else 0.0 for i in idx]

    # ------------------------------------------------------------------ расчёт

    def scores(self, common, rows):
        """(оценки вариантов, логиты ячеек)."""
        _, cmap, omap = self._bound
        x = self._take(common, cmap)
        opts = [self._take(r, omap) for r in rows]
        if np is not None:
            h = np.asarray(x, dtype=np.float32)
            for w, b in self.trunk:
                h = np.tanh(w @ h + b)
            O = np.asarray(opts, dtype=np.float32).reshape(len(rows), len(self.option_inputs))
            e = O
            for w, b in self.enc:
                e = np.tanh(e @ w.T + b)
            z = np.concatenate([np.repeat(h[None, :], len(rows), axis=0), e], axis=1)
            for w, b in self.joint:
                z = np.tanh(z @ w.T + b)
            s = (z @ self.score_l[0].T + self.score_l[1])[:, 0] + (O @ self.lin[0].T + self.lin[1])[:, 0]
            it = self.item[0] @ h + self.item[1]
            return s.tolist(), it.tolist()
        return self._scores_py(x, opts)

    def _scores_py(self, x, opts):
        d = self.data

        def dense(v, layer):
            return [sum(w * a for w, a in zip(row, v)) + b for row, b in zip(layer["w"], layer["b"])]
        h = x
        for layer in d["trunk"]:
            h = [math.tanh(v) for v in dense(h, layer)]
        out = []
        for o in opts:
            e = o
            for layer in d["opt_enc"]:
                e = [math.tanh(v) for v in dense(e, layer)]
            z = h + e
            for layer in d["joint"]:
                z = [math.tanh(v) for v in dense(z, layer)]
            out.append(dense(z, d["score"])[0] + dense(o, d["linear"])[0])
        return out, dense(h, d["item_head"])

    def act(self, common, rows, item_mask, temperature=0.0, names=None):
        """Выбор варианта и ячейки. names — (имена общих, имена признаков) игры; по умолчанию — нынешние."""
        if names is None:
            from .ai_features import common_names
            from .options import option_names
            names = (common_names(), option_names())
        self.bind(*names)
        if not rows:
            return 0, 0
        s, it = self.scores(common, rows)
        return _softmax_pick(s, temperature, self.rng), _softmax_pick(it, temperature, self.rng, item_mask)


_shared = {}                      # путь -> (время изменения файла, данные): одну сеть разбираем один раз


def load_shared(path, seed=1):
    """Сеть из файла path, разобранная один раз на всех (сервер: у каждого места свой Policy со своим rng)."""
    from pathlib import Path
    path = Path(path)
    stamp = path.stat().st_mtime_ns
    hit = _shared.get(path)
    if hit is None or hit[0] != stamp:
        hit = _shared[path] = (stamp, json.loads(path.read_text(encoding="utf-8")))
    return Policy(hit[1], seed)


def load(name, seed=1):
    """Сеть из assets/ai/<name>.json (или путь к файлу)."""
    from pathlib import Path
    path = Path(name)
    if not path.suffix:
        path = AI_DIR / f"{name}.json"
    return Policy(json.loads(path.read_text(encoding="utf-8")), seed)


def file_format(path):
    """Формат весов по началу файла (tools/ai_train.py пишет "format" первым) — без разбора всего JSON."""
    import re
    try:
        with open(path, "rb") as f:
            head = f.read(64).decode("utf-8", "replace")
    except OSError:
        return None
    m = re.search(r'"format"\s*:\s*(\d+)', head)
    return int(m.group(1)) if m else None


def available():
    """Обученные сети нынешнего формата в assets/ai/ (имена без .json); старые не показываются."""
    try:
        return sorted(p.stem for p in AI_DIR.glob("*.json") if file_format(p) == FORMAT)
    except OSError:
        return []


def random_weights(inputs, option_inputs, hidden=(32, 32), option_hidden=(16,), joint=(16,), seed=1):
    """Случайная сеть формата 3 (для проверок)."""
    rng = random.Random(seed)

    def layer(n_in, n_out):
        s = 1 / math.sqrt(max(1, n_in))
        return {"w": [[rng.uniform(-s, s) for _ in range(n_in)] for _ in range(n_out)], "b": [0.0] * n_out}

    def chain(n_in, sizes):
        out = []
        for n in sizes:
            out.append(layer(n_in, n))
            n_in = n
        return out, n_in
    trunk, h = chain(len(inputs), hidden)
    enc, e = chain(len(option_inputs), option_hidden)
    jl, j = chain(h + e, joint)
    return {"format": FORMAT, "name": "random", "inputs": list(inputs), "option_inputs": list(option_inputs),
            "hidden": list(hidden), "option_hidden": list(option_hidden), "joint_hidden": list(joint),
            "trunk": trunk, "opt_enc": enc, "joint": jl, "score": layer(j, 1), "linear": layer(len(option_inputs), 1),
            "item_head": layer(h, N_ITEMS), "info": {}}
