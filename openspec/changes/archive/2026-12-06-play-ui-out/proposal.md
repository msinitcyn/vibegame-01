# Proposal

## Why

`screens.py` был 1058 строк: поле, HUD, магазины, пауза, предпросмотр, подсказки и выбор на поле
лежали в `ScreensMixin` и знали только `Game`. A12-2 требует вынести отрисовку в `duel/ui/` и
оставить `screens.py < 400`, не изменив картинку (сторож кадров уже снят в `play-ui-frames`).

## What Changes

- Отрисовка партии → `duel/ui/play.py`, класс `PlayUI(ScreenContext)`: поле, HUD, магазины,
  пауза, предпросмотр артефактов, подсказки, выбор на поле.
- `PlayUI` читает недостающие поля через `ScreenContext`; добавлены свойства/методы контекста
  (`layout`, поля ввода, `armed_slot`, `pause_*`, `pick_field_candidates`, `side_color`, `pointer`,
  `ensure_layout` и т. п.).
- `ScreensMixin` остаётся точкой входа `Game`/таблицы экранов: тонкие делегаты в `PlayUI`;
  `screens.py` — 150 строк.
- Тест `test_team_net` патчит `duel.ui.play.draw_icon` вместо `duel.screens.draw_icon`.
- `Game` инициализирует `pick_spell` пустым словарём (экран выбора героев в изоляции).
- Хеши кадров `tests/data/ui_frames.json` MUST остаться прежними; поведение, вид, снимок/команды/
  реплеи, `PROTO` и баланс MUST NOT меняться.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Отрисовка партии — `PlayUI`»: кадр партии рисует объект от
  `ScreenContext`, `Game` только пересылает точки входа; картинка совпадает с эталоном.

## Impact

- Код: `duel/screens.py`, новый `duel/ui/play.py`, `duel/screen_context.py`, `duel/game.py`.
- Тесты: `tests/test_team_net.py` (цель патча), остальные без смысловых правок.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A12.md`, `docs/queue/README.md`.
- Не затрагивается: правила, баланс, `PROTO`, сервер, снимок, реплеи.
