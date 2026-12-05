"""Границы A1–A9: конкретные классы подходят под свои Protocol (A10).

Проверяем структуру, а не поведение: у объекта есть методы, которые ждёт вызывающий. Это ловит
случайное переименование/удаление метода в слое, который иначе проверяется только по поведению.
"""
import socket

import pygame

from duel import protocols
from duel import screen_crash_ask, screen_keys, screen_lang_pick, screen_settings, screen_update
from duel.flow import MatchFlow
from duel.lives import LifeProvider
from duel.match import Match
from duel.net import Conn
from duel.session import Session


def test_life_provider_fits_boundary():
    provider = LifeProvider(("fire", "frost"), 2)
    assert isinstance(provider, protocols.LifeProvider)


def test_match_flow_fits_boundary():
    match = Match(seed=1)
    assert isinstance(match.flow, protocols.MatchFlow)
    assert isinstance(MatchFlow(match, match.life_provider), protocols.MatchFlow)


def test_session_fits_boundary():
    assert isinstance(Session(), protocols.Session)


def test_net_transport_fits_boundary():
    a, b = socket.socketpair()
    conn = Conn(a)
    try:
        assert isinstance(conn, protocols.NetTransport)
    finally:
        conn.close()
        b.close()


def test_screen_modules_fit_boundary():
    for screen in (screen_crash_ask, screen_keys, screen_lang_pick, screen_settings, screen_update):
        assert isinstance(screen, protocols.Screen), screen.__name__


def test_pygame_surface_fits_renderer_boundary():
    assert isinstance(pygame.Surface((8, 8)), protocols.Renderer)
