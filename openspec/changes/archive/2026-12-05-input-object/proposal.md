# Proposal

## Why

После A11-2f у `Game` осталось две прямые примеси: `InputMixin` и `ScreensMixin`
(`ScreenFrames`). `InputMixin` (`duel/client_input.py`, 711 строк, 43 метода) — клавиатура, мышь,
геймпады, прицел, пауза, ходьба и покупки; его состояние (`mouse_*`, `walk_*`, `aim_*`, `keys_net`,
`armed`, `drag_item`, …) лежит в `Game.__dict__`, а зависимости (экран, меню, сеть, выбор героев,
партия) видны только через `self`. Это последняя крупная примесь A11-2 перед закрытием A11.

## What Changes

- `InputMixin` → класс `Input` + `InputContext` (`duel/client_input.py`): ввод и его состояние
  доступны через `game.input`; зависимости — объекты/колбэки.
- `Game` больше не наследует `InputMixin`, держит `game.input`; прежние точки входа (`on_key`,
  `on_text`, `on_mouse_*`, `axis`, `aim_for`, `pad_held`, `pause_key_p`, …) — тонкие делегаты
  `Game`, поэтому `Game.on_event`, экраны, другие объекты и тесты работают без переписывания.
- Состояние ввода пока остаётся в `Game` (один источник) и читается/пишется через
  `InputContext` с живым доступом (как у `Menus`); перенос — при закрытии A11.
- `Game.WALK_ARRIVE`/`PAUSE_ROWS`/`NET_PAUSE_ROWS` остаются константами (значения из `Input`).
- После этого — `tools/build_web.py`; браузерную проверку делает пользователь.
- Поведение, вид, снимок, команды, `PROTO` и баланс MUST NOT меняться.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Ввод — объект»: клавиатура, мышь, геймпады, прицел, пауза,
  ходьба и покупки принадлежат объекту, `Game` только пересылает события; поведение не меняется.

## Impact

- Код: `duel/client_input.py`, `duel/game.py`.
- Тесты: `tests/test_client_objects.py`; остальные — без переписывания сценариев.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md`, `docs/queue/README.md`.
- Не затрагивается: правила, баланс, `PROTO`, сервер, снимок, реплеи.
