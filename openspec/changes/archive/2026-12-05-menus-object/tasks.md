# Tasks

## 1. `Menus` — объект вместо миксина

- [x] 1.1 `duel/client_menus.py`: `MenusContext` с живым доступом к состоянию `Game` и `class Menus` с конструктором `(ctx)`; методы меню/настроек/клавиш/обновления/повторов/справки/языка/локального выбора перенесены; `base_menu`/`land_items`/`LAND_COLS`/`KEY_ROWS` — на объекте
- [x] 1.2 `Game` держит `menus`, не наследует `MenusMixin`; порядок `apply_keys`/`menu` после создания объекта; `KEY_ROWS`/`LAND_COLS` на `Game`
- [x] 1.3 Делегаты всех точек входа и `ScreenContext` работают без правок экранов; `monkeypatch` тестов видит методы

## 2. Сторож и тесты

- [x] 2.1 `tests/test_client_objects.py`: нет `MenusMixin` в MRO, `game.menus` — экземпляр, в его полях нет `Game`
- [x] 2.2 Прогнать меню/настройки/клавиши/повторы/справку/язык/локальный выбор (`test_menu`, `test_settings`, `test_keys_*`, `test_replays`, `test_help`, `test_lang*`, `test_heroes`, `test_pick*`) — без переписывания сценариев
- [x] 2.3 `PROTO`/`duel/net.py`/правила/баланс не менялись

## 3. Проверки

- [x] 3.1 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный
- [x] 3.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: доска (раздел 6) и метрики (раздел 3), Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2f, следующий шаг A11-2g; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate menus-object --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `menus-object` после одобрения пользователя (пункт `отчёт` → коммит).
