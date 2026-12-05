# Proposal

## Why

`Updater` и `update_frame` жили на `Game`, хотя обновление — часть приложения (окно, звук, настройки),
а не партии. Игра создаёт `Updater` в `Game.__init__`, экран обновления рисуется из `Game`.

## What Changes

- `App.__init__`: `self.updater = Updater()`.
- `App.update_frame(draw)`: кадр установки — проверка `ready`, `installing`, `install()`, выход/рестарт.
- `Game.updater` — свойство `app_property` для совместимости (тесты и меню); `Game.update_frame()` —
  тонкий делегат `App.update_frame(self.draw_update)`.
- `Game` больше не импортирует и не создаёт `Updater`.

## Capabilities

### Modified Capabilities

- `client`: проверка и установка обновления SHALL жить в `App`. Экран обновления, состояния
  `checking`/`available`/`downloading`/`ready`/`error`, установка и перезапуск MUST NOT меняться.

## Impact

- Правки `duel/app.py`, `duel/game.py`, `duel/client_menus.py`.
- `PROTO`, снимок, команды, правила, повторы и сеть не затрагиваются.
