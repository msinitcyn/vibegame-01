# Tasks

## 1. Модуль App

- [x] 1.1 Добавить `duel/app.py`: `App(windowed)` с настройками, звуком, окном, часами, шрифтами;
  `app_property`; проверить `python -c "from duel.app import App"` без окна
- [x] 1.2 Перенести `toggle_fullscreen`, `sdl_window`, `window_fullscreen`, `software_mode` в `App`
  один в один (включая запасные пути pygame 2.5/2.6)
- [x] 1.3 Перенести циклы: `App.run(frame)` и `App.run_web(frame)`; `Game.run`/`run_web` вызывают их,
  закрытие сети/сервера остаётся в `Game`

## 2. Game — фасад

- [x] 2.1 Создать `self.app = App(windowed)` в `Game.__init__`; убрать оттуда `pygame.init`,
  загрузку настроек, звук, окно и шрифты
- [x] 2.2 Завести свойства-адаптеры `settings`, `audio`, `screen`, `fullscreen`, `clock`, `font`,
  `measure_font`, `small`, `tiny`, `tiny_text`, `big`; проверить `pytest -q tests/test_game.py`
- [x] 2.3 Убрать `Game.toggle_fullscreen`; `InputMixin.on_key` → `self.app.toggle_fullscreen()`;
  обновить цели `monkeypatch` в `tests/test_controls.py`

## 3. Тесты

- [x] 3.1 `tests/test_app.py`: адаптеры `Game` → `App`, `App` с dummy-драйвером, `run(frame)` крутит
  кадры до `False`, `run_web` не блокирует
- [x] 3.2 `pytest -q tests/test_controls.py tests/test_game.py tests/test_i18n.py tests/test_movie.py`

## 4. Проверки шага

- [x] 4.1 Отпечаток правил без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 4.2 `pyflakes main.py duel tests tools` — чисто
- [x] 4.3 Полный `pytest -q` — зелёный (в фоне, дождаться уведомления)
- [x] 4.4 `openspec validate app-window --strict` — valid

## 5. Документация и refinement

- [x] 5.1 Обновить `docs/arch-tasks/A5b.md` (B1 сделано) и `docs/architecture-plan.md` (метрики,
  refinement A5b/B1)
- [x] 5.2 Заархивировать изменение; `openspec validate --specs --strict` — зелёный

## Workflow follow-up

- Сообщить пользователю, что проверить вручную: F11 в окне и полном экране, звук и настройки после
  смены партии, запуск `main.py --windowed` и браузерная сборка.
