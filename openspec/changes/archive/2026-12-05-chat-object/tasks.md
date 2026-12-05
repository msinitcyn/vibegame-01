# Tasks

## 1. `Chat` — объект вместо миксина

- [x] 1.1 `duel/client_chat.py`: `ChatContext` с явными зависимостями (объекты + колбэки для изменяемых значений) и `class Chat` с конструктором `(ctx)`; состояние `typing/text/swallow/lines/console/console_scroll/history/history_i/show_netstats` — поля объекта; методы `key_code/hint_keys/reset/shown/menu_key/key/wheel/send/typed/command/system/received/draw/line_images/draw_console/draw_netstats/draw_bubbles/can_chat/can_console/local_test/has_bots/test_*/console_*/settings_applied/console_scroll_by`
- [x] 1.2 `Game` держит `chat`, не наследует `ChatMixin`; `chat.reset()` в `__init__`, поля `console_hist*`/`show_netstats` убраны; `start` зовёт `chat.system`/`chat.hint_keys`
- [x] 1.3 Перевести точки вызова: `client_input` (три входа консоли на клавиатуре/тексте), `game.on_event` (колесо), `screen_table` (рисование консоли), `screens`/`screens_net` (чат), `client_net` (приём/сброс), `client_lobby` (разминка)
- [x] 1.4 Проверить `grep -c "ChatMixin" duel/game.py` = 0 и что `chat_typing`/`chat_text`/`chat_lines`/`console_hist`/`show_netstats` не остались в `Game.__dict__`

## 2. Тесты и сторож

- [x] 2.1 Перевести `tests/test_chat.py`, `test_testcmd.py`, `test_range_overlay.py`, `test_net_menu.py`, `test_net_pause.py`, `test_compat.py`, `test_replay.py` на `game.chat.*`; сценарии не переписывать
- [x] 2.2 Расширить `tests/test_client_objects.py`: нет `ChatMixin` в MRO, `game.chat` — экземпляр, его состояние не в `Game.__dict__`
- [x] 2.3 Проверить три входа консоли: партия (`test_testcmd`), меню (`test_range_overlay`), колесо (`test_testcmd`); чат лобби не задет

## 3. Проверки

- [x] 3.1 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 3.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный; `PROTO` не менялся

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: план — доска (раздел 6) и метрики (раздел 3), Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2d, следующий шаг A11-2e; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate chat-object --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `chat-object` после одобрения пользователя (пункт `отчёт` → коммит).
