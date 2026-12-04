# Proposal

## Why

После `Session`, `App`, `NetSession` и `ScreenStack` на `Game` осталось состояние кадра партии:
`pending` (44 обращения), `countdown`, `time_acc`, `popups`, `win_time`, `go_flash`, `pick_field`,
`death_seen`. Его пишут ввод, лобби, меню и повтор; оно не принадлежит ни партии, ни окну, ни сети.
Это `B3b` плана `A5b`.

## What Changes

- Новый `duel/play_view.py`: `PlayView` — очередь команд на такт, отсчёт, накопленное время, попапы,
  время показа победителя, «В бой!», выбранная карточка героя и часы анимации гибели.
- `Game` создаёт `self.play_view`; старые имена — свойства-адаптеры.
- `restart`, `start`, `count_down`, `start_replay`, `replay_frame`, `replay_key`, `close_replay`
  продолжают писать те же имена; `death_clock`/`death_shown` читают `death_seen` напрямую, без
  `self.__dict__`.
- Тесты `tests/test_play_view.py`: значения по умолчанию, все адаптеры, сброс при `restart`, отсчёт.
- Поведение, снимок, реплеи и `PROTO` не меняются.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: состояние кадра партии живёт в `PlayView`; `Game` отдаёт его через адаптеры. Вид,
  отсчёт, пауза, попапы и повтор MUST NOT меняться.

## Impact

- Новый файл `duel/play_view.py`; правки `duel/game.py`, `duel/screens.py`, тесты
  `tests/test_play_view.py`.
- `Session`, сеть, экраны и `PROTO` не переписываются.
