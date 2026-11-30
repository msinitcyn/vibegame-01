"""Ночной пайплайн: выбор пар героев и повторный запуск без обучения."""
import argparse
import json

import pytest

from tools import nightly_balance
from tools.nightly_balance import Night, network_ready, parse_eval


def args(tmp_path, **kw):
    base = dict(out=str(tmp_path / "night"), heroes="all", name_prefix="night", minutes=0.01,
                train_workers=1, imitate=1, eval_games=1, min_ai_win=0.3, allow_weak_ai=False,
                economy_games=12, economy_pairs="12", economy_rounds=1, workers=1, limit=30,
                seed=1, resume=True, retrain=False, apply=False, skip_train=True, skip_eval=True,
                skip_economy=True)
    base.update(kw)
    return argparse.Namespace(**base)


def test_parse_eval_takes_ai_line_not_rule_bot():
    text = (
        "ИИ night-fire          за fire против hard: побед 33% (n=81, ничьих 19)\n"
        "бот на правилах        за fire против hard: побед 12% (n=95, ничьих 5)\n"
    )
    assert parse_eval(text) == (0.33, 0.12)


def test_parse_eval_missing_line_is_none():
    assert parse_eval("") == (None, None)


def test_lock_blocks_second_run(tmp_path, monkeypatch):
    if nightly_balance.fcntl is None:
        pytest.skip("flock недоступен на этой платформе")
    monkeypatch.setattr(nightly_balance, "ROOT", tmp_path)
    first = nightly_balance.acquire_lock("night")
    try:
        with pytest.raises(nightly_balance.AlreadyRunning):
            nightly_balance.acquire_lock("night")
    finally:
        first.close()
    again = nightly_balance.acquire_lock("night")
    again.close()


def test_network_ready_ignores_in_progress_snapshot(tmp_path):
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps({"info": {"updates": 25}}), encoding="utf-8")
    done = tmp_path / "done.json"
    done.write_text(json.dumps({"info": {"updates": 375, "minutes": 45.0}}), encoding="utf-8")
    assert not network_ready(snap)
    assert network_ready(done)


def test_evaluate_stores_ai_win_not_rule_bot(tmp_path, monkeypatch):
    from duel.config import HEROES

    monkeypatch.setattr(nightly_balance, "AI_DIR", tmp_path / "ai")
    (tmp_path / "ai").mkdir()
    for hero in HEROES:
        (tmp_path / "ai" / f"night-{hero}.json").write_text("{}", encoding="utf-8")
    n = Night(args(tmp_path))
    ai_wins = {h: 50 for h in HEROES}
    bot_wins = {h: 20 for h in HEROES}
    ai_wins.update({"fire": 33, "frost": 51, "nature": 35, "dark": 21, "light": 21, "earth": 63, "water": 50})
    bot_wins.update({"fire": 12, "frost": 19, "nature": 21, "dark": 30, "light": 22, "earth": 18, "water": 20})

    def fake_run(cmd, log_path):
        hero = str(cmd[cmd.index("--hero") + 1])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            f"ИИ night-{hero} за {hero} против hard: побед {ai_wins[hero]}% (n=80, ничьих 20)\n"
            f"бот на правилах за {hero} против hard: побед {bot_wins[hero]}% (n=90, ничьих 10)\n",
            encoding="utf-8")
        return 0

    n.run = fake_run
    out = n.evaluate()
    assert out["frost"]["win"] == 0.51
    assert out["frost"]["rule_win"] == 0.19
    assert {h for h, v in out.items() if v["win"] < 0.30} == {"dark", "light"}


def test_nightly_pairs_cover_every_hero(tmp_path):
    n = Night(args(tmp_path))
    pairs = n.pairs()
    assert len(pairs) == 12
    assert {a for a, _ in pairs} <= set(n.heroes)
    assert all(a != b for a, b in pairs)


def test_nightly_state_resumes(tmp_path):
    a = args(tmp_path)
    n = Night(a)
    n.state["train"]["fire"] = {"ok": True}
    n.save()
    assert Night(a).state["train"]["fire"]["ok"]
