## Why

A11-1 убрал адаптеры состояния, но `Game` остаётся с 12 миксинами: у каждого состояния по-прежнему
два адреса (поле объекта и `self`, унаследованный миксином), а зависимости между миксинами невидимы —
они зовут друг друга через `self`. `AwayMixin` (`client_away.py`, 140 строк) и `SeatsMixin`
(`client_seats.py`, 225 строк) — листья: их состояние не делят другие миксины, поэтому с них
начинается A11-2. Перенос в объекты убирает их из MRO `Game` и делает зависимости явными.

## What Changes

- `AwayMixin` → класс `Away` с явными зависимостями: `net_session`, `app`, `ui`, `screen_stack` и
  пять действий экранов (`net_frame`, `leave_net`, `lobby_frame`, `poll_connecting`,
  `answer_challenge`). `Game` держит `game.away` и пересылает кадр/уведомления в него; `pygame.display.flip`
  подменяется на `game.away.show_frame`.
- `SeatsMixin` → класс `Seats`: состояние мест (`mode`, `who`, `open`, `opt`, `focus`, `captain`,
  `who_2v2`) живёт в объекте, а не в `Game.__dict__`. Зависимости — `pads`, `bot_level()`, `ui`,
  `app` и колбэк «места сменились» (сброс выбора героев). `Game` держит `game.seat_ctl`.
- Экраны и ввод зовут методы через объект (`self.seat_ctl.pick_side(...)`, `self.away.connected()`);
  `ScreenContext` отдаёт `away` и `seat_ctl`, но больше не пересылает их методы по одному.
- Тесты переводятся на `game.seat_ctl.*` / `game.away.*`; новый сторож проверяет, что миксинов
  `SeatsMixin`/`AwayMixin` в MRO нет, а объекты — экземпляры классов.
- Поведение, вид, снимок, команды, повторы, `PROTO` и баланс MUST NOT меняться.

**BREAKING (внутри кода):** `game.seat_mode`, `game.seat_who`, `game.connected()`, `game.disconnect()`
и другие методы этих двух миксинов больше не живут на `Game`; путь — `game.seat_ctl.*` / `game.away.*`.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Места и уход в меню — объекты»: состояние списков «кто играет» и
  уведомлений поверх меню принадлежит объектам `Seats`/`Away`, а `Game` только пересылает события;
  поведение экранов и сети не меняется.

## Impact

- Код: `duel/client_seats.py`, `duel/client_away.py`, `duel/game.py`, `duel/screen_context.py`,
  `duel/client_input.py`, `duel/client_menus.py`, `duel/client_chat.py`, `duel/client_lobby.py`,
  `duel/client_admin.py`, `duel/screen_table.py`, `duel/screens_menus.py`.
- Тесты: `tests/test_team.py`, `tests/test_aiming.py`, `tests/test_movie.py`, `tests/test_accounts.py`,
  `tests/test_net_menu.py`; новый `tests/test_client_objects.py`.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md`, `docs/queue/README.md`.
- Не затрагивается: правила, баланс, `PROTO`, формат снимка/команд/реплеев, сервер, лаборатория.
