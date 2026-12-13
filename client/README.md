# Клиент Spellgunners на Godot

Тонкий клиент: правила игры — на сервере, клиент получает снимки по протоколу v2 (`docs/protocol.md`,
поля объектов — `docs/protocol-objects.md`) и рисует. Картинки, звуки, тексты — из пакета содержимого
сервера, в папке клиента ассетов нет. План работ — `openspec/changes/godot-client/tasks.md`.

## Что нужно

- **Godot 4.7.2** (обычный, не .NET). Через flatpak: `flatpak install --user flathub org.godotengine.Godot`;
  команда запуска тогда `flatpak run --command=godot org.godotengine.Godot` (ниже — просто `godot`).
  Удобно: `alias godot='flatpak run --command=godot org.godotengine.Godot'`.
- Python-окружение репозитория (`.venv`) — для своего сервера.

## Запуск

```
# сервер (из корня репозитория): WebSocket 5560, пакет содержимого 5561
.venv/bin/python -m duel.server --ws-port 5560
# клиент
godot --path client                                     # главное меню
godot --path client -- --server ws://127.0.0.1:5560/    # сразу подключиться к серверу
```
«Create server» — свой сервер и лобби (без интернета); «Play together» — 1×1 за одним компьютером: левый игрок WASD + мышь, правый — стрелки, Enter, RShift, RCtrl, 9/0/-/=.
«Settings»: громкость звуков, полный экран, язык (en/ru/fi), назначение клавиш (физические, сохраняются).
«How to play»: основы, артефакты (описание из пакета и кнопка «Play scene» — запись сценки) и герои.
Ролик: `--movie intro` (Esc — пропустить) — камера, субтитры из `movies/<имя>/subs.<язык>.srt`, музыка.
Меню на компьютере: «1 vs 1», «2 vs 2» — игра с ботами на своём сервере (клиент сам запускает
`spellgunners-server` рядом с игрой, в разработке — `.venv/bin/python -m duel.server` репозитория, из flatpak —
через `flatpak-spawn --host`; порты 5585–5587, логи — `logs/local/`), «Play online» — сервер в интернете или
свой адрес, «How to play», «Settings», «Quit». В браузере: «Play online» сразу подключается к серверу сайта.

Первый раз на сервере — «Как войти?»: гостем или аккаунтом (выбор запоминается для этого сервера).
Дальше лобби: вызвать игрока, «Найти соперника», «Играть с ботом», «2 на 2», смотреть идущие партии.
В комнате — выбор героев («Забить», «Готов»), после партии «Реванш» / «В лобби».

Управление: WASD — ходить, мышь — прицел, пробел / ЛКМ — выстрел, E / ПКМ — удар, Q — «Жжение земли»,
геймпад: левый стик/крестовина — ходьба, правый стик — прицел, RB — выстрел, LB/L2 — удар, X/Y/B/A — ячейки,
R2 — прицел на соперника; в настройках «Aim» — мышь или прицел по движению для раскладки без мыши.
1–4 — ячейки (щелчок по ячейке — то же; в своём магазине — продажа). Магазин — панель у своего угла,
пока маг стоит на нём.

Ключи для проверок (после `--`): `--bot` или `--mode 2v2` — сразу партия с ботами (выбор героев
пропускается; без `--server` — на своём сервере, тогда выбор героя свой, если нет `--quit-on-end`;
`--no-ready` — остаться на выборе), `--hero ИМЯ` — герой при автоматическом выборе (`fire`, `light`, `wind`,
`frost`, `dark`, `earth`), `--guest ИМЯ` — войти гостем, `--autofire` — щелчок ЛКМ раз в 0,5 с через ввод Godot,
`--quit-on-end` — выйти по концу партии, `--shot user://shot.png 8` — через 8 с сохранить снимок экрана и выйти, `--replay ИМЯ` — проиграть запись `records/demos/<имя>.rec.gz` по кругу (проверки), `--help-screen` — сразу открыть справку, `--movie ИМЯ` — проиграть ролик (`records/movies/<имя>`), `--recent` — «Последние игры» после входа, `--replay-room ИМЯ` — повтор сервера, `--tutorial` — обучение стрельбе (проверки с `--server`).

## Тесты

```
godot --headless --path client --script res://tests/run.gd            # все
godot --headless --path client --script res://tests/run.gd -- test_delta   # один файл
```
Тест — файл `tests/test_*.gd` от `tests/test_case.gd`, методы `test_*`, проверки `eq`/`check`.
Образцы потока сервера (`tests/fixtures/stream_*.jsonl.gz`) пересоздаёт
`.venv/bin/python tools/client_fixtures.py` — после изменений снимка или протокола.

