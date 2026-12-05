# Tasks

## 1. `Input` — объект вместо миксина

- [x] 1.1 `duel/client_input.py`: `InputContext` с живым доступом к состоянию `Game` и `class Input` с конструктором `(ctx)`; клавиатура/мышь/геймпады/прицел/пауза/ходьба/покупки перенесены; константы `PAUSE_ROWS`/`NET_PAUSE_ROWS`/`WALK_ARRIVE`/`_DIRS` — на объекте
- [x] 1.2 `Game` держит `input`, не наследует `InputMixin`; создание после `menus`/`apply_keys`; `WALK_ARRIVE`/`PAUSE_ROWS`/`NET_PAUSE_ROWS` на `Game`
- [x] 1.3 Делегаты точек входа работают; `Game.on_event`, экраны, `NetClient`/`Lobby`/`Chat`, геймпады и `monkeypatch` тестов не переписаны

## 2. Сторож и тесты

- [x] 2.1 `tests/test_client_objects.py`: нет `InputMixin` в MRO, `game.input` — экземпляр, в его полях нет `Game`, `WALK_ARRIVE` совпадает
- [x] 2.2 Прогнать тесты ввода/мыши/геймпада/паузы/прицела/ходьбы/покупок и сетевого выбора
- [x] 2.3 `PROTO`/`duel/net.py`/правила/баланс не менялись

## 3. Проверки

- [x] 3.1 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный
- [x] 3.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный
- [x] 3.4 `tools/build_web.py` — сборка проходит; браузерная проверка — за пользователем

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: доска (раздел 6) и метрики (раздел 3), Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2g, следующий шаг — закрытие A11; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate input-object --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `input-object` после одобрения пользователя (пункт `отчёт` → коммит).
