# Tasks

## 1. Модуль PlayView

- [x] 1.1 `duel/play_view.py`: `PlayView` с 8 полями и `play_view_property`
- [x] 1.2 `Game.play_view`; 8 свойств-адаптеров; убрать дублирующие значения из `Game.__init__`
- [x] 1.3 `death_clock`/`death_shown` читают `self.death_seen`; `refresh_snap` больше не создаёт
  `pick_field` лениво

## 2. Тесты

- [x] 2.1 `tests/test_play_view.py`: значения по умолчанию, все адаптеры, сброс при `restart`, отсчёт
- [x] 2.2 `pytest -q tests/test_play_view.py tests/test_game.py tests/test_countdown.py
  tests/test_replay.py tests/test_replays_menu.py tests/test_movie.py`

## 3. Проверки

- [x] 3.1 Отпечаток правил без пересохранения
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Полный `pytest -q` — зелёный
- [x] 3.4 `openspec validate play-view --strict`

## 4. Документация и refinement

- [x] 4.1 Обновить `docs/arch-tasks/A5b.md` (B3b сделано, остался B3c) и
  `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение; `openspec validate --specs --strict`
