# Tasks

## 1. Манифест

- [x] 1.1 Снять пиксельные хеши и для каждого id выбрать источник: вариант сырья или `manual`
- [x] 1.2 Скопировать 9 иконок без сырья в `art/generated/icons/manual/`, не удаляя оригиналы
- [x] 1.3 Записать `assets/icons/manifest.json` (id, file, size, source, variant, hash), отсортированный по id
- [x] 1.4 Проверить, что каждая запись даёт текущие пиксели и source воспроизводит их

## 2. Инструмент

- [x] 2.1 `tools/assets.py validate`: схема, покрытие `ITEMS`, 32×32, альфа, хеш, source, предупреждения о лишних PNG
- [x] 2.2 `tools/assets.py build`: запись только при отличии, запрет перезаписи без `--force`, `--out`/`--check`, без удалений
- [x] 2.3 `assets/icons/README.md` и `RUNBOOK.md`: манифест, прямые правки, `validate`/`build`

## 3. Тесты

- [x] 3.1 `tests/test_assets_manifest.py`: покрытие, размер, альфа, хеш, source
- [x] 3.2 Тест сборки в `tmp_path`: все 111 PNG попиксельно совпадают, лишних нет
- [x] 3.3 Негативные тесты `validate`: пропавший файл, битый размер/альфа, расхождение хеша и источника

## 4. Проверки шага

- [x] 4.1 `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 4.2 Быстрые тесты: `tests/test_assets_manifest.py`, `tests/test_artifact_actions.py`, отпечаток правил
- [x] 4.3 `openspec validate asset-manifest --strict` — зелёный
- [x] 4.4 Полный `pytest -q` в фоне — зелёный

## 5. Документация и архив

- [x] 5.1 `docs/architecture-plan.md`: доска A7, метрики, refinement
- [x] 5.2 Заархивировать `asset-manifest`, проверить `openspec validate --specs --strict`
- [x] 5.3 Проверить, что существующие PNG и `duel/` не менялись (`git status`), отчитаться

## Workflow follow-up

- Коммит и пуш — только по просьбе пользователя.
- Старые реплеи, `PROTO`, правила и баланс не меняются.
