"""Сеть оценщика положения: шанс победы мага f(я, соперник, общее) = σ(g(я, соперник) − g(соперник, я)).

g — обычная сеть (слои POSITION_HIDDEN, ReLU, выход — одно число). Из-за вычитания оценки двух магов в сумме
всегда дают 1, и каждый снимок учит за обоих. Входы — duel/position.py (pair_inputs: пара «глазами каждого»).

В игре — numpy, пакетно: все варианты решения одним умножением (PositionNet.win(a, b)). Обучение — torch
(tools/position_train.py), веса сохраняются в JSON с именами входов: новый вход при загрузке получает
нулевой вес, вход, которого больше нет, отбрасывается.

    net = PositionNet.load("assets/ai/position-v1.json")
    p = net.win(*pair_inputs(me, foe, shared))       # шанс победы me
"""
import json
import math
from pathlib import Path

import numpy as np

FORMAT = "position-1"


class PositionNet:
    def __init__(self, names, layers, info=None):
        self.names = list(names)                 # имена входов (duel/position.input_names)
        self.layers = layers                     # [(W (вход × выход), b)], последний — в одно число
        self.info = dict(info or {})             # что за данные, точность и т. п. (для журнала)

    # ------------------------------------------------------------------ вычисление

    def g(self, x):
        h = np.asarray(x, dtype=np.float32)
        for i, (w, b) in enumerate(self.layers):
            h = h @ w + b
            if i < len(self.layers) - 1:
                h = np.maximum(h, 0.0)
        return h[..., 0]

    def win(self, a, b):
        """Шанс победы: a — входы глазами мага, b — глазами соперника (pair_inputs). Можно пакетом (n × входов)."""
        d = self.g(a) - self.g(b)
        return 1.0 / (1.0 + np.exp(-np.clip(d, -30, 30)))

    # ------------------------------------------------------------------ файл

    def save(self, path):
        data = {"format": FORMAT, "names": self.names, "info": self.info,
                "layers": [{"w": np.round(w, 6).tolist(), "b": np.round(b, 6).tolist()} for w, b in self.layers]}
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data), encoding="utf-8")

    @classmethod
    def load(cls, path, names=None):
        """Загрузить; names — нынешние входы (по умолчанию duel/position.input_names): новые — с нулевым весом,
        лишние — отброшены. Неверный формат или размеры слоёв — ValueError с причиной."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("format") != FORMAT:
            raise ValueError(f"{path}: формат {data.get('format')!r}, нужен {FORMAT!r}")
        layers = [(np.asarray(L["w"], dtype=np.float32), np.asarray(L["b"], dtype=np.float32)) for L in data["layers"]]
        old = list(data["names"])
        if not layers or layers[0][0].shape[0] != len(old):
            raise ValueError(f"{path}: первый слой {layers[0][0].shape if layers else None}, входов {len(old)}")
        for (w, b), (w2, _) in zip(layers, layers[1:]):
            if w.shape[1] != w2.shape[0] or b.shape[0] != w.shape[1]:
                raise ValueError(f"{path}: размеры слоёв не сходятся: {w.shape} → {w2.shape}")
        if layers[-1][0].shape[1] != 1:
            raise ValueError(f"{path}: выход {layers[-1][0].shape[1]}, нужен 1")
        if names is None:
            from .position import input_names
            names = input_names()
        names = list(names)
        if names != old:                         # раскладка входов изменилась — переложить первый слой по именам
            w0, b0 = layers[0]
            at = {n: i for i, n in enumerate(old)}
            w = np.zeros((len(names), w0.shape[1]), dtype=np.float32)
            for i, n in enumerate(names):
                if n in at:
                    w[i] = w0[at[n]]
            layers[0] = (w, b0)
        return cls(names, layers, data.get("info"))


_cache = {}


def load_cached(path):
    """Оценщик по пути — один на процесс (игра и рабочие обучения)."""
    key = str(path)
    if key not in _cache:
        _cache[key] = PositionNet.load(path)
    return _cache[key]


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))
