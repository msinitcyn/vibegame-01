# Tasks

## 1. Кодек команд

- [x] 1.1 Добавить `duel/wire.py`: `encode_command`, `decode_command` с `base`/`cls`/`only`,
  `command_from_args`, `decode_buy`, `parse_move`, `NETWORK_FIELDS`; проверить
  `python -c "from duel.wire import encode_command, decode_command"` без pygame
- [x] 1.2 Добавить `tests/test_wire.py`: round-trip каждого поля, `slot` вместо `use_slot`, неизвестное
  поле, мусорные значения (строка, NaN, bool вместо int, swap из одинаковых ячеек), слияние с `base`,
  временное поле через подкласс и `wire.COMMAND_CLASS`; проверить `pytest -q tests/test_wire.py`

## 2. Реплей: формат 2

- [x] 2.1 Перевести `duel/replay.py` на `FORMAT = 2`: `pack` — словарь кодека, `Recorder.tick` и
  `Player.held` — по ключам; `unpack` читает словари и старый список; проверить
  `pytest -q tests/test_replay.py`
- [x] 2.2 Добавить в `tests/test_wire.py` старые строки формата 1 длиной 5–9 полей и прогон короткого
  реплея формата 1; проверить `pytest -q tests/test_wire.py tests/test_replay.py`

## 3. Потребители кодека

- [x] 3.1 Перевести `duel/client_net.py` на `encode_command(..., NETWORK_FIELDS)`; проверить
  `pytest -q tests/test_network.py tests/test_aiming.py -k "cmd or aim"` и что ключи `cmd` прежние
- [x] 3.2 Перевести `duel/room.py`: `cmd` через `decode_command(..., base=..., only=NETWORK_FIELDS)`,
  `buy` через `decode_buy`, бот через `command_from_args`, `recent` через `encode_command`; убрать
  `parse_move`; проверить `pytest -q tests/test_network.py tests/test_team_net.py tests/test_server_logs.py`
- [x] 3.3 Перевести `duel/lab.py` и `duel/client_lobby.py` на `command_from_args`; проверить
  `pytest -q tests/test_lab.py tests/test_network.py -k "warm or lab"`

## 4. Проверки шага

- [x] 4.1 Отпечаток правил без пересохранения: `pytest -q tests/test_match.py -k fingerprint`
- [x] 4.2 `pyflakes main.py duel tests tools` — чисто
- [x] 4.3 Полный `pytest -q` — зелёный (запускать в фоне, дождаться уведомления)

## 5. Документация и refinement

- [x] 5.1 Обновить `docs/architecture-plan.md`: доска A3, метрики, refinement A3; проверить
  `openspec validate command-codec --strict` и `openspec validate --specs --strict`
- [x] 5.2 Заархивировать изменение и проверить `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение после проверок (скилл openspec-archive-change).
- Сообщить пользователю, что проверить вручную: сетевая партия со старым клиентом, старый повтор,
  покупка отдельным сообщением.
