"""Лаборатория баланса: подмена параметров (duel/tuning.py) и прогон партий (duel/lab.py)."""
import pytest

from duel import config, lab, tuning
from duel.heroes import HERO_FACTION
from duel.match import Match


def test_override_reaches_every_module_and_undoes():
    undo = tuning.apply(tuning.parse(["BASE_SPEED=200", "MAX_HP=9", "ITEM_LEVEL.landswap=2"]))
    try:
        m = Match(seed=1)
        assert m.blue.speed == 200 and m.blue.hp == 9 and config.ITEM_LEVEL["landswap"] == 2
    finally:
        undo()
    m = Match(seed=1)
    assert m.blue.speed == config.BASE_SPEED != 200 and m.blue.hp == config.MAX_HP
    assert config.ITEM_LEVEL["landswap"] == 4


def test_unknown_parameter_is_an_error():
    with pytest.raises(KeyError):
        tuning.apply(tuning.parse(["BASE_SPED=200"]))
    with pytest.raises(KeyError):
        tuning.apply(tuning.parse(["ITEM_LEVEL.nothing=2"]))


def test_knobs_list_numbers():
    k = tuning.knobs()
    assert "BASE_SPEED" in k and "BULLET_SPEED" in k and len(k) > 100


@pytest.mark.slow
def test_lab_game_result_and_report(capsys):
    jobs = lab.jobs_for(4, ("hard", "hero"), ("easy", "rush"), {}, 360, 3)   # жизни ×3 (HP_UNIT) — партии дольше
    rs = [lab.play(j) for j in jobs]
    for r in rs:
        assert r["winner"] in ("blue", "red", "draw", "timeout") and r["length"] > 0
        assert set(r["behind"]) == {"blue", "red"}
    lab.report(rs, "проверка")
    out = capsys.readouterr().out
    assert "герои" in out and "камбэки" in out
    m = lab.metrics(rs)
    assert m["games"] == 4


def test_lab_overrides_apply_inside_game():
    job = lab.jobs_for(1, ("normal", "hero"), ("normal", "hero"), ["MAX_HP=1"], 1, 5)[0]
    job["heroes"] = ("frost", "fire")
    r = lab.play(job, record=True)                # секунда партии — уровни ещё не выросли
    assert r["match"].blue.max_hp == 1 and r["match"].red.max_hp == 1     # подмена действует внутри партии
    assert Match(seed=1).blue.hp == config.MAX_HP


def test_hero_pairs_cover_every_ordered_pair():
    import random
    pairs = lab.hero_pairs(60, random.Random(1))
    assert len(set(pairs)) == 60 and all(a != b for a, b in pairs)


@pytest.mark.slow
def test_lab_game_saved_as_replay_plays_the_same(tmp_path):
    """Партия лаборатории (и с подменёнными числами) — в повтор; повтор даёт тот же итог, числа потом — прежние."""
    from duel.replay import Player, load
    job = lab.jobs_for(1, ("hard", "hero"), ("easy", "rush"), ["MAX_HP=5", "BASE_SPEED=150"], 120, 9)[0]
    r = lab.play(job, record=True)
    path = r["recorder"].save(tmp_path, r["match"])
    data = load(path)
    assert data["mode"] == "lab" and data["tuning"] == ["MAX_HP=5", "BASE_SPEED=150"]
    assert data["players"]["blue"] == "hard · hero"
    p = Player(data)
    assert p.match.blue.max_hp == 5
    m = p.run()
    p.close()
    assert getattr(m.winner, "id", m.winner) == (r["winner"] if r["winner"] != "timeout" else None)
    assert round(m.match_time, 1) == r["length"]
    assert config.MAX_HP != 5 and Match(seed=1).blue.speed == config.BASE_SPEED


