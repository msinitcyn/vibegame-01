"""Сервис обучения ИИ (tools/ai_service.py): план, состояние, замок, выкладка, остановка и продолжение."""
import importlib.util
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")      # обучение — с numpy; в CI его нет — тесты пропускаются

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def svc():
    spec = importlib.util.spec_from_file_location("ai_service", ROOT / "tools" / "ai_service.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cfg(gen="t1"):
    plan = [{"name": "fire-frost-fixed", "title": "огонь против льда, арты фиксированы", "hero": "fire", "foe": "frost",
             "casts": {"fire": ["rapid"], "frost": ["shield"]}, "eval_games": 60, "goal": 0.6, "stuck": 3,
             "publish": "ai-fire"},
            {"name": "fire-all", "title": "огонь против всех", "hero": "fire", "eval_games": 12, "goal": 0.6,
             "publish": "ai-fire"},
            {"name": "frost-all", "title": "лёд против всех", "hero": "frost", "goal": 0.6, "publish": "ai-frost"}]
    return {"generation": gen, "workers": 1, "nice": 0, "stop_timeout": 5, "max_failures": 2,
            "position": {"games": 100, "min_games": 100, "retrain_growth": 0.25, "publish": "position-pub"},
            "ppo": {"args": [], "plan": plan},
            "streams": [{"kind": "ppo", "minutes": 60}, {"kind": "data", "minutes": 30},
                        {"kind": "tournament", "minutes": 15}, {"kind": "item", "minutes": 15}]}


def _evals(paths, task, rows):
    run = paths.runs / paths.run(task)
    run.mkdir(parents=True, exist_ok=True)
    (run / "eval_summary.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def _paths(svc, tmp_path, gen="t1"):
    return svc.Paths(gen, runs=tmp_path / "runs", ai=tmp_path / "ai")


def _games(paths, n, start=0):
    paths.data.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(paths.data / f"data-x-{start:05d}.npz", game=np.arange(start, start + n).repeat(3))


def test_config_in_repo_is_valid(svc):
    cfg = svc.load_config()
    assert cfg["ppo"]["plan"] and cfg["position"]["games"] > 0


def test_config_errors_are_readable(svc, tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text(json.dumps({"generation": "x", "position": {}, "ppo": {}, "streams": []}))
    with pytest.raises(ValueError, match="position.games"):
        svc.load_config(bad)


def test_plan_order(svc):
    """Оценщик — вне очереди, как только данных хватает; иначе потоки по кругу, лишние пропускаются."""
    cfg = _cfg()
    cfg["position"]["min_games"] = 50
    st = {"trained_on": 0, "task": 0, "stream": 0}
    # нет оценщика и данных мало: обучение пропускается — сбор
    assert svc.next_stage(cfg, st, 0, False) == {"kind": "data", "minutes": 30.0, "stream": 1}
    assert svc.next_stage(cfg, {**st, "stream": 2}, 0, False)["kind"] == "tournament"
    assert svc.next_stage(cfg, {**st, "stream": 3}, 0, False)["kind"] == "item"
    assert svc.next_stage(cfg, st, 50, False)["kind"] == "evaluator"           # данных хватает — оценщик
    st = {**st, "trained_on": 50}
    s = svc.next_stage(cfg, st, 50, True)
    assert s == {"kind": "ppo", "task": "fire-frost-fixed", "hero": "fire", "title": "огонь против льда, арты фиксированы",
                 "minutes": 60.0, "stream": 0}
    assert svc.next_stage(cfg, {**st, "stream": 1}, 50, True)["kind"] == "data"
    assert svc.next_stage(cfg, {**st, "stream": 1}, 100, True)["kind"] == "evaluator"   # стало заметно больше
    st = {**st, "trained_on": 100}
    assert svc.next_stage(cfg, {**st, "stream": 1}, 100, True)["kind"] == "tournament"  # данных хватает — сбора нет
    assert svc.next_stage(cfg, {**st, "task": 2}, 100, True)["task"] == "frost-all"
    assert svc.next_stage(cfg, {**st, "task": 3}, 100, True)["kind"] == "tournament"     # план пройден — дальше по кругу
    assert svc.next_stage(cfg, {**st, "stream": 4}, 100, True)["kind"] == "ppo"          # круг замкнулся

def test_state_roundtrip_and_atomic(svc, tmp_path):
    p = _paths(svc, tmp_path)
    assert svc.load_state(p)["current"] is None
    svc.save_state(p, {"current": {"kind": "data", "minutes": 30, "done": 5}, "next_hero": 1})
    p.state.with_suffix(".tmp").write_text("{обрыв")            # недописанный временный файл не мешает
    assert svc.load_state(p)["current"]["done"] == 5


def test_lock_live_and_dead(svc, tmp_path):
    p = _paths(svc, tmp_path)
    p.lock.parent.mkdir(parents=True)
    p.lock.write_text(str(os.getppid()))                      # живой чужой процесс
    assert not svc.take_lock(p)
    p.lock.write_text("999999999")                            # мёртвый — перехватить
    assert svc.take_lock(p)
    svc.drop_lock(p)
    assert not p.lock.exists()


def test_data_games_counts_unique(svc, tmp_path):
    p = _paths(svc, tmp_path)
    _games(p, 30)
    _games(p, 20, start=30)
    assert svc.data_games(p) == 50


def test_publish(svc, tmp_path):
    cfg, p = _cfg(), _paths(svc, tmp_path)
    p.ai.mkdir(parents=True)
    p.evaluator.write_text('{"e": 1}')
    p.best("fire-frost-fixed").write_text('{"f": 1}')
    assert sorted(svc.publish(cfg, p)) == ["ai-fire.json", "position-pub.json"]
    assert (p.ai / "ai-fire.json").read_text() == '{"f": 1}'
    p.best("fire-all").write_text('{"f": 2}')                 # позднее задание того же героя перекрывает
    svc.publish(cfg, p)
    assert (p.ai / "ai-fire.json").read_text() == '{"f": 2}'
    assert not (p.ai / "ai-frost.json").exists()


def _stub(monkeypatch, svc, script):
    """Этап — заглушка: python -c script (вместо настоящих инструментов)."""
    calls = []

    def fake(cfg, paths, stage, minutes_left):
        calls.append((stage["kind"], round(minutes_left, 2)))
        return [sys.executable, "-c", script]
    monkeypatch.setattr(svc, "command", fake)
    return calls


def test_new_generation_starts_with_data(svc, tmp_path, monkeypatch):
    calls = _stub(monkeypatch, svc, "pass")
    old = _paths(svc, tmp_path, "t1")
    old.ai.mkdir(parents=True)
    old.evaluator.write_text("{}")                            # у прошлого поколения оценщик был
    p = _paths(svc, tmp_path, "t2")
    assert svc.serve(_cfg("t2"), p, once=True) == 0
    assert calls == [("data", 30.0)]


def test_failure_does_not_crash_and_stops_after_limit(svc, tmp_path, monkeypatch):
    _stub(monkeypatch, svc, "raise SystemExit(3)")
    p = _paths(svc, tmp_path)
    assert svc.serve(_cfg(), p) == 2                          # max_failures подряд — стоп с кодом 2
    st = svc.load_state(p)
    assert st["failures"] == 2 and st["current"] is None
    assert not p.lock.exists()


def test_stop_keeps_rest_of_slice(svc, tmp_path, monkeypatch):
    """Ctrl+C посреди кванта: заглушка ловит SIGINT и выходит; следующий запуск получает остаток кванта."""
    calls = _stub(monkeypatch, svc, "import signal,time\n"
                  "signal.signal(signal.SIGINT, lambda *a: exit(0))\ntime.sleep(30)")
    p = _paths(svc, tmp_path)
    runner = svc.Runner(_cfg(), p.log)
    real_run = runner.run

    def run(argv, on_tick, tick=svc.TICK, stop_file=None, title=""):
        def later():
            time.sleep(1.0)
            on_tick(6 * 60)                                   # «прошло 6 минут»
            runner.on_signal(signal.SIGTERM, None)            # как kill/Ctrl+C: ребёнку — SIGINT
        threading.Thread(target=later, daemon=True).start()
        return real_run(argv, lambda sec: None, tick=0.2, stop_file=stop_file)
    runner.run = run
    p.home.mkdir(parents=True, exist_ok=True)
    assert svc.serve(_cfg(), p, runner=runner) == 0
    st = svc.load_state(p)
    assert st["current"]["kind"] == "data" and st["current"]["done"] == pytest.approx(6, abs=0.1)
    calls.clear()
    _stub(monkeypatch, svc, "pass")
    calls2 = []
    monkeypatch.setattr(svc, "command", lambda cfg, paths, stage, left: calls2.append(round(left)) or
                        [sys.executable, "-c", "pass"])
    assert svc.serve(_cfg(), p, once=True) == 0
    assert calls2 == [24]                                     # 30 − 6 минут


def test_status_text(svc, tmp_path):
    cfg, p = _cfg(), _paths(svc, tmp_path)
    _games(p, 40)
    svc.save_state(p, {"current": {"kind": "ppo", "task": "fire-all", "title": "огонь против всех", "minutes": 60,
                                   "done": 12}, "task": 1,
                       "results": {"fire-frost-fixed": {"verdict": "goal", "best": 0.63}},
                       "tasks": {"fire-all": {"minutes": 90}}, "trained_on": 40})
    _evals(p, "fire-all", [{"score": 0.3, "plateau": 0}, {"score": 0.42, "best": True, "plateau": 0}])
    text = svc.status(cfg, p)
    assert "задание «огонь против всех», прошло 12 из 60 мин" in text
    assert "партий для оценщика: 40 из 100" in text
    assert "1. огонь против льда, арты фиксированы — готово, цель 60%" in text
    assert "2. огонь против всех — сейчас, цель 60%; обучено 1.5 ч, проверок 2, лучшая 42%, последняя 42%" in text
    assert "3. лёд против всех — впереди" in text
    assert "оценщика ещё нет" in text


def test_position_data_stops_by_minutes():
    """Квант сбора: --minutes кончились — сыгранное сохранено, выход с кодом 0 (а не все --games)."""
    import shutil
    import subprocess
    name = "test-minutes-tmp"
    out = ROOT / "ai_runs" / "position" / name
    shutil.rmtree(out, ignore_errors=True)
    try:
        t0 = time.time()
        r = subprocess.run([sys.executable, "tools/position_data.py", "--name", name, "--games", "1000",
                            "--minutes", "0.05", "--workers", "1", "--max-time", "20", "--seed", "5"],
                           cwd=ROOT, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "время вышло" in r.stdout
        assert time.time() - t0 < 120
        assert list(out.glob("data-*.npz"))
    finally:
        shutil.rmtree(out, ignore_errors=True)


def test_first_stop_uses_stop_file(svc, tmp_path):
    """У PPO первая остановка — файл STOP (ai_train доделывает и сохраняется), а не сигнал."""
    stop = tmp_path / "run" / "STOP"
    runner = svc.Runner({"nice": 0, "stop_timeout": 20}, tmp_path / "log.txt")
    script = ("import pathlib,signal,sys,time\nsignal.signal(signal.SIGINT, lambda *a: sys.exit(5))\n"
              f"p=pathlib.Path({str(stop)!r})\n"
              "while not p.exists(): time.sleep(0.05)\n")
    threading.Timer(0.7, runner.on_signal, args=(signal.SIGINT, None)).start()
    code = runner.run([sys.executable, "-c", script], lambda sec: None, tick=0.2, stop_file=stop)
    assert code == 0 and stop.exists() and runner.stopping


def test_spent_slice_is_not_rerun(svc, tmp_path, monkeypatch):
    """Квант весь прошёл (проверки затянули), а остановили до конца этапа — при старте он засчитан, а не повторён."""
    cfg, p = _cfg(), _paths(svc, tmp_path)
    _games(p, 100)
    p.ai.mkdir(parents=True)
    p.evaluator.write_text("{}")
    svc.save_state(p, {"current": {"kind": "ppo", "task": "fire-frost-fixed", "hero": "fire", "minutes": 60, "done": 75},
                       "task": 0, "trained_on": 100, "tasks": {}, "last": "ppo", "failures": 0})
    calls = _stub(monkeypatch, svc, "pass")
    monkeypatch.setattr(svc, "command", lambda c, pa, stage, left: calls.append((stage.get("task"), left)) or
                        [sys.executable, "-c", "pass"])
    assert svc.serve(cfg, p, once=True) == 0
    assert calls == [("fire-frost-fixed", 60.0)]              # цель не взята — то же задание, новый квант


def test_loop_ppo_records_games_and_evaluator_follows(svc, tmp_path):
    """Круг «оценщик ⇄ бот»: PPO пишет свои партии в данные оценщика; прибавилось — оценщик доучивается."""
    cfg, paths = _cfg(), _paths(svc, tmp_path)
    argv = svc.command(cfg, paths, {"kind": "ppo", "task": "fire-frost-fixed", "hero": "fire", "minutes": 60.0}, 60.0)
    assert argv[argv.index("--record-position") + 1] == str(paths.data)
    cfg["position"]["retrain_growth"] = 0.03
    st = {"last": "ppo", "trained_on": 100, "task": 0}
    assert svc.next_stage(cfg, st, 103, True)["kind"] == "ppo"            # прибавилось мало — дальше бот
    assert svc.next_stage(cfg, st, 104, True)["kind"] == "evaluator"      # квант PPO дал партий — оценщик


def test_env_records_position_snapshots():
    """Среда ИИ пишет снимки положения (как сбор для оценщика) и в конце — итог партии."""
    from duel.ai_env import Env
    from duel.position import input_names
    env = Env(seed=4, hero="fire", opponent=("easy", "hero"))
    env.record = 5.0
    env.reset()
    done = False
    for _ in range(4000):
        _, _, done, _, _ = env.rule_step()
        if done:
            break
    assert env.snaps and len(env.snaps[0][0]) == len(input_names())
    if done:
        snaps, blue_won, length, heroes = env.finished
        assert snaps is env.snaps and "-" in heroes and length > 0


def test_progress_shows_news_and_heartbeat(svc, tmp_path):
    """Долгий этап не молчит: итоги проверок — сразу, раз в every — «работаю» с последней строкой."""
    log = tmp_path / "service.log"
    log.write_text("старое\n", encoding="utf-8")
    shown = []
    now = [1000.0]
    p = svc.Progress(log, log.stat().st_size, "PPO за frost", every=600, clock=lambda: now[0],
                     out=lambda text, flush=True: shown.append(text))
    with open(log, "a", encoding="utf-8") as f:
        f.write("обн.    1  побед  20%\n  проверка против hard: очков 45% из 20 партий — новая лучшая\nнедопис")
    now[0] += 30
    p.poll(now[0])
    assert len(shown) == 1 and "очков 45%" in shown[0] and "старое" not in shown[0]
    now[0] += 600
    p.poll(now[0])
    assert len(shown) == 2 and "работаю: PPO за frost, 10 мин" in shown[1] and "новая лучшая" in shown[1]
    with open(log, "a", encoding="utf-8") as f:
        f.write("ано\n")
    p.poll(now[0] + 30, final=True)
    assert p.last_line == "недописано" and len(shown) == 2


def test_task_command_has_foe_casts_and_eval(svc, tmp_path):
    """Задание плана → ai_train: свой прогон, соперник, фиксированные арты, проверка из eval_games партий."""
    cfg, p = _cfg(), _paths(svc, tmp_path)
    argv = svc.command(cfg, p, {"kind": "ppo", "task": "fire-frost-fixed", "hero": "fire", "minutes": 60.0}, 60.0)
    assert argv[argv.index("--name") + 1] == "t1-fire-frost-fixed"
    assert argv[argv.index("--foe") + 1] == "frost"
    assert argv[argv.index("--casts") + 1] == "fire=rapid;frost=shield"
    assert argv[argv.index("--eval-games") + 1] == "60"
    assert "--init" not in argv


def test_next_task_of_same_hero_starts_from_previous_net(svc, tmp_path):
    cfg, p = _cfg(), _paths(svc, tmp_path)
    prev = p.runs / p.run("fire-frost-fixed")
    prev.mkdir(parents=True)
    (prev / "ckpt.pt").write_bytes(b"x")
    argv = svc.command(cfg, p, {"kind": "ppo", "task": "fire-all", "hero": "fire", "minutes": 60.0}, 60.0)
    assert argv[argv.index("--init") + 1] == str(prev / "ckpt.pt")
    argv = svc.command(cfg, p, {"kind": "ppo", "task": "frost-all", "hero": "frost", "minutes": 60.0}, 60.0)
    assert "--init" not in argv                               # другой герой — с подражания
    own = p.runs / p.run("fire-all")
    own.mkdir(parents=True)
    (own / "ckpt.pt").write_bytes(b"x")
    argv = svc.command(cfg, p, {"kind": "ppo", "task": "fire-all", "hero": "fire", "minutes": 60.0}, 60.0)
    assert "--init" not in argv                               # уже идёт — продолжает своё


def test_task_moves_on_by_goal_or_stuck(svc, tmp_path):
    cfg, p = _cfg(), _paths(svc, tmp_path)
    st = {"task": 0, "results": {}}
    _evals(p, "fire-frost-fixed", [{"score": 0.65, "plateau": 0}])       # нулевая проверка не в счёт
    svc.check_task(cfg, p, st)
    assert st["task"] == 0
    _evals(p, "fire-frost-fixed", [{"score": 0.2, "plateau": 0}, {"score": 0.61, "plateau": 0}])
    svc.check_task(cfg, p, st)
    assert st["task"] == 1 and st["results"]["fire-frost-fixed"]["verdict"] == "goal"
    _evals(p, "fire-all", [{"score": 0.3, "plateau": 0}, {"score": 0.2, "plateau": 9}])   # stuck по умолчанию 10
    svc.check_task(cfg, p, st)
    assert st["task"] == 1
    _evals(p, "fire-all", [{"score": 0.3, "plateau": 0}, {"score": 0.2, "plateau": 10}])
    svc.check_task(cfg, p, st)
    assert st["task"] == 2 and st["results"]["fire-all"]["verdict"] == "stuck"
    assert "застряло" in p.log.read_text(encoding="utf-8")


def test_fixed_casts_limit_own_shop_and_replay_keeps_them():
    """Фиксированные арты: своя лавка продаёт касты только из набора (банки — как всегда); повтор помнит набор."""
    from duel.ai_env import Env, set_casts
    from duel.match import Match
    from duel.replay import Player, Recorder
    m = Match(seed=3, heroes={"blue": "fire", "red": "frost"})
    set_casts(m, {"fire": ["rapid", "triple"], "frost": ["shield"]})
    blue_shop = next(s for s in m.shops if s.kind == "blue")
    red_shop = next(s for s in m.shops if s.kind == "red")
    stock_b, stock_r = m.shop_stock(blue_shop), m.shop_stock(red_shop)
    assert "rapid" in stock_b and "firewings" not in stock_b and "heal_potion" in stock_b
    assert "shield" in stock_r and "icewalk" not in stock_r
    rec = Recorder(m, "lab")
    assert rec.head["casts"] == {"blue": ["rapid", "triple"], "red": ["shield"]}
    assert Player(rec.data(m)).match.cast_pool == {"blue": {"rapid", "triple"}, "red": {"shield"}}
    env = Env(seed=1, hero="fire", foe_hero="frost", casts={"fire": ["rapid"], "frost": ["shield"]})
    env.reset()
    assert {p.hero for p in env.match.players} == {"fire", "frost"}
    assert env.match.cast_pool[env.side] == {"rapid"}


def test_service_lab_pairs_and_item_report(tmp_path):
    """Турнир — только игровые герои; «цена вещи»: группа — без подарка и с подарками, вещи — своего героя;
    партии, кончившиеся до подарка, не в счёт; в отчёте — игровые названия."""
    sys.path.insert(0, str(ROOT / "tools"))
    import service_lab
    pairs = service_lab.hero_pairs()
    assert len(pairs) == 30 and ("fire", "frost") in pairs and all(a != b for a, b in pairs)
    size = 1 + service_lab.SERVICE_GIFTS
    jobs = service_lab.item_jobs(0, size * 2)
    assert jobs[0]["grant"] is None and all(j["grant"]["do"] == "give" for j in jobs[1:size])
    assert len({j["seed"] for j in jobs[:size]}) == 1
    fire = service_lab.gifts("fire")
    assert "ash" in fire and "boots" in fire and all(j["grant"]["kind"] in fire for j in jobs[1:size])
    later = service_lab.item_jobs(size * 60, size)            # через круг пар — другая сторона и другие вещи
    assert later[1]["grant"]["kind"] not in [j["grant"]["kind"] for j in jobs[1:size]]
    g = {"at": 60.0, "to": "blue", "do": "give", "kind": "ash"}
    rows = []
    for seed, base_w, gift_w, length in ((1, "red", "blue", 200), (2, "blue", "blue", 300), (3, "red", "red", 30)):
        rows += [{"seed": seed, "heroes": ["fire", "frost"], "winner": base_w, "length": length, "grant": None},
                 {"seed": seed, "heroes": ["fire", "frost"], "winner": gift_w, "length": length, "grant": g,
                  "gift": {"at": 60.0, "how": "new"}, "used": {"blue": {"ash": 1}}}]
    (tmp_path / "item.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = []
    service_lab.item_report(tmp_path, out)
    text = "\n".join(out)
    assert "1 кончились до подарка" in text and "From Ashes" in text and "100% →  50%" in text and "n=2; применений 1.0; уже была 0" in text
