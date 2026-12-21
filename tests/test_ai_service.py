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


def _cfg(gen="t1", heroes=("fire", "frost")):
    return {"generation": gen, "workers": 1, "nice": 0, "stop_timeout": 5, "max_failures": 2,
            "position": {"games": 100, "retrain_growth": 0.25, "data_minutes": 30, "publish": "position-pub"},
            "ppo": {"slice_minutes": 60, "args": [],
                    "heroes": [{"hero": h, "publish": f"ai-{h}", "args": []} for h in heroes]}}


def _paths(svc, tmp_path, gen="t1"):
    return svc.Paths(gen, runs=tmp_path / "runs", ai=tmp_path / "ai")


def _games(paths, n, start=0):
    paths.data.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(paths.data / f"data-x-{start:05d}.npz", game=np.arange(start, start + n).repeat(3))


def test_config_in_repo_is_valid(svc):
    cfg = svc.load_config()
    assert cfg["ppo"]["heroes"] and cfg["position"]["games"] > 0


def test_config_errors_are_readable(svc, tmp_path):
    bad = tmp_path / "c.json"
    bad.write_text(json.dumps({"generation": "x", "position": {}, "ppo": {}}))
    with pytest.raises(ValueError, match="position.games"):
        svc.load_config(bad)


def test_plan_order(svc):
    cfg = _cfg()
    st = {"last": None, "trained_on": 0, "next_hero": 0}
    assert svc.next_stage(cfg, st, 0, False)["kind"] == "data"
    assert svc.next_stage(cfg, {**st, "last": "data"}, 50, False)["kind"] == "data"      # без оценщика — только сбор
    assert svc.next_stage(cfg, st, 100, False)["kind"] == "evaluator"
    s = svc.next_stage(cfg, {**st, "trained_on": 100}, 100, True)
    assert s == {"kind": "ppo", "hero": "fire", "minutes": 60.0}
    assert svc.next_stage(cfg, {**st, "trained_on": 100, "next_hero": 3}, 100, True)["hero"] == "frost"
    # данных не хватает, оценщик есть — сбор и PPO чередуются
    assert svc.next_stage(cfg, {**st, "trained_on": 100, "last": "ppo"}, 50, True)["kind"] == "data"
    assert svc.next_stage(cfg, {**st, "trained_on": 100, "last": "data"}, 50, True)["kind"] == "ppo"
    # цель подняли — данных стало заметно больше: переучить
    cfg["position"]["games"] = 200
    assert svc.next_stage(cfg, {**st, "trained_on": 100}, 200, True)["kind"] == "evaluator"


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
    p.best("fire").write_text('{"f": 1}')
    assert sorted(svc.publish(cfg, p)) == ["ai-fire.json", "position-pub.json"]
    assert (p.ai / "ai-fire.json").read_text() == '{"f": 1}'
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

    def run(argv, on_tick, tick=svc.TICK, stop_file=None):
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
    svc.save_state(p, {"current": {"kind": "ppo", "hero": "fire", "minutes": 60, "done": 12},
                       "heroes": {"fire": {"minutes": 90}}, "trained_on": 40})
    run = p.runs / p.run("fire")
    run.mkdir(parents=True)
    (run / "eval_summary.jsonl").write_text(json.dumps({"score": 0.42, "best": True}) + "\n")
    text = svc.status(cfg, p)
    assert "PPO за fire, прошло 12 из 60 мин" in text
    assert "партий для оценщика: 40 из 100" in text
    assert "fire: обучено 1.5 ч, последняя проверка 42% побед (лучшая)" in text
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
    svc.save_state(p, {"current": {"kind": "ppo", "hero": "fire", "minutes": 60, "done": 75}, "next_hero": 0,
                       "trained_on": 100, "heroes": {}, "last": "ppo", "failures": 0})
    calls = _stub(monkeypatch, svc, "pass")
    monkeypatch.setattr(svc, "command", lambda c, pa, stage, left: calls.append(stage.get("hero")) or
                        [sys.executable, "-c", "pass"])
    assert svc.serve(cfg, p, once=True) == 0
    assert calls == ["frost"]


def test_loop_ppo_records_games_and_evaluator_follows(svc, tmp_path):
    """Круг «оценщик ⇄ бот»: PPO пишет свои партии в данные оценщика; прибавилось — оценщик доучивается."""
    cfg, paths = _cfg(), _paths(svc, tmp_path)
    argv = svc.command(cfg, paths, {"kind": "ppo", "hero": "fire", "minutes": 60.0}, 60.0)
    assert argv[argv.index("--record-position") + 1] == str(paths.data)
    cfg["position"]["retrain_growth"] = 0.03
    st = {"last": "ppo", "trained_on": 100, "next_hero": 1}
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
