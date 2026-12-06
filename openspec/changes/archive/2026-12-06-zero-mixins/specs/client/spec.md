# Spec Delta

## ADDED Requirements

### Requirement: Game без примесей

`Game` MUST NOT наследовать миксины; кадр экрана и `prep_*` SHALL выполнять объекты от
`ScreenContext`. Прежние имена MAY работать через `Game.__getattr__`. Поведение, вид и протокол
MUST NOT меняться.

#### Scenario: Кадр экрана

- **WHEN** `Game.frame` передаёт кадр таблице экранов
- **THEN** `ScreenRouter.screen_frame` делает те же вызовы и возвращает тот же результат

#### Scenario: Подготовка экрана

- **WHEN** таблица зовёт `prep_lobby`/`prep_settings`/`prep_join`
- **THEN** вызов уходит в `ScreenRouter` через `Game.__getattr__`
