# Tasks

## 1. `Seats` — объект вместо миксина

- [x] 1.1 В `duel/client_seats.py`: `class Seats` с конструктором `(pads, bot_level, ui, app, changed)`; состояние `mode`/`who`/`open`/`opt`/`focus`/`captain`/`who_2v2` — поля объекта; методы перенести без изменения логики; проверить `python -c "from duel.client_seats import Seats"`
- [x] 1.2 `Game` держит `seat_ctl`, не наследует `SeatsMixin`; колбэк «места сменились» сбрасывает выбор через `pick_ctl`; проверить `grep -c "SeatsMixin" duel/game.py` = 0 и импорт `Game`
- [x] 1.3 Перевести `client_menus`, `client_input`, `screens_menus`, `screen_context` и тесты на `seat_ctl`; проверить `pytest -q tests/test_team.py tests/test_aiming.py tests/test_screen_context.py`

## 2. `Away` — объект вместо миксина

- [x] 2.1 В `duel/client_away.py`: `class Away` с конструктором `(net_session, app, ui, screen_stack, net_frame, leave_net, lobby_frame, poll_connecting, answer_challenge)`; `away()` → `is_away()`; рисование и порядок вызовов без изменений; проверить `python -c "from duel.client_away import Away"`
- [x] 2.2 `Game` держит `away`, не наследует `AwayMixin`; `pygame.display.flip = game.away.show_frame`; перевести `client_menus`, `client_chat`, `client_lobby`, `client_admin`, `screen_table`, `screen_context`; проверить `grep -c "AwayMixin" duel/game.py` = 0
- [x] 2.3 Перевести тесты на `game.away`; проверить `pytest -q tests/test_accounts.py tests/test_net_menu.py -k "disconnect or menu_while_connected"`

## 3. Сторож и проверки

- [x] 3.1 `tests/test_client_objects.py`: в MRO `Game` нет `SeatsMixin`/`AwayMixin`; `game.seat_ctl`/`game.away` — экземпляры классов; состояние мест не пишется в `Game.__dict__`; у объектов нет поля `game`/`ctx`
- [x] 3.2 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 3.4 Полный прогон `.venv/bin/python -m pytest -q` — зелёный; `PROTO` не менялся

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: доска (A11-2a), метрики, Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2a, следующий шаг A11-2b; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate seats-away-objects --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `seats-away-objects` после одобрения пользователя (пункт `отчёт` → коммит).
