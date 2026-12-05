## Why

A11-2a вынесла `Seats`/`Away` из MRO `Game`; следующими листьями A11-2 идут `AdminMixin`
(`client_admin.py`, 178 строк) и `RecentMixin` (`client_recent.py`, 91 строка). Их состояние до сих
пор лежит в `Game` (`admin_list`, `admin_index`, `admin_back`, `admin_uploading`, `admin_notice`;
`recent_list`, `recent_index`, `recent_mine`, `recent_loading`, `recent_parts`), а зависимости
(лобби, уведомления, меню, повтор) видны только через `self`. Это второй шаг того же разбора:
примеси → объекты с явными зависимостями.

## What Changes

- `AdminMixin` → класс `Admin` (`duel/client_admin.py`): состояние (список сетей, выбранная строка,
  куда вернуться, загрузка, сообщение) — поля объекта; зависимости — `net_session`, `app`, `ui`,
  `screen_stack`, `away`, `account_admin()`, `notify()`, `sync_menu()`.
- `RecentMixin` → класс `Recent` (`duel/client_recent.py`): состояние (список, выбранная строка,
  вкладка «мои», загрузка, куски) — поля объекта; зависимости — `net_session`, `screen_stack`,
  `session`, `start_replay()`, `notify()`, `server_can()`, `account_user()`, `player_name()`,
  `context()`.
- `Game` больше не наследует `AdminMixin`/`RecentMixin`, держит `game.admin`/`game.recent`; для
  таблицы экранов остаются тонкие делегаты `draw_admin`, `admin_key`, `draw_recent`, `recent_key`.
- `ScreenContext` отдаёт `ctx.admin`/`ctx.recent`; свойства `recent_list`/`recent_index`/`recent_mine`/
  `recent_loading` и `recent_watch` делегируют объекту `Recent`, а не `Game`.
- `screen_recent.rows` получает чистый помощник `rows_for(items, mine, names)` — его же использует
  `Recent.rows()`.
- Тесты переведены на `game.admin.*` / `game.recent.*`; сторож объектов расширен.
- Поведение, вид, снимок, команды, повторы, `PROTO` и баланс MUST NOT меняться.

**BREAKING (внутри кода):** `game.admin_list`, `game.recent_index`, `game.recent_rows()`,
`game.admin_build()` и т. п. больше не живут на `Game`; путь — `game.admin.*` / `game.recent.*`.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Админ-меню и «Последние игры» — объекты»: их состояние и
  зависимости принадлежат объектам `Admin`/`Recent`, `Game` только пересылает кадр и клавиши;
  поведение экранов и сети не меняется.

## Impact

- Код: `duel/client_admin.py`, `duel/client_recent.py`, `duel/game.py`, `duel/screen_context.py`,
  `duel/screen_recent.py`, `duel/client_lobby.py`, `duel/client_menus.py`, `duel/screen_table.py`,
  `duel/screens_net.py`.
- Тесты: `tests/test_admin_ui.py`, `tests/test_recent_games.py`, `tests/test_client_objects.py`.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A11.md`, `docs/queue/README.md`.
- Не затрагивается: правила, баланс, `PROTO`, формат снимка/команд/реплеев, сервер, лаборатория.
