# Tasks

## 1. Карта владения

- [x] 1.1 Добавить `tools/attr_map.py` — карта `self.*` по AST (пишут/читают, `--tsv`, `--attr`);
  проверить `python tools/attr_map.py --attr snap`
- [x] 1.2 Записать в `design.md` таблицы владения (миксины, группы, общие поля); сверить числа с
  `tools/attr_map.py --tsv | wc -l` (256 полей)

## 2. Session

- [x] 2.1 Добавить `duel/session.py`: `Session(match=None)` с полями партии, `attach`, `refresh`,
  `step`, `session_property`; проверить `python -c "from duel.session import Session"` без pygame
- [x] 2.2 Создать `self.session` в `Game.__init__`; завести свойства-адаптеры `match`, `snap`,
  `paused`, `replay`, `replay_speed`, `replay_paused`, `replay_acc`, `replay_back`, `recorder`,
  `rec_match`; проверить `pytest -q tests/test_game.py tests/test_movie.py`
- [x] 2.3 Перевести `Game.refresh_snap()` и `Game.update()` на `Session`; убрать ставший ненужным
  импорт `snapshot` из `game.py`; проверить `pyflakes duel/game.py`

## 3. Layout до ввода

- [x] 3.1 Строить `self.layout` в `frame()` до `pygame.event.get()`; `draw()` оставить
  пересборку после такта; проверить `pytest -q tests/test_ui_layout.py tests/test_game.py`
- [x] 3.2 Перевести `item_at`/`status_at` на `ensure_layout()`, `pick_field_click` — на
  `ensure_layout().picks`; проверить `pytest -q tests/test_inventory_ui.py tests/test_aiming.py`

## 4. Тесты

- [x] 4.1 `tests/test_session.py`: `attach`/`refresh`/`step`, пауза и повтор в `Session`, адаптеры
  `Game` (все 10), `refresh_snap`/`update` идут через сессию
- [x] 4.2 `tests/test_ui_layout.py`: layout строится до событий кадра; hit-testing после такта
  видит новый снимок; `pick_field_click` работает без предварительного `draw()`

## 5. Проверки шага

- [x] 5.1 Отпечаток правил без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 5.2 `pyflakes main.py duel tests tools` — чисто
- [x] 5.3 Быстрые тесты затронутого: `pytest -q tests/test_session.py tests/test_ui_layout.py
  tests/test_game.py tests/test_inventory_ui.py tests/test_network.py tests/test_replay.py`
- [x] 5.4 Полный `pytest -q` — зелёный (в фоне, дождаться уведомления)
- [x] 5.5 `openspec validate app-session --strict` — valid

## 6. Документация и refinement

- [x] 6.1 Создать `docs/arch-tasks/A5b.md` — App, NetSession, ScreenStack, остальные поля
- [x] 6.2 Обновить `docs/architecture-plan.md`: доска A5, метрики, refinement A5
- [x] 6.3 Заархивировать изменение; `openspec validate --specs --strict` — зелёный

## Workflow follow-up

- Сообщить пользователю, что проверить вручную: клик по HUD/магазину после такта, Esc-пауза,
  повтор, сетевая партия, браузерная сборка.
