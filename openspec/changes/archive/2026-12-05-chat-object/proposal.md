# Proposal

## Why

A11-2a…2c вынесли из MRO `Game` объекты `Seats`/`Away`, `Admin`/`Recent` и `AddonScreens`. Следующий
лист A11-2 — `ChatMixin` (`duel/client_chat.py`, 657 строк): чат двух игроков по сети, консоль `~`
и тестовые команды `/give`, `/ammo`, `/hp`, `/bot`, `/drops`, `/set`. Его состояние
(`chat_typing`, `chat_text`, `chat_swallow`, `chat_lines`, `console`, `console_scroll`,
`console_hist*`, `show_netstats`) лежит в `Game.__dict__`, а зависимости (сеть, матч, настройки,
повтор, уведомления, пауза, клавиши) видны только через `self`. Это четвёртый шаг того же разбора:
примеси → объекты.

## What Changes

- `ChatMixin` → класс `Chat` (`duel/client_chat.py`): состояние чата и консоли — поля объекта;
  зависимости — узкий `ChatContext` (окно, сеть, сессия, уход, стек экранов, настройки, зажатые
  клавиши; изменяемые значения — колбэками: `common_keys()`, `net_stats()`, `test_bot()`, `mates()`,
  `warm_bot()`, `rec()`, `watching()`, `net_match()`, `my_net_stats()`, `player_label()`,
  `side_color()`, `apply_keys()`, `pause_key_p()`, `server_can()`, `set_language()`).
- `Game` больше не наследует `ChatMixin`, держит `game.chat`; три входа консоли/чата сохраняются:
  `client_input` (клавиши и текст), `game.on_event` (колесо), `screen_table` (рисование консоли вне
  партии), плюс `screens`/`screens_net` (рисование чата) и `client_net` (приём сообщений, сброс).
- Методы и состояние вызываются через `game.chat.*`; `hint_keys`, `chat_system`, `chat_reset` и
  `draw_chat` с `Game` уходят.
- Тесты переведены на `game.chat.*`; сторож объектов расширен.
- Поведение, вид, снимок, команды, повторы, `PROTO` и баланс MUST NOT меняться; формат сетевых
  сообщений чата и `test_mode` — тоже.

**BREAKING (внутри кода):** `game.chat_key`, `game.chat_text`, `game.chat_command`,
`game.chat_lines`, `game.console`, `game.show_netstats` и т. п. больше не живут на `Game`; путь —
`game.chat.*`.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Чат и консоль — объект»: состояние и зависимости чата, консоли
  и тестовых команд принадлежат объекту, `Game` только пересылает события и кадр; поведение,
  тексты и сетевые сообщения не меняются.

## Impact

- Код: `duel/client_chat.py`, `duel/game.py`, `duel/client_input.py`, `duel/client_net.py`,
  `duel/client_lobby.py`, `duel/screens.py`, `duel/screens_net.py`, `duel/screen_table.py`.
- Тесты: `tests/test_chat.py`, `tests/test_testcmd.py`, `tests/test_range_overlay.py`,
  `tests/test_net_menu.py`, `tests/test_net_pause.py`, `tests/test_compat.py`, `tests/test_replay.py`,
  `tests/test_client_objects.py`.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md`, `docs/queue/README.md`.
- Не затрагивается: правила, баланс, `PROTO`, формат снимка/команд/реплеев, сервер, лаборатория,
  чат лобби (`lobby_chat_*`).