Пробы без окна против сервера: `tools/probe.gd` (партия с ботом), `tools/pack_probe.gd` (пакет содержимого).

## Устройство

- `scripts/net/connection.gd` — WebSocket, строки JSON, сжатие zlib (`StreamPeerGZIP`).
- `scripts/state/delta.gd` — сборка состояния, как `duel/protocol2/delta.py`.
- `scripts/state/buffer.gd` — буфер снимков, сглаживание (рисуем на 0,1 с позади).
- `scripts/content/pack.gd` — пакет содержимого в `user://content/` (качается только изменившееся).
- `scripts/content/assets.gd` — картинки, звуки, шрифты, тексты из пакета.
- `scripts/render/field_view.gd` — поле простыми фигурами (временно).
- `scripts/ui/hud.gd` — панель сверху; `scripts/ui/shop.gd` — магазин; `scripts/ui/ui.gd` — тема и конструкторы.
- `scripts/input/controls.gd` — управление; `scripts/audio/sfx.gd` — звуки по событиям; `scripts/audio/music.gd` — музыка меню.
- `scripts/screens/` — экраны: меню, адрес, вход, лобби, комната (выбор героев), партия, справка, «Последние игры».
  Все экраны — Control размера сцены 1000×724; на экране всегда ровно один (`main.gd` `show_screen`).
- `scripts/scene/scene_player.gd` — ролики и сценки из записей (`records/movies`, `records/demos`).
- `scripts/settings.gd` — настройки, аккаунты по серверам (`user://settings.cfg`), громкость.
- `scripts/app/session.gd` — сессия на сервере: соединение, вход, лобби, комната, переподключение; своя партия —
  приватный сервер только на неё (`scripts/net/local_server.gd`, флаг сервера `--private`).
- `scripts/app/dev.gd`, `scripts/app/dev_driver.gd` — флаги ручных проверок (список — в начале `dev.gd`) и автоматика;
  игровые экраны о флагах не знают.
- `scripts/main.gd` — приложение: связывает части и переключает экраны по сигналам сессии.

Тесты клиента: `godot --headless --path client --script res://tests/run.gd` (тесты экранов щёлкают мышью через `SubViewport`).

Координаты снимка — экранные 1000×724: сверху полоса 84 пикс., поле под ней (`field` — его размер).
`user://` у flatpak — `~/.var/app/org.godotengine.Godot/data/godot/app_userdata/Spellgunners/`.

## Графика поля (группа 4)
- Фон поля клиент рисует сам (`scripts/render/field_bg.gd`, шейдер) по геометрии поля из `content.json` (`fields`) и тайлам `sprites/tile_*.png`.
- Листы спрайтов (маги в цветах героев, контуры, силуэты, мобы, деревья, магазины) клиент собирает сам из `sprites/` (`scripts/render/sheets.gd`).
- `scripts/render/units.gd` — рисует спрайты и выбирает кадр (направление, шаг).
- `scripts/render/fx.gd` — эффекты, перенесённые из `duel/fx/`: числа из `effects/*.json` пакета.
- `scripts/render/auras.gd` — ауры эффектов на маге (38 штук из `duel/fx/arts.py` и `fx/light.py`).
- `scripts/render/wind.gd` — Ветер: касты и срабатывания, потоки, «Воздушная петля», орёл (`duel/fx/wind*.py`).
- `scripts/render/water.gd` — холод и вода: льдинки, лужи, ледяной дождь, «Волна», уклонение (`duel/fx/water.py`).
- `scripts/render/dark.gd` — Тьма: чёрная дыра, костяные руки, призрак «Отката», зомби, обмен мобов (`duel/fx/darkkit.py`).
- `scripts/render/earth.gd` — Земля: плита, толчки, кража скорости, терновник, трент-часовой (`duel/fx/earth.py`).
- `scripts/render/props.gd` — стены-зеркала, лучи, зоны, воронки, пни (`duel/fx/spells.py`, `fx/arts.py`).
- `scripts/render/glow_layer.gd` — свечение (сложение цветов).
- `tools/fx_sheet.tscn` — сценка эффектов мага для проверки глазами: `godot --path client tools/fx_sheet.tscn`
  (снимок — `user://fx_sheet.png`); `-- --auras` — по PNG на каждую ауру, `-- --light` — Свет, `-- --wind` — Ветер, `-- --cold` — холод, `-- --dark` — Тьма, `-- --earth` — Земля, `-- --clones` — двойники, `-- --props` — стены, лучи, зоны, пни.
Фон поля и листы спрайтов клиент строит сам — после правок карты или спрайтов ничего пересоздавать не нужно.
