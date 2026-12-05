# Tasks

## 1. `Game`: убрать адаптеры, оставить фасад

- [x] 1.1 Добавить карту владельцев и фабрику `_facade`, шесть фасадных свойств (`match`, `snap`, `settings`, `net`, `paused`, `countdown`) и `__setattr__`-сторож; проверить `python -c "from duel.game import Game"` и отсутствие шести имён в `Game.__dict__` кроме фасада
- [x] 1.2 Удалить 87 свойств-адаптеров и `settings_rows`; проверить `grep -c "_property(" duel/game.py` = 0, `wc -l duel/game.py` и `pytest -q tests/test_session.py tests/test_app.py tests/test_net_session.py tests/test_play_view.py`
- [x] 1.3 Перевести `Game.__init__` и методы `game.py` на `session`/`app`/`net_session`/`play_view`/views; проверить быстрый набор `pytest -q -m "not slow"`

## 2. `duel/` по владельцам

- [x] 2.1 Перевести `InputMixin`, `ChatMixin`, `AwayMixin`, `SeatsMixin`, `AdminMixin`, `RecentMixin`, `AddonsMixin` на прямые пути; проверить `pytest -q -m "not slow"`
- [x] 2.2 Перевести `LobbyMixin`, `NetClientMixin`, `MenusMixin`, `ScreensMixin`, `MenuScreensMixin`, `NetScreensMixin`, `ScreenFrames`; проверить `pytest -q -m "not slow"`
- [x] 2.3 Перевести `ScreenContext` (`_forward` только для полей `Game`), `ScreenUI`, `movie.py`, `movie_pick.py`, `selftest.py`; проверить `pytest -q tests/test_screen_context.py tests/test_movie.py tests/test_mouse_ui.py`

## 3. Тесты

- [x] 3.1 Перевести тесты скриптом по AST (`game.`/`_game.`/`g.` → владелец), фасад оставить только на шесть имён; проверить `pytest -q -m "not slow"`
- [x] 3.2 Переписать `test_session`/`test_app`/`test_net_session`/`test_play_view` на проверку одного владельца и фасада; проверить эти четыре файла
- [x] 3.3 Добавить `tests/test_game_facade.py`: фасад, отсутствие адаптеров, запрет `self.<фасад>` в `duel/`, отсутствие пересечений методов в `Game.__mro__`, `AttributeError` на удалённое имя; проверить новый файл

## 4. Документы и проверки

- [x] 4.1 Обновить `docs/architecture-plan.md` (метрики, доска A11-1, Refinement) и `docs/arch-tasks/A11.md` (итог части 1, следующий шаг); проверить `openspec validate game-no-adapters --strict` и `openspec validate --specs --strict`
- [x] 4.2 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 4.3 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 4.4 Полный прогон `.venv/bin/python -m pytest -q` — зелёный; `PROTO` не менялся

## Workflow follow-up

- Заархивировать изменение `game-no-adapters` после проверок.
- Проверить `openspec validate --specs --strict` после архива и отчитаться пользователю.
