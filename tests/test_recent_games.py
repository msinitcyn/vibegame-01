"""«Последние игры» в лобби: сервер отдаёт список своих сетевых партий и повтор кусками; игра показывает
список, повтор, и Esc возвращает в список, потом в лобби."""
import pygame

from duel import logs
from duel.commands import Command
from duel.match import Match
from duel.replay import Recorder
from tests.test_mouse_ui import click, redraw
from tests.test_net_menu import frames


def write_net_replay(folder, seed, mode="net-bot", ticks=600, players=None):
    m = Match(seed=seed, heroes={"blue": "fire", "red": "dark"})
    rec = Recorder(m, mode, players=players or {"blue": "Тест", "red": "bot"})
    for _ in range(ticks):
        c = {"blue": Command(move=(1, 0), aim=0.5, fire=True), "red": Command(move=(0, 1))}
        rec.tick(c)
        m.step(1 / 60, c)
    return rec.save(folder, m)


def enter_own_lobby(game):
    game.state = "menu"
    redraw(game, game.draw_menu)
    click(game, game.hits[game.menu.index("net")][0].center)
    redraw(game, game.draw_join)
    create = next(h[0] for h in game.hits if h[0].w == 640 and h[0].y > 500)
    click(game, create.center)
    game.entry_name = "Тест"
    redraw(game, game.draw_entry)
    guest = next(h for h in game.hits if h[0].w == 460 and h[0].h == 40)
    click(game, guest[0].center)
    frames(game, lambda: game.net_session.lobby_you)


def run(game, until, timeout=5.0):
    """Кадры игры целиком (как в run): лобби слушается и в «Последних играх», и в повторе из них."""
    import time
    deadline = time.monotonic() + timeout
    while not until():
        assert time.monotonic() < deadline, "не дождались"
        game.frame()


def test_recent_games_list_watch_and_back(game):
    old = write_net_replay(logs.log_dir(), 1, ticks=60)
    big = write_net_replay(logs.log_dir(), 2, ticks=6000)                 # долгая — кусками
    write_net_replay(logs.log_dir(), 3, mode="test")                     # не сетевая — в список не попадает
    enter_own_lobby(game)
    try:
        assert game.server_can("recent")
        game.on_key(pygame.KSCAN_G)
        assert game.state == "recent"
        run(game, lambda: game.recent.list is not None)
        ids = [r["id"] for r in game.recent.list]
        assert big.name in ids and old.name in ids and all("-test-" not in i for i in ids)
        game.recent.index = ids.index(big.name)
        game.draw_recent()
        game.on_key(pygame.KSCAN_RETURN)
        run(game, lambda: game.session.replay is not None)
        assert game.session.replay.length >= 6000 and game.session.replay_back == "recent"
        game.on_key(pygame.KSCAN_ESCAPE)                                  # из повтора — в список
        assert game.state == "recent" and game.session.replay is None
        game.on_key(pygame.KSCAN_RIGHT)                                   # «мои»
        assert game.recent.mine and game.recent.rows()                    # «Тест» — это я
        game.on_key(pygame.KSCAN_ESCAPE)                                  # в лобби
        assert game.state == "lobby"
    finally:
        game.leave_net()


def test_server_sends_replay_in_chunks_and_rejects_bad_names(tmp_path, monkeypatch):
    import base64
    from duel import server as server_mod
    from duel.server import Server
    srv = Server(0, log=lambda t: None, discovery_port=None, dump_dir=tmp_path)
    try:
        path = write_net_replay(tmp_path, 5, ticks=3000)
        monkeypatch.setattr(server_mod, "RECENT_CHUNK", 1000)
        sent = []

        class Fake:
            def send(self, msg):
                sent.append(msg)
        srv.send_recent_game(Fake(), path.name)
        assert len(sent) > 2 and all(m["n"] == len(sent) for m in sent)
        assert base64.b64decode("".join(m["data"] for m in sent)) == path.read_bytes()
        sent.clear()
        srv.send_recent_game(Fake(), "../settings.json")                 # путь не подсунуть
        assert sent[0].get("error")
        assert [r["id"] for r in srv.recent_games()] == [path.name]
    finally:
        srv.close()


def test_lab_replays_listed_and_paths_kept_inside(tmp_path):
    """Свой сервер с --lab-replays: партии проверок обучения ИИ (ai_runs/<прогон>/eval/<проверка>/) — в списке
    «Повторов» с подписью проверки и открываются по имени; имя с выходом из папки — не открывается."""
    import shutil
    from duel.server import Server
    logs_dir, runs = tmp_path / "logs", tmp_path / "ai_runs"
    logs_dir.mkdir()
    src = write_net_replay(logs_dir, seed=1, ticks=60)            # пишет в logs/replays/
    check = runs / "fire-v2" / "eval" / "fire-v2-u0054"
    check.mkdir(parents=True)
    lab = check / "20991231-235959-lab-900001.json.gz"      # позже сетевой — первой в списке
    shutil.copy(src, lab)
    srv = Server(0, host="127.0.0.1", log=lambda *a: None, discovery_port=None, dump_dir=logs_dir,
                 lab_replays=runs)
    try:
        rows = srv.recent_games()
        assert len(rows) == 2
        assert rows[0]["id"] == "lab~fire-v2~fire-v2-u0054~" + lab.name and rows[0]["lab"] == "fire-v2-u0054"
        assert srv.replay_path(rows[0]["id"]) == lab
        for bad in ("lab~..~x~" + lab.name, "lab~fire-v2~../../x~" + lab.name, "../" + lab.name,
                    "lab~fire-v2~fire-v2-u0054~/etc/passwd"):
            assert srv.replay_path(bad) is None
    finally:
        srv.close()


def test_recent_list_streams_and_index_survives_restart(tmp_path, monkeypatch):
    """Список «Повторов» уходит частями (первая — reset, последняя — more=False), а оглавление пишется рядом
    с повторами: новый сервер строит список, не читая сами повторы."""
    from duel import server as server_mod
    from duel.server import Server
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    path = write_net_replay(logs_dir, seed=1, ticks=60)
    srv = Server(0, host="127.0.0.1", log=lambda *a: None, discovery_port=None, dump_dir=logs_dir)
    try:
        msgs = list(srv.recent_messages())
        assert msgs[0]["reset"] and not msgs[-1]["more"] and all(m["more"] for m in msgs[:-1])
        assert [r["id"] for m in msgs for r in m["list"]] == [path.name]
    finally:
        srv.close()
    assert (path.parent / server_mod.RECENT_INDEX).exists()
    monkeypatch.setattr(server_mod, "replay_load", lambda p: (_ for _ in ()).throw(AssertionError("читал повтор")))
    srv = Server(0, host="127.0.0.1", log=lambda *a: None, discovery_port=None, dump_dir=logs_dir)
    try:
        assert [r["id"] for r in srv.recent_games()] == [path.name]
    finally:
        srv.close()
