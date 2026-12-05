# Proposal

## Why

A11-2a и A11-2b вынесли из MRO `Game` объекты `Seats`/`Away` и `Admin`/`Recent`. Следующий лист
A11-2 — `AddonsMixin` (`duel/client_addons.py`, 401 строка): экраны списка аддонов и экрана аддона.
Его состояние (`addons_index`, `addon_rows`, `addon_screen`, `addon_index`, `addon_scroll`, `addon_sel`,
`addon_drag`, `addon_notice_*`) до сих пор лежит в `Game.__dict__`, а зависимости (UI, окно, менеджер
аддонов, переходы экранов) видны только через `self`. Это третий шаг того же разбора: примеси → объекты
с явными зависимостями.

## What Changes

- `AddonsMixin` → класс `AddonScreens` (`duel/client_addons.py`): состояние списка и открытого экрана
  аддона — поля объекта; зависимости — `app`, `ui`, `screen_stack`, менеджер аддонов (`addons()`),
  `on_key()`, `ui_mouse()`.
- `Game` больше не наследует `AddonsMixin`, держит `game.addon_screens`; для таблицы экранов остаются
  тонкие делегаты `draw_addons`, `addons_key`, `draw_addon`, `addon_key`.
- `ScreenContext` отдаёт `ctx.addon_screens`; `open_addons` ведёт в объект. Пересылки `addon_*` и
  `mono` из контекста убираются — состояние и шрифт принадлежат объекту.
- Ввод, колесо мыши и отпускание кнопки (`client_input.py`, `game.on_event`) зовут методы объекта;
  порядок отрисовки, `ui.hit` и тексты не меняются.
- Тесты переведены на `game.addon_screens.*`; сторож объектов расширен.
- `duel/addons.py` (API аддонов: `add_screen`, `on_draw_field`, виджеты, `storage`) MUST NOT меняться.
- Поведение, вид, снимок, команды, повторы, `PROTO` и баланс MUST NOT меняться.

**BREAKING (внутри кода):** `game.open_addons()`, `game.addons_list_rows()`, `game.addon_current()`,
`game.addon_scroll` и т. п. больше не живут на `Game`; путь — `game.addon_screens.*`.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Экраны аддонов — объект»: состояние и зависимости экранов аддонов
  принадлежат объекту, `Game` только пересылает кадр и клавиши; API аддонов и поведение экранов не
  меняются.

## Impact

- Код: `duel/client_addons.py`, `duel/game.py`, `duel/screen_context.py`, `duel/client_input.py`.
- Тесты: `tests/test_addons.py`, `tests/test_client_objects.py`.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md`, `docs/queue/README.md`.
- Не затрагивается: `duel/addons.py` и встроенные аддоны, правила, баланс, `PROTO`, формат
  снимка/команд/реплеев, сервер, лаборатория.
