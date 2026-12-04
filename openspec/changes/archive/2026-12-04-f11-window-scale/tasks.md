# Tasks

## 1. Код

- [x] 1.1 Убрать из `App.window_fullscreen` неработающие `Renderer.from_window`/`logical_size`/`set_viewport`
- [x] 1.2 Порядок попыток: из исходников — `set_mode` первым; собранная 2.6 — переключение окна;
  собранная 2.5 — `set_mode` первым
- [x] 1.3 Принимать только поверхность `WIDTH×HEIGHT`; при полном провале оставлять прежний `screen`;
  возвращать перекрестие после успешного `set_mode`

## 2. Тесты

- [x] 2.1 `test_fullscreen_source_tries_set_mode_first`, `test_fullscreen_frozen_2_6_switches_window_first`
- [x] 2.2 `test_failed_fullscreen_keeps_old_screen`; обновлён `test_fullscreen_falls_back_and_never_crashes`
- [x] 2.3 Удалён тест viewport из `tests/test_app.py`

## 3. Проверки

- [x] 3.1 `pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Полный `pytest -q` — зелёный
- [x] 3.3 `openspec validate f11-window-scale --strict`
- [x] 3.4 Ручная проверка F11 из окна пользователем (X11/Wayland) — до неё не архивировать

## Workflow follow-up

- После подтверждения: архивировать изменение, обновить refinement B1-fixes и метрики.
