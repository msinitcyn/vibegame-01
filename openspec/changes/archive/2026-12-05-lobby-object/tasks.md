# Tasks

## 1. `Lobby` — объект вместо миксина

- [x] 1.1 `duel/client_lobby.py`: `LobbyContext` с явными зависимостями и `class Lobby` с конструктором `(ctx)`; состояние `lobby_chat/lobby_typing/lobby_text/lobby_swallow/entry_name/entry_row/acc_name/acc_password/acc_row/acc_error/acc_register/server_db/server_info/warm_acc/warm_bot/connecting/account_user/account_admin` — поля объекта; методы `join_key/lobby_frame/start_warmup/…` перенесены
- [x] 1.2 `Game` держит `lobby`, не наследует `LobbyMixin`; делегаты точек входа и свойства `_lobby_field` для состояния; `held` — стабильный set для контекстов
- [x] 1.3 Колбэки `LobbyContext` с поздним связыванием: `monkeypatch.setattr(game, "open_lobby"/"stop_own_server"/…)` работает

## 2. Сторож и тесты

- [x] 2.1 `tests/test_client_objects.py`: нет `LobbyMixin` в MRO, `game.lobby` — экземпляр, его состояние не в `Game.__dict__`, `held` сохраняет идентичность для `lobby`/`chat`/`net_client`
- [x] 2.2 Сетевые/лобби/аккаунтные тесты (`test_net_menu`, `test_accounts`, `test_web`, `test_compat`, `test_crash_reports`, `test_recent_games`, `test_net_session`) зелёные без переписывания сценариев
- [x] 2.3 `LobbyMixin`/`duel/server/lobby.py`/`PROTO` не менялись этим шагом

## 3. Проверки

- [x] 3.1 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный на текущем эталоне (`staff-charges` его пересохранил)
- [x] 3.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: план — доска (раздел 6) и метрики (раздел 3), Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2e, часть 2, следующий шаг A11-2f; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate lobby-object --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Код изменения уже в `48d6008` (параллельный коммит); после одобрения — коммит документов и архива.
