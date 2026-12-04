# Tasks

## 1. Код

- [x] 1.1 `duel/settings_view.py`: `SettingsView`, `KeysView`, `view_property`
- [x] 1.2 `Game.settings_view`/`keys_view`; 10 адаптеров; `settings_rows` — динамическое свойство
- [x] 1.3 Убрать старые поля из `Game.__init__`

## 2. Проверки

- [x] 2.1 `tests/test_settings_view.py`; `test_keys_volume`, `test_mouse_walk`, `test_update`,
  `test_replays_menu`, `test_i18n`, `test_ai`, `test_controls`
- [x] 2.2 `pyflakes main.py duel tests tools` — чисто
- [x] 2.3 Отпечаток правил без пересохранения
- [x] 2.4 Полный `pytest -q` — зелёный
- [x] 2.5 `openspec validate settings-keys-view --strict`

## 3. Документация

- [x] 3.1 Обновить `B3c.md` и `docs/architecture-plan.md`
- [x] 3.2 Заархивировать изменение; `openspec validate --specs --strict`
