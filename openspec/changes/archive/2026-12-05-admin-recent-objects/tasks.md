# Tasks

## 1. `Admin` — объект вместо миксина

- [x] 1.1 `duel/client_admin.py`: `class Admin` с конструктором `(net_session, app, ui, screen_stack, away, account_admin, notify, sync_menu)`; состояние `list/index/back/uploading/notice` — поля объекта; методы `open/build/message/log/row/upload/delete/click/key/draw`; проверить `python -c "from duel.client_admin import Admin"`
- [x] 1.2 `Game` держит `admin`, не наследует `AdminMixin`; удалить `admin_*` из `Game.__init__`; тонкие делегаты `draw_admin`/`admin_key` для таблицы экранов; перевести `client_menus`, `client_lobby`, `screens_net`, `ScreenContext`; проверить `grep -c "AdminMixin" duel/game.py` = 0
- [x] 1.3 Перевести `tests/test_admin_ui.py` на `game.admin.*`; проверить его

## 2. `Recent` — объект вместо миксина

- [x] 2.1 `duel/client_recent.py`: `class Recent` с конструктором `(net_session, screen_stack, session, start_replay, notify, server_can, account_user, player_name, context)`; состояние `list/index/mine/loading/parts` — поля объекта; методы `open/rows/message/watch/key/wheel/click/draw/players`; проверить `python -c "from duel.client_recent import Recent"`
- [x] 2.2 `screen_recent.rows` → чистый `rows_for(items, mine, names)`; `Recent.rows` использует его; проверить `tests/test_mouse_ui.py`/`tests/test_recent_games.py`
- [x] 2.3 `Game` держит `recent`, не наследует `RecentMixin`; тонкие делегаты `draw_recent`/`recent_key`; `on_event`, `client_lobby`, `ScreenContext` (свойства `recent_*`, `recent_watch`, `open_recent`) — через объект; проверить `grep -c "RecentMixin" duel/game.py` = 0
- [x] 2.4 Перевести `tests/test_recent_games.py` на `game.recent.*`; проверить его

## 3. Сторож и проверки

- [x] 3.1 Расширить `tests/test_client_objects.py`: нет `AdminMixin`/`RecentMixin` в MRO, `game.admin`/`game.recent` — экземпляры, их состояние не в `Game.__dict__`, `ScreenContext` отдаёт объекты
- [x] 3.2 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 3.4 Полный прогон `.venv/bin/python -m pytest -q` — зелёный; `PROTO` не менялся

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: доска (A11-2b), метрики, Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2b, следующий шаг A11-2c; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate admin-recent-objects --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `admin-recent-objects` после одобрения пользователя (пункт `отчёт` → коммит).
