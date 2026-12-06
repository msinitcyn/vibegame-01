# Spec Delta

## ADDED Requirements

### Requirement: Отрисовка партии — `PlayUI`

Кадр партии SHALL рисовать объект `PlayUI`, получающий `ScreenContext`; `ScreensMixin` MAY
оставаться тонкой точкой входа `Game`. Внешний вид, порядок слоёв, `ui.hit` и содержимое кадра
MUST NOT меняться: хеши `tests/data/ui_frames.json` SHALL совпадать.

#### Scenario: Кадр партии

- **WHEN** игра рисует HUD, магазины, паузу, предпросмотр, поле или выбор на поле
- **THEN** `PlayUI` выполняет те же вызовы в том же порядке, а хеш кадра совпадает с эталоном

#### Scenario: Точки входа экранов

- **WHEN** `Game` или `ScreenContext` зовёт `draw`, `draw_hud`, `draw_play_field`, `ensure_layout`
  или другой прежний метод
- **THEN** вызов уходит в `PlayUI` и возвращает тот же результат

#### Scenario: Патчи тестов

- **WHEN** тест подменяет `draw_icon` или другой символ отрисовки
- **THEN** он патчит `duel.ui.play`, где символ теперь используется
