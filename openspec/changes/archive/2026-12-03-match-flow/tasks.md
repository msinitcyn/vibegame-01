# Tasks

## 1. Модуль жизненного цикла

- [x] 1.1 Добавить `duel/flow.py`: `MatchFlow(match, life_provider)` с `on_tick`, `is_waiting`,
  `is_picking`, `pick`, `pick_candidates`, `next_life`, `sell_out`, `respawn`, `update_teams`;
  проверить `python -c "from duel.flow import MatchFlow"` без pygame
- [x] 1.2 Добавить в `duel/flow.py` обработку 2×2 без `LifeProvider`; проверить, что модуль не
  импортирует `pygame` и не создаёт циклов (`python -c "import duel.flow, duel.match"`)

## 2. Match делегирует

- [x] 2.1 Создать `match.flow` в `Match.__init__`; `Match.update` оставить симуляцией плюс
  `self.flow.on_tick()`; `Match.step` при выборе вызывает `flow.on_pick`
- [x] 2.2 Перевести `pick_candidates`, `next_life`, `sell_out`, `respawn`, `update_teams` на тонкие
  делегаты; проверить `pytest -q tests/test_lives.py tests/test_team.py tests/test_match.py -k "death or life or team or respawn"`

## 3. Клиент, комната и лаборатория

- [x] 3.1 Заменить чтение `p.picking` на `self.match.flow.is_picking(p)` в `duel/game.py`,
  `duel/room.py` и `duel/lab.py`; проверить `pytest -q tests/test_lives.py tests/test_team_net.py`
- [x] 3.2 Проверить, что снимок и сетевой формат не изменились (`PROTO` и ключ `picking` прежние);
  `pytest -q tests/test_snapshot.py tests/test_network.py -k "snapshot or pick or proto"`

## 4. Тесты жизненного цикла

- [x] 4.1 Добавить `tests/test_flow.py`: одна жизнь, N жизней с выбором, пауза, ничья, «Из пепла»,
  недопустимый герой; проверить `pytest -q tests/test_flow.py`
- [x] 4.2 Добавить тест 2×2: возрождение, потеря возрождения, выбывание и итог через flow; проверить
  `pytest -q tests/test_flow.py tests/test_team.py`

## 5. Проверки шага

- [x] 5.1 Отпечаток правил без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 5.2 `pyflakes main.py duel tests tools` — чисто
- [x] 5.3 Полный `pytest -q` — зелёный (запускать в фоне, дождаться уведомления)
- [x] 5.4 `openspec validate match-flow --strict` — valid

## 6. Документация и refinement

- [x] 6.1 Обновить `docs/architecture-plan.md`: доска A4, метрики, refinement A4; проверить
  `openspec validate --specs --strict`
- [x] 6.2 Заархивировать изменение и проверить `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение после проверок (скилл openspec-archive-change).
- Сообщить пользователю, что проверить вручную: выбор героя после гибели, пауза, 2×2 и сетевую партию.
