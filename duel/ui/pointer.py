"""Переходы между координатами окна и поля партии.

В 2×2 поле больше окна и рисуется уменьшенным: верхняя панель HUD в окне,
остальное — масштаб `scale`. Формулы повторяют прежние `field_scale`,
`shop_cursor` и `draw_cursor`, чтобы поведение не изменилось.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import HEIGHT, TOP, WIDTH


@dataclass(frozen=True)
class Pointer:
    """Преобразование экран ↔ поле для окна `screen_size` и поля `field_size`."""

    screen_size: tuple[int, int] = (WIDTH, HEIGHT)
    field_size: tuple[float, float] | None = None
    top: int = TOP

    @property
    def scale(self) -> float:
        """Во сколько раз поле больше окна: 1×1 — 1, 2×2 — FIELD_2V2."""
        if not self.field_size:
            return 1.0
        return self.field_size[0] / self.screen_size[0]

    def screen_to_field(self, pos):
        """Точка окна → точка поля. None остаётся None."""
        if pos is None:
            return None
        k = self.scale
        if k == 1:
            return (pos[0], pos[1])
        return (pos[0] * k, self.top + (pos[1] - self.top) * k)

    def field_to_screen(self, pos):
        """Точка поля → точка окна. None остаётся None."""
        if pos is None:
            return None
        k = self.scale
        if k == 1:
            return (pos[0], pos[1])
        return (pos[0] / k, self.top + (pos[1] - self.top) / k)

    def screen_rect_to_field(self, rect):
        """Прямоугольник окна → прямоугольник поля."""
        if rect is None:
            return None
        x, y = self.screen_to_field((rect.left, rect.top))
        x2, y2 = self.screen_to_field((rect.right, rect.bottom))
        return (x, y, x2 - x, y2 - y)
