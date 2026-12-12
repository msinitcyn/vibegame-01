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
godot --path client -- --server ws://127.0.0.1:5560/
```
Клиент входит в лобби и сразу начинает партию с ботом. Управление: WASD/стрелки, мышь — прицел,
левая кнопка — выстрел, правая — удар, 1–4 — ячейки, Q — «Жжение земли».
`-- --shot user://shot.png 8` — через 8 с сохранить снимок экрана и выйти (для проверок).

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
- `scripts/main.gd` — подключение → пакет → партия.

Координаты снимка — экранные 1000×724: сверху полоса 84 пикс., поле под ней (`field` — его размер).
`user://` у flatpak — `~/.var/app/org.godotengine.Godot/data/godot/app_userdata/Spellgunners/`.
