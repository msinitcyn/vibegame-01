# Proposal

## Why

`state` — строка, которую пишут девять классов (`Game`, `InputMixin`, `MenusMixin`, `LobbyMixin`,
`NetClientMixin`, `RecentMixin`, `AdminMixin`, `AddonsMixin`, `AwayMixin`), а читают `screen_frame`,
`on_key`, `pad_keys` и десятки экранов. `SCREENS` в `duel/screen_table.py` уже описывает экран
записью, но сама «где мы сейчас» живёт в общем пространстве `Game`. Это первая часть `B3` плана
`A5b`: один владелец текущего экрана и история переходов, без переписывания экранов.

## What Changes

- Новый `duel/screen_stack.py`: `ScreenStack` — имя текущего экрана, запись `Screen` из `SCREENS`,
  история; `replace` (прежнее поведение `state = …`), `push`/`pop`/`reset` для следующих шагов.
- `Game` создаёт `self.screen_stack`; `Game.state` — свойство-адаптер (геттер и сеттер).
- `screen_frame`, `on_key`, `pad_keys` берут запись экрана из `self.screen_stack.current()`, а не
  `SCREENS.get(self.state)`.
- Тесты `tests/test_screen_stack.py`: replace/push/pop/reset, адаптер `Game.state`, `screen_frame`
  рисует текущий экран.
- `B3b` (экраны с контекстом) и `B3c` (очередь/отсчёт/попапы) — следующие шаги, не этот.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: текущий экран клиента живёт в `ScreenStack`; `Game.state` остаётся совместимым именем.
  Вид, переходы и поведение экранов MUST NOT меняться.

## Impact

- Новый файл `duel/screen_stack.py`; правки `duel/game.py`, `duel/screen_table.py`,
  `duel/client_input.py`; новый `tests/test_screen_stack.py`.
- Экраны, меню, сеть, правила, снимок и `PROTO` не переписываются.
