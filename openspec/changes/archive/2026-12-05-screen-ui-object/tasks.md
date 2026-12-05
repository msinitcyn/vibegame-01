# Tasks

## 1. ScreenUI

- [x] 1.1 `duel/ui/screen.py`: `ScreenUI`, `hits`, `hit`/`hovered`/`button`/`back_button`/`wrap`
- [x] 1.2 `Game.ui` и свойство `Game.hits`

## 2. Вызовы

- [x] 2.1 `ScreensMixin` без UI-хелперов; отрисовка партии и экраны — через `self.ui.*`
- [x] 2.2 `ScreenContext` и `movie_pick` — на `game.ui`

## 3. Проверки

- [x] 3.1 `pytest -q tests/test_screen_context.py tests/test_mouse_ui.py tests/test_movie.py
  tests/test_controls.py tests/test_demos.py`
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток правил без пересохранения
- [x] 3.4 Полный `pytest -q` — зелёный
- [x] 3.5 `openspec validate screen-ui-object --strict`

## 4. Документация

- [x] 4.1 Обновить `docs/arch-tasks/B3c.md` и `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение
