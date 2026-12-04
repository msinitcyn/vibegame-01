# Spec Delta

## ADDED Requirements

### Requirement: Состояние кадра партии в PlayView

Очередь команд на такт, отсчёт, накопленное время, попапы, показ победителя, «В бой!», выбранная
карточка героя и часы анимации гибели SHALL храниться в одном `PlayView`. `Game` MUST отдавать их
через свойства-адаптеры. Отсчёт, пауза, попапы, повтор и анимация гибели MUST NOT меняться.

#### Scenario: Такт и очередь

- **WHEN** партия делает такт
- **THEN** `pending` на следующий такт и `time_acc` живут в `PlayView`, а `game.pending` их видит

#### Scenario: Повтор и попапы

- **WHEN** игрок открывает повтор, ставит паузу или начинает новую партию
- **THEN** `popups`, `win_time`, `countdown` и `pending` сбрасываются в `PlayView`, как раньше

#### Scenario: Гибель

- **WHEN** маг погибает
- **THEN** часы анимации гибели ведутся в `PlayView.death_seen`, а `death_clock`/`death_shown`
  читают их без `Game.__dict__`
