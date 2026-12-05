"""Protocol-типы границ между слоями (A10): что вызывающий вправе ждать от соседа.

Только типы: модуль не импортирует pygame, правила и приложение. Конкретные классы
(`duel.lives.LifeProvider`, `duel.flow.MatchFlow`, `duel.session.Session`, `duel.net.Conn`,
экраны `duel/screen_*.py`, поверхность pygame) подходят структурно — поведение не меняется.

Это не полная типизация проекта: `Inventory`, кодек команд, `config`, манифест и `entities` —
данные и чистые функции, а не границы замещения, поэтому протоколов для них нет.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LifeProvider(Protocol):
    """Кто решает после гибели, есть ли ещё жизнь и кого можно выбрать (A4)."""

    def initial_lives(self, mode: str = "1v1") -> int: ...

    def options(self, p: Any, match: Any) -> tuple: ...

    def grant(self, p: Any, match: Any) -> Any | None: ...

    def accepts(self, p: Any, hero: str, match: Any) -> bool: ...


@runtime_checkable
class MatchFlow(Protocol):
    """Смерть, выбор героя, новая жизнь и итог партии — то, что `Match` зовёт у `flow` (A4)."""

    def is_picking(self, p: Any) -> bool: ...

    def waiting_players(self) -> list: ...

    def is_waiting(self) -> bool: ...

    def pick_candidates(self, p: Any) -> list: ...

    def pick(self, p: Any, hero: str) -> bool: ...

    def on_pick(self, commands: dict) -> None: ...

    def on_tick(self) -> None: ...

    def sell_out(self, p: Any) -> Any: ...

    def next_life(self, p: Any) -> Any: ...

    def respawn(self, p: Any) -> Any: ...

    def update_teams(self) -> Any: ...


@runtime_checkable
class Session(Protocol):
    """Текущая партия и её снимок: то, что `Game` и экраны читают через `ctx.session` (A5)."""

    match: Any
    snap: dict
    paused: bool

    def attach(self, match: Any) -> Any: ...

    def refresh(self) -> dict: ...

    def step(self, commands: dict, dt: float) -> list: ...


@runtime_checkable
class NetTransport(Protocol):
    """Соединение сети глазами комнаты: `duel.net.Conn` и `duel.ws.WSConn` (A9)."""

    def send(self, msg: dict) -> None: ...

    def send_line(self, data: bytes) -> None: ...

    def recv(self) -> list: ...

    def close(self) -> None: ...


@runtime_checkable
class Screen(Protocol):
    """Экран вне партии — модуль с `draw(ctx)` и `key(ctx, scancode)` (A5b/B3c)."""

    def draw(self, ctx: Any) -> None: ...

    def key(self, ctx: Any, scancode: int) -> None: ...


@runtime_checkable
class Renderer(Protocol):
    """Куда рисуется кадр: поверхность pygame (`pygame.Surface`) или её заглушка в тестах (A1/A5)."""

    def blit(self, source: Any, dest: Any, area: Any = None, special_flags: int = 0) -> Any: ...

    def fill(self, color: Any, rect: Any = None, special_flags: int = 0) -> Any: ...

    def get_size(self) -> tuple[int, int]: ...
