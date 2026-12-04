# Spec Delta

## ADDED Requirements

### Requirement: Текущий экран в ScreenStack

Имя текущего экрана клиента SHALL храниться в одном `ScreenStack` вместе с историей и записью
`Screen` из таблицы экранов. `Game.state` MUST оставаться свойством-адаптером, а отрисовка и ввод
экранов MUST брать текущую запись из стека. Вид, переходы и поведение экранов MUST NOT меняться.

#### Scenario: Смена экрана

- **WHEN** игра переходит из меню в настройки
- **THEN** `ScreenStack` хранит имя `settings`, `Game.state` его отдаёт, а `screen_frame` рисует
  настройки

#### Scenario: Партия

- **WHEN** текущий экран — партия (`play`)
- **THEN** `ScreenStack.current()` не возвращает запись таблицы, и кадр рисует `play_frame`, как раньше
