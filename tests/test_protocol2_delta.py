"""Протокол v2: состояние, собранное из опорного снимка и разностей, совпадает с полным снимком сервера."""
import json
import os

import pytest

from duel.brain import SmartBot
from duel.commands import Command
from duel.match import Match, STEP
from duel.protocol2.delta import STATIC, apply, diff, static_part
from duel.snapshot import snapshot

SEND_EVERY = 2            # как сервер: снимок раз в 2 такта
KEYFRAME = 30             # опорный — раз в 30 отправок (1 с)

# 20 партий: 1×1 (пары героев по кругу) и 2×2; дым (у Тьмы) — свои снимки командам
_HEROES = ("fire", "light", "wind", "frost", "dark", "earth")
GAMES = [(i, "2v2" if i % 5 == 4 else "1v1",
          None if i % 5 == 4 else {"blue": _HEROES[i % 6], "red": _HEROES[(i + 1 + i // 6) % 6]})
         for i in range(20)]
SECONDS = float(os.environ.get("PROTO2_SECONDS", 20))


def _wire(snap):
    return json.loads(json.dumps(snap))          # как по проводу: кортежи — списки


@pytest.mark.parametrize("seed,mode,heroes", GAMES)
def test_delta_rebuilds_full_snapshot(seed, mode, heroes):
    m = Match(seed=seed, mode=mode, heroes=heroes)
    m.start()
    bots = {p.id: SmartBot(m, p.id, "hard", seed + i) for i, p in enumerate(m.players)}
    views = ["blue", "red", None]                # команды и зрители
    prev = {v: None for v in views}
    state = {v: None for v in views}
    sends = 0
    for tick in range(int(SECONDS / STEP)):
        m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
        if tick % SEND_EVERY:
            continue
        for v in views:
            cur = _wire(snapshot(m, v))
            if state[v] is None:                 # вход: сначала статика
                state[v] = apply(None, {"static": static_part(cur)})
            msg = _wire(diff(None if sends % KEYFRAME == 0 else prev[v], cur))
            if msg.get("key"):
                assert not set(STATIC) & set(msg["state"])      # опорный не повторяет статику
            state[v] = apply(state[v], msg)
            assert state[v] == cur, f"такт {tick}, взгляд {v}"
            prev[v] = cur
        sends += 1
        if m.winner:
            break


def test_delta_is_smaller_than_snapshot():
    m = Match(seed=1, heroes={"blue": "fire", "red": "frost"})
    m.start()
    bots = {p.id: SmartBot(m, p.id, "hard", 1) for p in m.players}
    prev, full, delta = None, 0, 0
    for tick in range(int(10 / STEP)):
        m.step(STEP, {pid: Command(*b.act()) for pid, b in bots.items()})
        if tick % SEND_EVERY:
            continue
        cur = _wire(snapshot(m))
        if prev is not None:
            full += len(json.dumps(cur))
            delta += len(json.dumps(diff(prev, cur)))
        prev = cur
    assert delta < full / 3


def test_static_change_on_keyframe_reaches_client():
    """Магазины меняются, когда герои выбраны после создания партии (реванш). Если смена попала на опорный
    снимок (он статику не несёт), поток шлёт static заново — у клиента товары того героя, что у сервера."""
    from duel.match import Match
    from duel.protocol2.delta import apply
    from duel.protocol2.stream import Stream
    from duel.snapshot import snapshot
    m = Match(seed=1)                                   # герои по умолчанию — как при создании партии реванша
    st, state = Stream(), None
    every = None
    for i in range(200):
        if every is None and i > 0 and st.sends % max(1, round(st_every())) == 0:
            m.set_heroes({"blue": "wind", "red": "light"})  # смена ровно перед опорным снимком
            every = i
        for msg in st.messages(1, i, (1, 1, id(m)), snapshot(m), {}, []):
            if msg["type"] in ("static", "snap"):
                state = apply(state, msg)
    assert every is not None
    assert state["shops"] == snapshot(m)["shops"]


def st_every():
    from duel.config.net import PROTO2_KEYFRAME
    from duel.protocol2.stream import SENDS_PER_SECOND
    return PROTO2_KEYFRAME * SENDS_PER_SECOND
