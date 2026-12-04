# Tasks

## 1. Пакет entities

- [x] 1.1 `duel/entities/common.py`: `zone_at`, `in_arena`, `push_out_of_arena`, `dist_to_segment`; проверка — `import duel.entities.common`
- [x] 1.2 `duel/entities/projectiles.py` (`Bullet`, `Beam`, `_Point`, `make_bullets`) и `duel/entities/mobs.py` (`Mob`, `MobShot`); проверка — импорт модулей без ошибок
- [x] 1.3 `duel/entities/pickups.py` (`Artifact`, `AmmoPack`, `Money`, `Shop`) и `duel/entities/summons.py` (`Summon`, `Sentry`, `Guardian`); проверка — импорт модулей без ошибок
- [x] 1.4 `duel/entities/zones.py` (`Zone`, `PullZone`, `FireRing`, `IceTrail`, `WaterPuddle`, `AcidRain`, `TreeWall`, `Wall`); проверка — импорт модуля без ошибок
- [x] 1.5 `duel/entities/units.py` (`Unit`, `Player`, `Clone`) и `duel/entities/__init__.py` с реэкспортом; старый `duel/entities.py` удалён; проверка — `from duel.entities import Player` возвращает `duel.entities.units.Player`

## 2. Тесты

- [x] 2.1 `tests/test_entities_package.py`: 23 имени и 5 хелперов, тождество реэкспорта, файлы < 500 строк, импорт без циклов, копирование в браузерную сборку; проверка — `.venv/bin/python -m pytest -q tests/test_entities_package.py`
- [x] 2.2 Прогнать тесты, импортирующие `duel.entities` (`test_snapshot`, `test_mobs`, `test_beam`, `test_guardians`, `test_items`, `test_web`); проверка — зелёный прогон

## 3. Проверки

- [x] 3.1 `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток правил без пересохранения: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный
- [x] 3.3 Полный `.venv/bin/python -m pytest -q` — зелёный

## 4. Документация и OpenSpec

- [x] 4.1 `docs/architecture-plan.md`: статус A8, метрики, refinement A8; `docs/arch-tasks/A8.md` — факт и отклонения
- [x] 4.2 `openspec validate entities-package --strict` и `openspec validate --specs --strict` — чисто

## Workflow follow-up

- Заархивировать изменение `entities-package` после проверок и обновить доску.
