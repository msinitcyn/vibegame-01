# A5b. Остаток A5: `App`, `NetSession`, `ScreenStack`

> Создано после A5 (2026-12-03), B1 сделан 2026-12-04. A5 вынес партию в `Session` и убрал чтение layout прошлого кадра;
> карта владения — в `openspec/changes/archive/2026-12-03-app-session/design.md`, полная карта полей —
> `.venv/bin/python tools/attr_map.py`.
>
> Это **план разбиения**, а не один шаг: каждая часть ниже — отдельное изменение OpenSpec и отдельный
> зелёный прогон. Не делать все три в одном шаге.

**Зависит от:** A5 (сделано). **Спека:** `client`.

## Что уже есть после A5 и B1

- `duel/session.py`: `Session` владеет `match`, `snap`, `paused`, `replay` (+ скорость и запись);
  `Game.match`/`snap`/`paused`/`replay`/… — свойства-адаптеры, `Game.update` идёт через
  `Session.step`, `Game.refresh_snap` — через `Session.refresh`.
- `Game.frame()` строит `layout` до обработки событий; `item_at`/`status_at`/`pick_field_click`
  читают `ensure_layout()`.
- `duel/app.py`: `App` владеет настройками, звуком, окном и режимом экрана, часами, шрифтами и
  циклами `run`/`run_web`; `Game.settings`/`screen`/`audio`/`fullscreen`/`clock`/`font*` — адаптеры.
- `duel/net_session.py`: `NetSession` владеет соединением, местом, комнатой, фазой, местами,
  паузами, лобби, поиском, вызовами, своим сервером и возвратом после обрыва; `Game.net`/`net_seats`/
  `lobby_*`/… — адаптеры.
- `duel/play_view.py`: `PlayView` владеет очередью команд, отсчётом, попапами, показом победителя,
  «В бой!», карточкой героя и часами гибели; `Game` — адаптеры.
- Осталось на `Game`: диагностика связи (`net_log`, `net_stats`, …), чат лобби, экраны и их
  состояние, ввод (`pads`/`held`).

## B1. `App` — окно, цикл, звук, настройки, шрифты — **сделано**

**Изменение OpenSpec:** `app-window`. **Риск:** средний (цикл, F11, браузер).

**Зачем:** `Game` держит `screen`, `fullscreen`, `clock`, `audio`, `settings`, `font`,
`measure_font`, `small`, `tiny`, `tiny_text`, `big` и сам крутит `frame()`. Это не партия и не экран:
окно и звук должны пережить смену партии и не знать о её полях.

**Шаги:**

1. `duel/app.py`: `App` — `screen`, `fullscreen`, `clock`, `audio`, `settings`, `font*`, `measure_font`;
   методы `set_mode`/`toggle_fullscreen`/`sdl_window`/`software_mode` и `run(frame)` (цикл — тонкая
   обёртка, поведение прежнее).
2. `Game.__init__` создаёт `self.app = App(...)`; `Game.screen`, `settings`, `audio`, `clock`, `font*` —
   адаптеры (как `session_property`, но `app_property`).
3. `Game.run()`/`run_web()` делегируют `self.app.run(self.frame)`; `main.py` и `web/main.py` не
   меняются.
4. Тесты: адаптеры, `App` без окна не падает на dummy-драйвере, F11-путь — как раньше.

**Готово:** окно/звук/шрифты/часы только в `App`; `Game` — фасад; `main.py`, `web/main.py`, тесты без
изменений; отпечаток и полный прогон зелёные; `PROTO` не менялся.

**Не делать:** не переносить сюда `Session`, сеть, экраны, `pads`/`held` (это ввод, B3).

**Итог B1 (2026-12-04):** `duel/app.py` (`App`, `app_property`): настройки, звук, окно/полный экран,
часы, шрифты, `run`/`run_web`; `Game` создаёт `self.app`, 11 свойств-адаптеров, циклы идут через `App`,
закрытие сети/сервера осталось в `Game`. `Game.toggle_fullscreen`/`main_loop` удалены, `InputMixin`
зовёт `self.app.toggle_fullscreen()`. Тесты: `tests/test_app.py` (5), в `tests/test_controls.py`
патчится `game.app` — поведение F11 то же. Метрики: `game.py` 892 → 795, `app.py` 163, `duel/` +87;
тесты +7; полный прогон — 1199 passed, 2 skipped, 402.68 с; отпечаток зелёный, `PROTO` не менялся. Изменение `app-window` заархивировано в `openspec/changes/archive/2026-12-04-app-window/`. После ручной проверки исправлены F11 из оконного режима (окно пересоздаётся через `set_mode`; пользователь подтвердил) и старые повторы с драфтом героев — `b1-fixes` и `f11-window-scale`. Осталось короткое промаргивание при F11 из окна — низкий приоритет, отдельная задача.

## B2. `NetSession` — сеть и лобби — **сделано**

**Изменение OpenSpec:** `net-session`. **Риск:** высокий (`NetClientMixin` пишет 53 поля,
`LobbyMixin` — 51).

