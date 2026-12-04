# B3b. `PlayView` — очередь ввода, отсчёт и показ партии — **сделано**

> Создано после B3 (2026-12-04). `B3` вынес текущий экран в `ScreenStack`; карта владения — в
> `openspec/changes/archive/2026-12-03-app-session/design.md`. Это следующий шаг `A5b`: состояние
> кадра партии — отдельно от `Game`, но без переписывания экранов (это будет `B3c`).

**Зависит от:** B3. **Изменение OpenSpec:** `play-view`. **Спека:** `client`.

## Зачем

Даже после `Session`, `App`, `NetSession` и `ScreenStack` на `Game` остаются поля кадра партии:
`pending` (44 обращения), `countdown`, `time_acc`, `popups`, `win_time`, `go_flash`, `pick_field`,
`death_seen`. Их пишут ввод, лобби, меню и повтор; они не принадлежат ни партии (`Session`), ни окну
(`App`), ни сети. Это `B3b`.

## Шаги

1. `duel/play_view.py`: `PlayView` — `pending`, `countdown`, `time_acc`, `popups`, `win_time`,
   `go_flash`, `pick_field`, `death_seen`; `play_view_property`.
2. `Game` создаёт `self.play_view`; старые имена — свойства-адаптеры. `restart`/`start`/`count_down`/
   `start_replay`/`replay_frame`/`replay_key`/`close_replay` продолжают писать эти имена.
3. `death_clock`/`death_shown` перестают лазить в `self.__dict__` за `death_seen` — читают поле.
4. Тесты: адаптеры (все поля), отсчёт, `pending` после такта, повтор (пауза/скорость), `death_seen`.
5. `PROTO`, снимок, правила и экраны не меняются.

**Готово:** поля кадра — в `PlayView`; `Game` — адаптеры; отпечаток и полный прогон зелёные;
`Game` уменьшился; `B3c` (экраны с контекстом) — следующим шагом.

**Не делать:** не переносить сюда `Session`, сеть, настройки, `screen_stack`; не менять поведение
паузы, отсчёта, повтора и попапов.

**Итог B3b (2026-12-04):** `duel/play_view.py` (`PlayView`, `play_view_property`) — 8 полей кадра;
`Game` создаёт `self.play_view`, старые имена — свойства-адаптеры; `restart`/`start`/`count_down`/
повтор не переписывались; `death_clock`/`death_shown` читают `death_seen` без `Game.__dict__`.
Тесты `tests/test_play_view.py` (4). Метрики: `duel/` +43 (`play_view.py` 33, `game.py` 820→830);
тесты +4; полный прогон — 1215 passed, 2 skipped, 404.87 с; `PROTO` не менялся.

## B3c (следующий)

Экраны получают узкий контекст (`session`, `app`, `net_session`, `play_view`) вместо всего `Game`;
`Game` становится фасадом. Это самый большой и рискованный остаток A5 — делать по одному экрану, с
зелёным прогоном после каждого.
