# Proposal

## Why

После A5 партия живёт в `Session`, но окно, часы, звук, настройки и шрифты по-прежнему лежат прямо
на `Game` (`screen`, `fullscreen`, `clock`, `audio`, `settings`, `font`, `measure_font`, `small`,
`tiny`, `tiny_text`, `big`) вместе с методами F11 и главным циклом. Это не партия и не экран: окно и
звук переживают смену партии и не должны знать о её полях. Это часть `B1` плана `A5b`.

## What Changes

- Новый `duel/app.py`: `App` — настройки, звук, окно и его режим, часы, шрифты, механика F11
  (`toggle_fullscreen`, `sdl_window`, `window_fullscreen`, `software_mode`) и циклы
  `run(frame)`/`run_web(frame)`.
- `Game` создаёт `self.app = App(windowed)`; `Game.settings`, `audio`, `screen`, `fullscreen`, `clock`,
  `font*`, `measure_font` — свойства-адаптеры.
- `Game.run`/`run_web` запускают цикл через `App`, а закрытие сети/своего сервера остаётся в `Game`.
- `Game.toggle_fullscreen`/`sdl_window`/`window_fullscreen`/`software_mode` переезжают в `App`;
  `InputMixin` вызывает `self.app.toggle_fullscreen()`, тесты F11 патчат `game.app`.
- Тесты: новый `tests/test_app.py` (адаптеры, окно/цикл без настоящего окна), правки
  `tests/test_controls.py` — только цели `monkeypatch`.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: окно, звук, настройки, шрифты и цикл принадлежат `App`; `Game` — фасад. Вид,
  поведение F11, звук, настройки и последовательность кадров не меняются.

## Impact

- Новый файл `duel/app.py`; правки `duel/game.py`, `duel/client_input.py`, `tests/test_controls.py`.
- `main.py`, `web/main.py` не меняются: `Game(...).run()` и `run_web()` остаются точками входа.
- Снимок, команды, реплеи, `PROTO`, правила не затрагиваются.