**Зачем:** `net`, `me`, `warmup`, `net_*`, `lobby_*`, `finder`, `incoming`/`outgoing`, `seeking`,
`host_server`, `join_*`, `reconnect_*` пишутся из `Game`, `LobbyMixin`, `NetClientMixin` и
`AwayMixin`. Это второй по величине клубок после партии.

**Шаги:**

1. `duel/net_session.py`: `NetSession` — соединение, место (`me`), комната, фаза, места, паузы,
   лобби-список, поиск, вызовы; `attach`/`reset`/`close` без pygame.
2. `Game.net_session`; старые поля — адаптеры; `enter_net`/`leave_net`/`lobby_frame`/`net_frame`
   переводятся по одному, с быстрыми тестами после каждого.
3. Контрактные тесты: сообщение `state`/`seats`/`pause`/`end` кладёт данные в `NetSession`, а
   `Game.net_seats` их видит; выход из сети сбрасывает сессию.
4. `PROTO` и формат сообщений не меняются.

**Готово:** сеть и лобби — в одном объекте; `Game` — адаптеры; сетевые тесты, отпечаток и полный
прогон зелёные; `PROTO` не менялся.

**Не делать:** не менять протокол и комнату (`duel/room.py` — отдельный A9).

**Итог B2 (2026-12-04):** `duel/net_session.py` (`NetSession`, `net_property`) — 47 полей сети и
лобби в одном объекте; `Game` создаёт `self.net_session`, старые имена — свойства-адаптеры;
`enter_net`/`leave_net`/`lobby_frame`/`on_state` не переписывались и пишут в сессию. Диагностика
связи, чат лобби, аккаунты и админка оставлены на `Game` (отдельный шаг вместе с B3). Тесты:
`tests/test_net_session.py` (6) — значения по умолчанию, все 47 адаптеров, вход, `state` и `lobby`
сообщения, выход. Метрики: `duel/` +90 (`net_session.py` 76, `game.py` 795→809); тесты +6; полный
прогон — 1207 passed, 2 skipped, 398.58 с; `PROTO` не менялся.

## B3. `ScreenStack` — роутер экранов — **сделано (часть 1: владелец экрана)**

**Изменение OpenSpec:** `screen-stack`. **Риск:** высокий (UI-регрессии).

**Зачем:** `state` — строка, которую пишут 9 классов; `SCREENS` в `screen_table.py` уже таблица, но
переходы и `self.hits` размазаны по `InputMixin`/`MenusMixin`/`LobbyMixin`. Экраны читают весь
`Game` и не получают `Session`/`App`.

**Шаги:**

1. `duel/client/screen_stack.py` (или `duel/screen_stack.py`): `ScreenStack` — текущий экран,
   `push`/`pop`/`replace`, `draw`, `key`, `pad`, `prep`; `Game.state` — свойство-адаптер.
2. Перевести `SCREENS`/`screen_frame`/`on_key`/`pad_keys` на стек; экран получает контекст
   (`session`, `app`, `net_session`) вместо всего `Game` — начать с одного-двух экранов.
3. Перенести `pending`/`countdown`/`time_acc` в цикл (`App`/`MatchRunner`), а `popups`/`win_time`/
   `go_flash`/`pick_field`/`death_seen` — в экран партии.
4. Тесты: переходы экранов, Esc-пауза, повтор, выбор героя; скриншотного golden-теста нет — сверить
   hit-зоны и порядок отрисовки.

**Готово:** новый экран — это объект/запись, а не набор `if self.state == …`; `state` — адаптер;
экраны не читают `Game` целиком; отпечаток и полный прогон зелёные.

**Не делать:** не менять вид экранов, меню и клавиши; не трогать сеть и правила.

**Итог B3 (часть 1, 2026-12-04):** `duel/screen_stack.py` (`ScreenStack`): имя текущего экрана,
история и запись `Screen`; `replace` — прежнее поведение `state = …`, `push`/`pop`/`reset` — API для
следующих шагов. `Game` создаёт `self.screen_stack` до `state = "menu"`; `Game.state` — свойство-
адаптер; `screen_frame`/`on_key`/`pad_keys` читают `current()`. Экраны не переписывались. Тесты:
`tests/test_screen_stack.py` (4). Метрики: `duel/` +64 (`screen_stack.py` 53, `game.py` 809→820);
тесты +4; полный прогон — 1211 passed, 2 skipped, 399.65 с.

**Осталось:**
- `B3c` — экраны получают контекст (`session`, `app`, `net_session`, `play_view`) вместо всего `Game`;
  части 1–3 (`crash_ask`, `lang_pick`, `update`, состояние настроек/клавиш) **сделаны**, остальные
  группы — `docs/arch-tasks/B3c.md`; делать по одному-два экрана.

## Порядок

1. **B1 `App`** — фундамент для цикла; после него `Game.run` — фасад.
2. **B2 `NetSession`** — убирает самые «горячие» записи после партии.
3. **B3 `ScreenStack`** — владелец экрана (сделано).
4. **B3b `PlayView`** — очередь ввода, отсчёт и показ партии (`B3b.md`) — сделано.
5. **B3c контекст экранов** — экраны не читают `Game` целиком; `Game` — тонкий фасад.

После B3c `Game` — тонкий фасад, как в цели A5. До этого каждый шаг заканчивается refinement и
зелёным полным прогоном.
