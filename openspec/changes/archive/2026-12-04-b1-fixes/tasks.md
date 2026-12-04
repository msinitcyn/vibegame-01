# Tasks

## 1. F11 из окна

- [x] 1.1 `App.window_fullscreen`: после `set_fullscreen`/`set_windowed` ставить viewport letterbox по
  размеру окна, `logical_size` — как раньше; `hasattr` для тестовой заглушки
- [x] 1.2 Тест `tests/test_app.py::test_window_fullscreen_fits_viewport_to_window`: 1920×1080 →
  viewport 1492×1080 по центру, 1000×724 → полный

## 2. Старые повторы

- [x] 2.1 `replay.summary`: если `heroes` — не строки, брать `result.heroes`; `result`/`players` —
  только словари
- [x] 2.2 `screens_menus.draw_replay_row`: герой-список → первый строковый, кривые данные → «?»
- [x] 2.3 Тест `tests/test_replays_menu.py::test_old_replay_with_draft_heroes_does_not_crash`:
  запись с тройками открывается списком и рисуется

## 3. Проверки

- [x] 3.1 Отпечаток правил без пересохранения: 1 passed
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Затронутые тесты: `test_app`, `test_replays_menu`, `test_replay`, `test_controls`, `test_game`
- [x] 3.4 Полный `pytest -q` — зелёный
- [x] 3.5 `openspec validate b1-fixes --strict`; архив

## Workflow follow-up

- Попросить пользователя перепроверить F11 из оконного запуска и открыть старый повтор из списка.
