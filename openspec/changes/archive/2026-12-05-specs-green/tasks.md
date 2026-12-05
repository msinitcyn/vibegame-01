# Tasks

## 1. Спека `match` без длинного требования

- [x] 1.1 Сократить MODIFIED-требование «Мобы» и вынести агр/возврат в ADDED-требования, сохранив имена всех семи старых сценариев; проверить `openspec validate specs-green --strict`
- [x] 1.2 Проверить, что описание каждого требования ≤ 500 знаков и старые сценарии не потеряны: `grep -c "#### Scenario"` в дельте и `openspec show match --type spec`

## 2. `cast-time`: сверить и заархивировать

- [x] 2.1 Сверить задачи `cast-time` с кодом: `cast_spec`, `begin_cast`, `update_casts`, `interrupt_cast`, снимок `cast`/`item_cd`, `PROTO` 19+, бот и отрисовка; убедиться, что незакрытых задач нет
- [x] 2.2 Дописать в MODIFIED-дельту `cast-time/specs/artifacts/spec.md` действующую фразу «дебаффы MUST сниматься только временем или очищением»; проверить `openspec validate cast-time --strict`
- [x] 2.3 Архивировать `cast-time` (`openspec archive cast-time -y`) и проверить `openspec validate --specs --strict` = 0

## 3. Сторож спек

- [x] 3.1 Добавить `tests/test_docs.py`: `openspec validate --specs --strict` через `subprocess.run`, `pytest.skip` без CLI; проверить `pytest -q tests/test_docs.py` и отрицательный случай с подменённым кодом возврата

## 4. Документы и проверки

- [x] 4.1 Обновить доску (`A13-1` → `done`), итог A13-1 в `docs/arch-tasks/A13.md` и Refinement A13-1 в `docs/architecture-plan.md`; проверить ссылки на пути
- [x] 4.2 `pyflakes main.py duel tests tools` — чисто; `pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения; `pytest -q -m "not slow"` — зелёный
- [x] 4.3 Полный `pytest -q` в фоне — зелёный; `PROTO` и код игры не менялись (`git diff --stat`)

## Workflow follow-up

- Заархивировать `specs-green` после проверок и ещё раз прогнать `openspec validate --specs --strict`.
- Отчитаться пользователю: что сделано, коды проверок, что осталось по A13-2/A13-3.
