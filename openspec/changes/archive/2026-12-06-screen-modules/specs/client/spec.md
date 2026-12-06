# Spec Delta

## ADDED Requirements

### Requirement: Экраны — модули от `ScreenContext`

Экранные методы меню и сети SHALL жить в модулях `duel/ui/`, получающих `ScreenContext`;
`Game` MUST NOT наследовать их примеси. `Game` MAY диспетчеризовать метод по имени.
Вид, ввод, `ui.hit` и поведение MUST NOT меняться.

#### Scenario: Экран по имени

- **WHEN** таблица экранов или тест зовёт `draw_menu`/`draw_lobby`/`join_key` и т. п.
- **THEN** вызов уходит в `MenuScreens`/`NetScreens`/`PlayUI` с тем же контекстом и результатом

#### Scenario: Кадры

- **WHEN** отрисовка снята сторожем `tests/test_ui_frames.py`
- **THEN** хеши совпадают с эталоном
