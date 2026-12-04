# Tasks

## 1. Настройки

- [x] 1.1 `screen_settings.py`: `draw`/`key`/`click`; `Game` — делегаты
- [x] 1.2 `ScreenContext`: делегаты действий настроек

## 2. Клавиши

- [x] 2.1 `screen_keys.py`: `open_screen`/`draw`/`key`/`pick`, хелперы; `Game` — делегаты
- [x] 2.2 `Game.KEY_ROWS` оставлен для тестов

## 3. Проверки

- [x] 3.1 `pytest -q tests/test_i18n.py tests/test_update.py tests/test_replays_menu.py
  tests/test_keys_volume.py tests/test_mouse_walk.py tests/test_keys_net.py tests/test_settings_view.py`
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток правил без пересохранения
- [x] 3.4 Полный `pytest -q` — зелёный
- [x] 3.5 `openspec validate screen-settings --strict`

## 4. Документация

- [x] 4.1 Обновить `B3c.md` и `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение; `openspec validate --specs --strict`
