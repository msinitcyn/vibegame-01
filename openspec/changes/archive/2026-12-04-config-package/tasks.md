# Tasks

## 1. Пакет `duel/config/`

- [x] 1.1 Создать `duel/config/field.py` и `duel/config/balance.py`, перенести геометрию поля и всё
  игровое без изменения значений; проверить `python -c "import duel.config.field, duel.config.balance"`
- [x] 1.2 Создать `duel/config/visual.py`, `duel/config/net.py`, `duel/config/paths.py`; в
  `paths.py` пересчитать корень проекта на два уровня глубже; проверить импорт каждого модуля
- [x] 1.3 Создать `duel/config/__init__.py` с реэкспортом и производными `DURATION`/`BAD_EFFECTS`/
  `WEAPON_ITEMS`; удалить только старый `duel/config.py`; проверить
  `python -c "import duel.config, duel.match, duel.game"`

## 2. Тесты пакета

- [x] 2.1 Добавить `tests/test_config_package.py`: все старые публичные имена, точные наборы
  `tuning.knobs()`/`tables()`, значения `ASSETS`; проверить `pytest -q tests/test_config_package.py`
- [x] 2.2 Добавить в тест подмену `SHOT_COOLDOWN` (реальный выстрел `Match`), `CAST_TIME.beam`
  (`cast_spec`) и возврат `restore()`; проверить `pytest -q tests/test_config_package.py tests/test_lab.py`
- [x] 2.3 Добавить в тест копирование `duel/` через `tools.build_web.copy_tree` и наличие
  `duel/config/__init__.py` в копии; проверить `pytest -q tests/test_config_package.py`

## 3. Проверки шага

- [x] 3.1 `pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток правил зелёный без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 3.3 Быстрые затронутые тесты: `pytest -q tests/test_config_package.py tests/test_lab.py tests/test_balance.py tests/test_items.py`
- [x] 3.4 Полный `pytest -q` в фоне — зелёный

## 4. Документация и refinement

- [x] 4.1 Обновить `docs/architecture-plan.md` (доска A6, метрики, refinement) и контекст
  `openspec/config.yaml`; проверить `openspec validate config-package --strict`
- [x] 4.2 `openspec validate --specs --strict` — зелёный

## Workflow follow-up

- Заархивировать изменение `config-package` после проверок.
- Проверить `openspec validate --specs --strict` после архива.
- Сообщить пользователю, что проверить вручную: лабораторию и браузерную сборку (не запускать их здесь).
