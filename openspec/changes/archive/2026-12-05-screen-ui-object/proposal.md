# Proposal

## Why

`hit`/`hovered`/`button`/`wrap` жили в `ScreensMixin`, хотя это не отрисовка партии, а общий UI
экранов: кликабельные места кадра, подсветка и кнопки. Из-за этого `ScreenContext` звал `Game`, а
A11 не мог убрать адаптеры.

## What Changes

- `duel/ui/screen.py`: `ScreenUI` — `hits`, `hit`, `hovered`, `button`, `back_button`, `wrap`;
  окно и шрифты берёт у `Game`, партии не знает.
- `Game.ui` — один `ScreenUI` на приложение; `Game.hits` — свойство для тестов/ввода.
- `hit`/`hovered`/`button`/`wrap`/`back_button` убраны из `ScreensMixin`; вызовы в экранах и отрисовке
  партии идут через `self.ui.*`.
- `movie_pick` сохраняет/подменяет `game.ui.hits` и `game.ui.hovered`.

## Capabilities

### Modified Capabilities

- `client`: кликабельные места кадра и кнопки экранов SHALL принадлежать `ScreenUI`, а не `Game`.
  Порядок `hits` (последний нарисованный — сверху), подсветка и поведение кнопок MUST NOT меняться.

## Impact

- Новый `duel/ui/screen.py`; правки `duel/screens.py`, `duel/screen_context.py`, `duel/game.py`,
  `duel/movie_pick.py`, экранных миксинов и `tests/test_heroes.py` (подмена `hovered` у `game.ui`).
- `PROTO`, снимок, команды, правила и повторы не затрагиваются.
