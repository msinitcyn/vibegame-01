# Tasks

## 1. App

- [x] 1.1 `App.__init__`: `self.updater = Updater()`
- [x] 1.2 `App.update_frame(draw)` с прежней логикой установки

## 2. Game

- [x] 2.1 `Game.updater` — `app_property`; `Game.update_frame()` — делегат
- [x] 2.2 Убрать импорт и создание `Updater` из `Game`

## 3. Проверки

- [x] 3.1 `pytest -q tests/test_update.py tests/test_mouse_ui.py`
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток правил без пересохранения
- [x] 3.4 Полный `pytest -q` — зелёный
- [x] 3.5 `openspec validate app-updater --strict`

## 4. Документация

- [x] 4.1 Обновить `docs/arch-tasks/B3c.md` и `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение
