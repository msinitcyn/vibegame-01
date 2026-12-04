# Proposal

## Why

`duel/entities.py` вырос до 1290 строк и 23 классов: маг, двойник, мобы, снаряды, призывы, зоны и
подбираемые предметы лежат в одном файле. После A2 инвентарь уже вынесен из `Player`, поэтому
оставшиеся классы можно разложить по смыслу без изменения правил. Это уменьшит конфликты при
параллельной работе и сделает файлы читаемыми (сейчас единственный файл — самый большой в `duel/`).

## What Changes

- `duel/entities.py` заменяется пакетом `duel/entities/`: `units.py` (`Unit`, `Player`, `Clone`),
  `mobs.py` (`Mob`, `MobShot`), `projectiles.py` (`Bullet`, `Beam`, `_Point`, `make_bullets`),
  `summons.py` (`Summon`, `Sentry`, `Guardian`), `zones.py` (`Zone`, `PullZone`, `FireRing`,
  `IceTrail`, `WaterPuddle`, `AcidRain`, `TreeWall`, `Wall`), `pickups.py` (`Artifact`, `AmmoPack`,
  `Money`, `Shop`) и `common.py` (полевые хелперы `zone_at`, `in_arena`, `push_out_of_arena`,
  `dist_to_segment`).
- `duel/entities/__init__.py` реэкспортирует все прежние публичные имена, поэтому `from duel.entities
  import Player` и импорты в `duel/`, `tests/`, `tools/` не меняются.
- Код классов переносится без правок; общие счётчики id не вводятся (id по-прежнему назначает матч).
- Новый `tests/test_entities_package.py`: все 23 имени и хелперы доступны из `duel.entities`, модули
  импортируются без циклов, файлы пакета меньше 500 строк, браузерная сборка копирует пакет.

## Capabilities

### New Capabilities

Нет: поведение и публичный контракт не меняются.

### Modified Capabilities

- `match`: добавляется требование, что объекты поля живут в пакете `duel/entities/`, а старые импорты
  и правила партии остаются прежними. Поведение партии, снимок и `PROTO` MUST NOT меняться.

## Impact

- `duel/entities.py` → пакет `duel/entities/`; остальные модули `duel/`, `tests/` и `tools/` не
  переписываются — их импорты продолжают работать через реэкспорт.
- `tools/build_web.py` копирует `duel/` рекурсивно, поэтому пакет попадает в браузерную сборку без
  правок; это закрепляется тестом.
- Эталон отпечатка правил и старые повторы не пересохраняются; `PROTO` не меняется.
