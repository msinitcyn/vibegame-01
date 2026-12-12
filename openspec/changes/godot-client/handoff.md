# Передача работы над клиентом на Godot

Промпт для новой сессии (человека или ИИ), которая продолжает `client/`. Контекст прошлых разговоров не нужен.

---

Ты продолжаешь работу над клиентом игры Spellgunners на Godot. Отвечай по-русски. Пользователь не различает
некоторые цвета — ничего не различай только цветом.

## Где что
- Репозиторий `/home/msin/projects/fast-game`, работаем прямо в master, без веток.
- Игра на pygame — пакет `duel/`; сервер — `duel/server.py`; pygame-клиент — эталон того, как всё должно выглядеть.
- Новый клиент — `client/` (Godot 4.7, GDScript). План — `openspec/changes/godot-client/tasks.md`, устройство —
  `client/README.md`. Прочитай оба первыми.

## Правила
- Python — только `.venv/bin/python`.
- Godot — через flatpak: `flatpak run --command=godot org.godotengine.Godot --path client`. Из flatpak не видно
  `/tmp`; снимки экрана — в `~/.var/app/org.godotengine.Godot/data/godot/app_userdata/Spellgunners/`.
- Партия без человека: `cd client && timeout 70 flatpak run --command=godot org.godotengine.Godot --path . -- --bot
  --quit-on-end --autofire --shot user://x.png 25` — клиент сам поднимет свой сервер, сыграет с ботом, снимок на
  25-й секунде. Ошибки — `SCRIPT ERROR` / `Parse Error` в выводе; «leaked» при выходе безвредны.
- Тесты клиента: `cd client && flatpak run --command=godot org.godotengine.Godot --headless --path . -s tests/run.gd`.
  Пакет содержимого: `.venv/bin/python -m pytest tests/test_content_pack.py`.
- Видимые изменения — сначала показать пользователю; тесты и коммит — после его одобрения. Коммиты по-русски,
  в конце строка `Co-Authored-By: …` с твоей моделью. Push — только когда попросят.
- Не убивать uvicorn на порту 8000. Ничего не выкладывать на боевой сервер.
- Новые строки интерфейса — только по-английски, в `assets/lang/en.json` (вставкой в текст, не перезаписью JSON).
- Комментарии в коде — понятные без контекста.
- Ловушки GDScript: `_get` зарезервировано; `:=` не выводит тип из значения нетипизированного словаря — пиши тип
  явно; рисовать можно только в `_draw` своего узла.

## Что сделано в группе 4 («настоящая графика»)
1. Фон поля: `tools/field_images.py` рисует его кодом pygame и раскладывает на слои в `assets/fields/` (основа,
   земля синих, земля красных, смешанный круг на пару), сам проверяет совпадение до пикселя. Клиент докачивает слои
   по запросу (`Pack.ensure`, `LAZY` в `client/scripts/content/pack.gd`), рисует — `_draw_background` в
   `client/scripts/render/field_view.gd`.
2. Спрайты: `tools/unit_images.py` → `assets/units/` (маги: обычный лист, с контуром, белый силуэт; мобы, деревья,
   камни, магазины; `units.json`). Рисует `client/scripts/render/units.gd`, там же выбор кадра по направлению и шагу
   (перенос `walk_dir_frame`, `mob_dir_frame` из `duel/render.py`).
3. `client/scripts/render/fx.gd` — перенос `duel/fx/bullets.py` и частей `duel/render.py`, `duel/fx/mage.py`,
   `duel/icons.py`: пули, попадания, горение, полоски жизней/маны/каста, монеты, пачки, артефакты, точки снабжения,
   фонтаны. Числа — `fx.params("<эффект>")` из `effects/*.json` пакета, константы — `fx.cfg()` (config в content.json).
4. `client/scripts/render/glow_layer.gd` — слой сложения цветов (в pygame `BLEND_RGB_ADD`): поле пишет круги и линии
   в `glow.rec`, слой повторяет их у себя.
5. Порядок слоёв в `field_view.gd` (`_draw`) повторяет `draw_field` в `duel/render.py`. Виды снимка из `DRAWN`
   рисуются по-настоящему, остальные — пока простыми фигурами (`KINDS`).
После правок спрайтов или карты — запустить оба скрипта из `tools/` заново.

## Дальше
- Эффекты по героям, по одному, после каждого — показать: огонь, свет, ветер, холод, тьма, земля. Источник —
  `duel/fx/*.py` и `draw_*` в `duel/render.py`; что в снимке — `duel/snapshot.py`. Переносить как в `fx.gd`: та же
  геометрия, числа из `effects/*.json`, цвета pygame — `Color8`, свечение — через `glow.rec`.
- Эффекты на маге: уже перенесены удар (дуга, вспышка, кольцо досягаемости), вспышка выстрела, щит и его осколки,
  лечение, очищение, скорость, снаряжение, заряд посоха, «убрать пули», смерть с духом, невидимость и проявление,
  медведь (спрайт `bear_earth` в `assets/units/`), все состояния из `draw_effects` (заморозка, кора, мир с мобами,
  «нет огня», остановка пуль, уменьшение, перевод стрелок, «без артефактов», «соперник ×2»), `draw_rapid`,
  `draw_ward`/`draw_flash` из `fx/ash.py`, все 38 аур (`scripts/render/auras.gd`: evasion…pressure, nullified,
  evil_eye). Смерть и щит видны редко — проверь их вживую (сыграй сам и умри или купи щит).
- Огонь и ауры проверены сценкой `client/tools/fx_sheet.tscn` (ауры — `-- --auras`, по PNG на каждую);
  вживую с покупкой артефактов огонь не проверен: дым, ракета, скорострельность, огненный круг, лассо, крылья,
  «Из пепла». Сыграй огнём.
- Сценка эффектов: `client/tools/fx_sheet.tscn` рисует 19 эффектов на магах и сохраняет `user://fx_sheet.png`;
  `-- --me blue` — смотреть глазами синего (чужой невидимка не виден), `-- --auras [--r 40]` — по PNG на каждую
  ауру. Рядом собираются те же кадры pygame: `notes/pygame_sheet.py` и `notes/pygame_auras.py` (в git не входят).
- Потом группы 5–7 плана: справка, ролик, повторы, обучение, клавиши, геймпады, сборки. Для сборок пользователь сам
  ставит шаблоны экспорта (Editor → Manage Export Templates).
