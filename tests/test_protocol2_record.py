"""Записи сценок и роликов: проигрываются до конца, состояние — как у живой сцены на каждом кадре."""
import json

import pygame
import pytest

from duel.protocol2.record import FPS, RecordPlayer, read
from duel import scene_records as record_scene


@pytest.fixture(autouse=True)
def display():
    pygame.init()
    pygame.display.set_mode((1, 1))


@pytest.mark.parametrize("kind", ["lasso", "firering", "zombies", "smoke"])
def test_demo_record_matches_live_scene(tmp_path, kind):
    from duel.demos import DEMO_ASPECT, DEMO_DIR
    from duel.scene import Scene
    path = record_scene.record_demo(kind, tmp_path)
    header, frames = read(path)
    assert header["kind"] == "demo" and header["stages"][0]["data"]["heroes"]
    live = Scene(json.loads((DEMO_DIR / f"{kind}.json").read_text(encoding="utf-8")), DEMO_ASPECT)
    player = RecordPlayer(header, frames)
    k = 0
    while not player.done:
        fr = player.next()
        if k:
            live.update(1 / FPS)
        assert player.state == json.loads(json.dumps(live.snapshot())), f"кадр {k}"
        assert fr["cam"] == [round(v, 1) for v in live.cam]
        k += 1
    assert k == round(live.length * FPS) + 1


def test_movie_record_plays_every_stage(tmp_path):
    from duel.movie import load
    path = record_scene.record_movie("intro", tmp_path)
    header, frames = read(path)
    assert len(header["stages"]) == len(load("intro")["scenes"])
    player = RecordPlayer(header, frames)
    seen = set()
    while not player.done:
        fr = player.next()
        seen.add(fr["s"])
    assert seen == set(range(len(header["stages"])))


def test_records_are_in_content_pack():
    from duel.content_pack import asset_files
    names = {rel for rel, _ in asset_files()}
    assert "records/movies/intro.rec.gz" in names and "records/demos/lasso.rec.gz" in names
