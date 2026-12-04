# Tasks

## 1. ScreenStack

- [x] 1.1 Добавить `duel/screen_stack.py`: `ScreenStack` с `name`, `current`, `replace`, `push`,
  `pop`, `reset`; таблица по умолчанию — `SCREENS`
- [x] 1.2 Создать `self.screen_stack` в `Game.__init__` до `self.state = "menu"`; `Game.state` —
  свойство-адаптер
- [x] 1.3 `screen_frame`, `on_key`, `pad_keys` читают `self.screen_stack.current()` вместо
  `SCREENS.get(self.state)`

## 2. Тесты

- [x] 2.1 `tests/test_screen_stack.py`: replace/push/pop/reset, `current()` для партии, адаптер
  `Game.state`, `screen_frame` рисует текущий экран
- [x] 2.2 `pytest -q tests/test_screen_stack.py tests/test_game.py tests/test_movie.py
  tests/test_controls.py tests/test_network.py tests/test_team_net.py`

## 3. Проверки шага

- [x] 3.1 Отпечаток правил без пересохранения
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Полный `pytest -q` — зелёный
- [x] 3.4 `openspec validate screen-stack --strict`
- [x] 3.5 Ручная проверка переходов меню/настроек/повтора пользователем (опционально)

## 4. Документация и refinement

- [x] 4.1 Обновить `docs/arch-tasks/A5b.md` (B3 — часть 1 сделана, B3b/B3c) и
  `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение; `openspec validate --specs --strict`
