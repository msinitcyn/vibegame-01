"""Кликабельные места кадра и мелкие UI-хелперы экранов.

`ScreenUI` принадлежит `Game` (`game.ui`) и один на приложение: `hits` — места, отмеченные при
отрисовке, `button`/`wrap` — общие кнопки и перенос строк. Ни партии, ни сети здесь нет.
"""
import pygame

from ..config import BLUE, GREY, WHITE


class ScreenUI:
    """Что нужно экрану для мыши и кнопок: hits, hover и мелкие хелперы."""

    def __init__(self, game):
        self.game = game
        self.hits = []                # [(Rect, по щелчку, при наведении)] — отмечает экран при отрисовке

    def hit(self, rect, click, hover=None):
        """Отметить место, которое можно нажать мышью (действует до следующей отрисовки)."""
        self.hits.append((pygame.Rect(rect), click, hover))

    def hovered(self, rect):
        """Курсор над прямоугольником (для подсветки)."""
        pos = getattr(self.game, "ui_mouse", None)
        return pos is not None and pygame.Rect(rect).collidepoint(pos) and not self.game.mouse_captured

    def button(self, center, label, click, w=None, sel=False, color=None, h=40):
        """Кнопка: подсвечивается под курсором, щелчок — click. h < 36 — низкая, мелким шрифтом."""
        font = self.game.app.font if h >= 36 else self.game.app.small
        img = font.render(label, True, WHITE)
        rect = pygame.Rect(0, 0, w or img.get_width() + 36, h)
        rect.center = center
        on = sel or self.hovered(rect)
        pygame.draw.rect(self.game.app.screen, (40, 46, 66) if on else (26, 29, 40), rect, border_radius=10)
        pygame.draw.rect(self.game.app.screen, color or (BLUE if on else GREY), rect, 2, border_radius=10)
        if not on:
            img = font.render(label, True, GREY)
        self.game.app.screen.blit(img, img.get_rect(center=rect.center))
        self.hit(rect, click)
        return rect

    def back_button(self):
        """«←» в левом верхнем углу — назад (как Esc)."""
        self.button((44, 30), "←", lambda: self.game.on_key(pygame.KSCAN_ESCAPE), w=56)

    def wrap(self, text, width, font=None):
        """Разбивает текст на строки, чтобы влезали в width пикселей (по умолчанию — мелкий шрифт)."""
        font = font or self.game.app.tiny_text
        lines, cur = [], ""
        for word in text.split():
            test = f"{cur} {word}".strip()
            if font.size(test)[0] <= width:
                cur = test
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines
