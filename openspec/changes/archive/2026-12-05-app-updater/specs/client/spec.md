# Spec Delta

## ADDED Requirements

### Requirement: Обновление в App

Проверка и установка обновления SHALL принадлежать `App`: `Updater` создаётся в `App.__init__`,
кадр установки — `App.update_frame`. Экран обновления и состояния `checking`/`available`/
`downloading`/`ready`/`error` MUST NOT меняться; `Game.updater` MAY оставаться адаптером для меню и
тестов.

#### Scenario: Проверка обновления

- **WHEN** игра запускается или игрок нажимает «Проверить обновления»
- **THEN** проверка идёт через `app.updater`, а меню показывает версию и итог как раньше

#### Scenario: Установка

- **WHEN** обновление скачано и проверено
- **THEN** `App.update_frame` ставит его, перезапускает игру на Linux или выходит на Windows как
  прежде
