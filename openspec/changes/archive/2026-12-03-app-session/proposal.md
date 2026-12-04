# Proposal

## Why

`Game` (`duel/game.py`, 876 строк) наследует 12 миксинов и держит всё состояние приложения в одном
пространстве атрибутов `self`: 256 полей состояния, из них 127 заводятся в `Game.__init__`, а 107
пишутся более чем из одного класса (`tools/attr_map.py`). Партия, снимок, пауза и повтор меняются из
`InputMixin`, `LobbyMixin`, `NetClientMixin` и `MenusMixin` — не видно, кто чем владеет.

A5 — самый рискованный шаг плана, поэтому он делается по частям. Этот шаг даёт карту владения и
первую часть — `Session` для текущей партии. Окно, цикл, сеть и роутер экранов остаются на месте до
`A5b`.

## What Changes

- `duel/session.py`: `Session` — владелец текущей партии (матч, снимок, пауза, повтор и его скорость,
  запись партии) с методами `attach`, `refresh`, `step`; `session_property` для адаптеров.
- `Game` создаёт `self.session`; старые `self.match`, `self.snap`, `self.paused`, `self.replay` и
  остальные поля партии — свойства-адаптеры. `refresh_snap` и `update` идут через `Session`.
- Геометрия кадра строится в начале `frame()` — до обработки событий; hit-testing
  (`item_at`/`status_at`/`pick_field_click`) читает `ensure_layout()`, а не layout прошлого кадра.
- `tools/attr_map.py` — карта атрибутов `Game` по AST (кто пишет, кто читает).
- `tests/test_session.py` — `Session` без окна, адаптеры `Game`, шаг партии; дополнение
  `tests/test_ui_layout.py` — ввод по текущему layout.
- `docs/arch-tasks/A5b.md` и refinement: App, NetSession, ScreenStack и остальные поля.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: состояние текущей партии живёт в одном объекте `Session`, а `Game` отдаёт его через
  свойства-адаптеры; геометрия интерфейса строится до ввода. Поведение, снимок, команды, реплеи и
  `PROTO` не меняются.

## Impact

- Новые файлы: `duel/session.py`, `tools/attr_map.py`, `tests/test_session.py`,
  `docs/arch-tasks/A5b.md`.
- Правки: `duel/game.py` (сессия, адаптеры, порядок layout), `duel/screens.py` (hit-testing через
  `ensure_layout`), `duel/client_menus.py` (клик по карточкам выбора через layout).
- `duel/snapshot.py`, `duel/match.py`, `duel/net.py`, формат реплеев и `PROTO` не затрагиваются.
- Риск — незаметно разойтись двум путям записи поля; страхуют отпечаток правил, полный прогон и
  тесты адаптеров.
