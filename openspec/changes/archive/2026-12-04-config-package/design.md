# Design

## Context

Сейчас `duel/config.py` — один модуль на 799 строк. Около 47 модулей делают `from .config import X`,
часть правил читает `config.X` в момент вызова (`duel/items.py: cast_spec`, `duel/heroes.py: stat`).
`duel/tuning.py: apply()` перебирает все загруженные модули `duel.*`, сравнивает атрибут по `is` с
`config.X` и подменяет его; `knobs()`/`tables()` строятся из `vars(config)`. Лаборатория — главный
потребитель этой механики, поэтому разбиение не должно менять ни имён, ни набора ручек.
См. `proposal.md` — Why.

## Goals / Non-Goals

**Goals:**
- Разложить настройки по причинам изменения, не переписывая импорты в остальном коде.
- Сохранить `vars(config)`, `tuning.knobs()`, `tuning.tables()` и поведение `tuning.apply()`/`restore()`.
- Сохранить пути к ресурсам, браузерную сборку и отсутствие циклических импортов.

**Non-Goals:**
- Не вводить `Balance`-объект, конфиг-сервис или чтение настроек из файла.
- Не менять ни одного значения, баланс, правила, снимок, `PROTO` и реплеи.
- Не трогать `openspec/changes/cast-time` и чужие активные изменения.

## Decisions

### Границы пакета

`duel/config/` — пакет, который полностью заменяет `duel/config.py`:

- `field.py` — кадр и поле: `WIDTH`, `HEIGHT`, `HUD_H`, `HUD_CENTER`, `TOP`, `BOTTOM`, `FPS`,
  `FIELD_*`, `BLUE_LAND`, `RED_LAND`, `ARENA`, `UNIT_SCALE`, `unit()`, `ARENA_R`, `NEUTRAL_HALF`,
  размеры панели магазина (`SHOP_WIDTH`, `SHOP_ROW_H`, `SHOP_PAD`). Зависимостей от других частей
  пакета нет; `unit()` нужен почти всем размерам.
- `balance.py` — всё, что меняет правила: бой, артефакты и их цены/уровни/касты, мобы и волны,
  экономика и магазин, инвентарь и снаряжение, эффекты, герои (`HEROES`, `HERO_STATS`, `GROWTH`,
  `DEFAULT_HERO`) и числа шагов фракций. Импортирует только `unit` из `field.py`.
- `visual.py` — всё, что видно и слышно: цвета, палитры, `HERO_COLOR`/`HERO_SPRITE`/`HERO_LAND`/
  `HERO_EDGE`, `SPRITE_GLOW`, `BEAR_SHEET_SCALE`, `GROW_ON`, `SPRITE_*`-имена, громкости, музыка и
  звуки, подписи справки (`HELP_*`, `INTRO_MOVIE`). Зависит от `balance.py` только ради `HEROES`;
  обратной зависимости нет.
- `net.py` — адреса сервера и браузера (`PUBLIC_SERVER`, `WEB_SERVER`, `UPDATE_REPO`) и сетевые
  лимиты (`PING_EVERY`, `CHAT_*`, `LOBBY_CHAT_KEEP`, `PAUSE_*`). Ни от чего не зависит.
- `paths.py` — `resource_root()`, `ASSETS`, `FONTS_DIR`, `FONT_FILES`, `ICON_FILE`, `ICON_ART_DIR`,
  `MUSIC_DIR`, `SOUNDS_DIR`, `SPRITES_DIR`.
- `__init__.py` — реэкспорт (`from .field import *` и т. д.) и производные `DURATION`,
  `BAD_EFFECTS`, `WEAPON_ITEMS` из `duel/effects.py` — как раньше в конце `config.py`.

Порядок импорта в `__init__.py`: `field` → `balance` → `visual` → `net` → `paths` → `effects`.
Он повторяет зависимости: `balance` берёт `unit` из поля, `visual` — `HEROES` из баланса.

### Реэкспорт, а не правка 47 импортов