@pytest.mark.slow
def test_lab_replay_command_picks_games(tmp_path, capsys):
    import json
    rows = [lab.play(j) for j in lab.jobs_for(3, ("normal", "hero"), ("normal", "hero"), [], 90, 4)]
    f = tmp_path / "games.jsonl"
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    a, b = rows[1]["heroes"]
    lab.main(["replay", str(f), "--pair", f"{lab.RU[a]},{lab.RU[b]}", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert "разошлась" not in out and ".json.gz" in out
    assert len(list(tmp_path.glob("*-lab-*.json.gz"))) == 1


@pytest.mark.slow
def test_lab_run_saves_every_game_replay_with_index(tmp_path, capsys, monkeypatch):
    from duel import config
    from duel.replay import Player, load, read_index
    monkeypatch.setattr(config, "FOREST", True)   # партии лаборатории (свои процессы) — с камнями; повтор — тоже
    out = tmp_path / "run"
    rs = lab.main(["report", "--games", "4", "--workers", "2", "--limit", "60", "--replays", str(out)])
    files = sorted(out.glob("*.json.gz"))
    assert len(files) == 4
    index = read_index(out)
    assert set(index) == {f.name for f in files}
    assert all(r["replay"] in index for r in rs)
    r = next((x for x in rs if x["winner"] != "timeout"), None)   # таймаут иногда совпадает с анимацией смерти
    if r is None:
        pytest.skip("все партии упёрлись в лимит — нечего сверять с повтором")
    p = Player(load(out / r["replay"]))           # повтор — та же партия
    m = p.run()
    p.close()
    assert round(m.match_time, 1) == r["length"]


@pytest.mark.slow
def test_lab_main_says_progress_and_stops():
    lines, prog = [], []
    rs = lab.main(["report", "--games", "6", "--workers", "1", "--limit", "360"], say=lines.append,
                  progress=lambda i, n, t: prog.append((i, n)))
    assert len(rs) == 6 and prog[-1] == (6, 6)
    assert any("герои" in str(x) or "ни одна партия" in str(x) for x in lines)    # все вничью — таблицы героев нет
    with pytest.raises(lab.Stopped):
        lab.main(["report", "--games", "40", "--workers", "1", "--limit", "30"], say=lines.append,
                 progress=lambda *a: None, stop=lambda: True)


@pytest.mark.slow
def test_lab_lives_heroes_and_timings(capsys, monkeypatch):
    monkeypatch.setitem(lab._ctl, "lives", 3)
    monkeypatch.setitem(lab._ctl, "heroes", None)
    jobs = lab.jobs_for(2, ("hard", "hero"), ("easy", "rush"), {}, 120, 3)
    for j in jobs:
        a, b = j["heroes"]
        assert j["lives"] == 3 and HERO_FACTION[a] != HERO_FACTION[b]      # на жизнях — разные фракции
        assert a in [h for h in __import__("duel.config", fromlist=["HEROES"]).HEROES]
        assert b in [h for h in __import__("duel.config", fromlist=["HEROES"]).HEROES]
    rs = [lab.play(j) for j in jobs]
    for r in rs:
        t = r["timing"]
        assert set(t["levels"]) == {"blue", "red"} and all(lv[1] == 0 for lv in t["levels"].values())
    lab.report(rs, "жизни")
    out = capsys.readouterr().out
    assert "тайминги" in out
    m = lab.metrics(rs)
    assert "lv5" in m["timing"] and m["timing"]["life"] > 0


def test_lives_of_splits_by_deaths():
    r = {"winner": "red", "length": 300, "timing": {"deaths": [["blue", 100], ["red", 150], ["blue", 250]]}}
    assert lab.lives_of(r, "blue") == [100, 150]
    assert lab.lives_of(r, "red") == [150, 150]


def test_gift_gives_item_or_raises_cast_rank():
    """«Цена вещи»: подарок — новая вещь в сумку; каст, который уже есть, — ранг выше; ранг V — без изменений."""
    from duel import config, lab
    from duel.match import Match
    m = Match()
    blue = m.player("blue")
    assert lab.give(m, None, {"to": "blue", "do": "give", "kind": "boots"}) == "new" and "boots" in blue.inventory.gear
    assert lab.give(m, None, {"to": "blue", "do": "give", "kind": "lasso"}) == "new" and "lasso" in blue.inventory.kinds()
    assert lab.give(m, None, {"to": "blue", "do": "give", "kind": "lasso"}) == "rank" and blue.inventory.rank("lasso") == 2
    blue.inventory.ranks["lasso"] = config.CAST_RANK_MAX
    assert lab.give(m, None, {"to": "blue", "do": "give", "kind": "lasso"}) == "max"
