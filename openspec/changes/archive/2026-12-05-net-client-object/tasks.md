# Tasks

## 1. `NetClient` — объект вместо миксина

- [x] 1.1 `duel/client_net.py`: `NetContext` с явными зависимостями и `class NetClient` с конструктором `(ctx)`; состояние `ping/arrivals/stats/ping_next/captains/mode/heard/log/log_next/log_t0/lost_why/lost_at/page_hidden/frame_at/next_try/reconnect_tries/reconnecting/pick_focus/_pick_ctl/_pool_sent/playback` — поля объекта; методы `frame/send_commands/pending/command_message/on_message/on_state/stats_reset/my_stats/journal/journal_tick/send_report/show_playback/try_reconnect/watching/pick_control/pick_send/pick_side/sync_pool/pick_switch/ready/send_ready/enter/leave_room/leave`
- [x] 1.2 `Game` держит `net_client`, не наследует `NetClientMixin`; тонкие делегаты точек входа и свойства `watching/net_mode/net_captains/net_stats`; `ChatContext` и `Away` продолжают работать через них
- [x] 1.3 Проверить `grep -c "NetClientMixin" duel/game.py` = 0 и что `net_ping/net_arrivals/net_stats/net_mode/net_captains/net_log/reconnecting/playback` не в `Game.__dict__`

## 2. Сторож и тесты

- [x] 2.1 Расширить `tests/test_client_objects.py`: нет `NetClientMixin` в MRO, `game.net_client` — экземпляр, его состояние не в `Game.__dict__`, точки входа-делегаты ведут в объект
- [x] 2.2 Прогнать сетевые тесты (`test_network`, `test_net_session`, `test_net_menu`, `test_team_net`, `test_net_pause`) и чат (`test_chat`) — без переписывания сценариев
- [x] 2.3 Проверить, что `LobbyMixin` не тронут (`git diff --stat`), `PROTO`/`duel/net.py` не менялись

## 3. Проверки

- [x] 3.1 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 3.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: план — доска (раздел 6) и метрики (раздел 3), Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2e, часть 1, следующий шаг — часть 2 (`LobbyMixin`); `docs/queue/README.md`: статусы
- [x] 4.3 `openspec validate net-client-object --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `net-client-object` после одобрения пользователя (пункт `отчёт` → коммит).