Все старые импорты (`from .config import X`, `import duel.config as config`) остаются как есть.
Каждый подмодуль объявляет `__all__` (все имена в верхнем регистре плюс `unit`/`resource_root`), а
`__init__.py` копирует эти имена в пространство пакета. Поэтому `vars(config)` видит те же имена, а
`tuning.knobs()`/`tables()` дают прежний набор. Звёздные импорты не используются: pyflakes не умеет
их проверять, а динамическая копия по `__all__` даёт тот же результат без предупреждений. Альтернатива —
переписать импорты на `duel.config.balance` — отвергнута: она трогает десятки файлов и повышает риск
регрессии без выгоды для этого шага. Реэкспорт также сохраняет `sys`/`Path`, которые исторически
были видны из `duel.config`.

### Лаборатория и подмена значений

`tuning.apply()` перебирает модули `duel.*`, включая `duel.config` и `duel.config.balance` и т. п.
Число, взятое через `from .config import X`, — тот же объект, что `balance.X` и `config.X`; поэтому
подмена обновляет и владельца, и реэкспорт, и все модули, где имя уже взято. `restore()` возвращает
все записи в обратном порядке. Таблицы (`CAST_TIME`, `ITEM_COOLDOWN`, `DURATION`, `MUSIC_GAIN`, …)
меняются по месту, их видят и `config`, и `balance`/`visual`, потому что это один и тот же объект.
Правила, читающие `config.X` в момент вызова (`cast_spec`, `stat`), после разбиения читают
`duel.config` — тот же пакет, что и раньше; меняется только путь к файлу.

### Пути и браузерная сборка

`resource_root()` теперь лежит в `duel/config/paths.py`, на два уровня глубже прежнего файла.
Корень проекта считается как `Path(__file__).resolve().parents[2]` (было `.parent.parent` от
`duel/config.py`); ветка `sys._MEIPASS` не меняется. `tools/build_web.py` копирует `duel/` через
`rglob`, поэтому пакет копируется целиком; отдельная правка сборщика не нужна. Тест копирует
`duel/` во временную папку и проверяет, что `duel/config/__init__.py` на месте.

### Имена `field.py`/`net.py` внутри пакета

`duel/config/field.py` и `duel/config/net.py` — не то же самое, что `duel/field.py` и `duel/net.py`.
Внутри пакета используются только относительные импорты (`from .field import unit`), поэтому
коллизии нет; снаружи по-прежнему импортируется `duel.field`/`duel.net`. Это записано, чтобы
следующий шаг не начал импортировать `duel.config.field` как поле партии.

## Risks / Trade-offs

- [Подмена лабораторией перестала доходить до правил] → тест `tuning.apply({"SHOT_COOLDOWN": v})`
  проверяет реальный выстрел `Match`, а `CAST_TIME` — `cast_spec`; плюс существующие `test_lab.py`
  и отпечаток правил.
- [Пропало имя из `vars(config)`] → тест со списком всех старых публичных имён и точными наборами
  `knobs()`/`tables()`, снятыми до разбиения.
- [Сломался путь к ресурсам] → `ASSETS` сравнивается с прежним путём в тесте; браузерная сборка
  проверяется копированием пакета.
- [Циклический импорт `config` ↔ `effects`/`duel.field`] → `effects` импортирует `config` лениво,
  `duel.field` — только `from . import config`; проверка `python -c "import duel.config, duel.match,
  duel.game"` и импортный тест.
- [Другой агент правит `duel/config.py` одновременно] → шаг делается одним атомарным переносом;
  чужие файлы и `openspec/changes/cast-time` не трогаются, дерево проверяется перед коммитом.

## Migration Plan

1. Снять эталонные наборы имён, `knobs()`, `tables()` (в тест).
2. Создать `duel/config/` с пятью модулями и `__init__.py`, перенести код без изменения значений.
3. Удалить только старый `duel/config.py` (его содержимое уже в пакете); чужие файлы не трогать.
4. Прогнать импорт, `test_config_package`, `test_lab`, отпечаток, pyflakes и полный `pytest`.
5. Откат — вернуть `duel/config.py` из git и удалить пакет; формат данных не меняется.
