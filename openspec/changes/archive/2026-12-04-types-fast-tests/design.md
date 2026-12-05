# Design

## Context

Сейчас в проекте 1266 тестов; в записи A9 полный прогон занял 458 с, у нас на загруженной машине — 605 с.
Быстрого набора нет: `pytest -q` всегда гоняет и сеть, и отпечаток правил, и долгие партии ботов.
`pytest-xdist` не установлен, хотя тесты в основном изолированы: `tests/conftest.py` держит `Game`
в сессии на процесс (под xdist — свой у каждого воркера), настройки — во временной папке процесса,
серверы слушают `port=0`. Общий ресурс только один — `free_udp_port()` в `tests/test_discovery.py`:
он занимает эфемерный порт и сразу отпускает его, поэтому два воркера могут выбрать один и тот же.

A1–A9 добавили объекты-границы, но не описали их типами: `Match` принимает провайдер жизней,
`MatchFlow` — часть `Match`, `Game`/экраны — `Session`, транспорт комнаты — соединение `Conn`/`WSConn`.
Проверка «правила не тянут pygame» есть только для `duel.match`/`duel.snapshot`/`duel.entities`
(`tests/test_snapshot.py`), протоколов в коде нет, mypy/pyright не установлены.

## Goals / Non-Goals

**Goals:**

- Измерить все тесты (`--durations=0`), отделить `slow` и получить `pytest -q -m "not slow"` < 60 с.
- Сохранить полный прогон обязательным: CI гоняет и быстрый, и полный наборы.
- Описать `Protocol`-ами реальные границы замещения (жизни, поток партии, сессия, экран, транспорт,
  поверхность отрисовки), не меняя ни одного класса и поведения.
- Закрепить тестами: границы подходят под протоколы, правила импортируются без pygame, новые модули
  не образуют циклов.
- Подготовить `pytest -n auto`: убрать гонку UDP-портов, записать команду; пакет ставит пользователь.

**Non-Goals:**

- Не переносить тесты по папкам и не дробить файлы тестов.
- Не ставить `pytest-xdist`, mypy/pyright и не включать проверку типов в CI.
- Не типизировать весь проект и не менять публичные поля/сигнатуры классов.
- Не ускорять сами тесты и не менять правила, снимок, `PROTO`, реплеи, баланс.
- Не убирать полный прогон из CI и не делать `-m "not slow"` набором по умолчанию.
- Не чинить и не переписывать чужие активные изменения (`cast-time`) и чужие untracked-файлы.

## Decisions

### Замер

Полный `pytest -q --durations=0` на 2026-12-04: **494.22 с**, 1263 passed, 2 skipped, 1 failed.
Упал только отпечаток — прогон шёл, пока в дереве правились файлы этого же шага; отдельный прогон
отпечатка зелёный (13.87 с). Финальный полный прогон после разметки: **423.23 с**, 1273 passed, 2 skipped. В замере сумма
`call`-времени — 450.4 с; остальное — импорт, фикстуры и тесты короче 5 мс.

Самые медленные (call):

| # | Тест | с |
|---|---|---|
| 1 | `tests/test_team.py::test_bots_finish_a_2v2_game` | 80.40 |
| 2 | `tests/test_brain.py::test_hard_bot_beats_easy_bot` | 42.38 |
| 3 | `tests/test_lab.py::test_lab_main_says_progress_and_stops` | 28.80 |
| 4 | `tests/test_brain.py::test_smart_bot_beats_random_bot` | 22.90 |
| 5 | `tests/test_lab.py::test_lab_game_result_and_report` | 18.98 |
| 6 | `tests/test_match.py::test_fingerprint_matches_reference` | 16.58 |
| 7 | `tests/test_lab.py::test_lab_replay_command_picks_games` | 15.82 |
| 8 | `tests/test_match.py::test_same_seed_same_game_other_seed_other_game` | 15.69 |
| 9 | `tests/test_game.py::test_random_players_play_without_errors` | 13.46 |
| 10 | `tests/test_addons.py::test_lab_addon_runs_report_and_opens_replays` | 12.96 |
| 11 | `tests/test_lab.py::test_lab_lives_heroes_and_timings` | 11.81 |
| 12 | `tests/test_lab.py::test_lab_run_saves_every_game_replay_with_index` | 10.88 |
| 13 | `tests/test_match.py::test_match_ignores_global_random` | 10.19 |
| 14 | `tests/test_ai.py::test_training_runs_briefly` | 8.28 |
| 15 | `tests/test_ai.py::test_lab_plays_ai_side` | 8.04 |
| 16 | `tests/test_lab.py::test_lab_game_saved_as_replay_plays_the_same` | 6.30 |
| 17 | `tests/test_ai.py::test_env_plays_to_the_end_with_rewards` | 5.74 |
| 18 | `tests/test_distribution.py::test_selftest_runs` | 4.60 |
| 19 | `tests/test_replay.py::test_roundtrip_file` | 4.13 |
| 20 | `tests/test_movie.py::test_movie_plays_scenes_with_transitions_and_subtitles` | 3.14 |

По файлам: `test_lab` 94.1 с, `test_team` 83.6, `test_brain` 68.6, `test_match` 45.4,
`test_stack_render` 38.1, `test_ai` 22.4, `test_game` 13.5, `test_addons` 13.1; сеть вместе
(`test_network`, `test_lobby_server`, `test_accounts`, `test_net_menu`, `test_discovery`, `test_ws`,
`test_security`, `test_web`) — около 22 с. Остальные файлы — меньше 5 с каждый.

### Замер и граница `slow`

Сначала — `pytest -q --durations=0` (полный список, не только 40), затем маркеры. `slow` ставится
тестам, которые сами по себе долгие или ждут сеть/часы: полные партии ботов, `--games` лаборатории,
отпечаток правил, сетевые серверы, длинные прогоны кадров. Быстрые проверки протокола/кодека/снимка
остаются в быстром наборе, даже если живут в «сетевом» файле.

Порог выбран по цели A10: `pytest -q -m "not slow"` < 60 с. Полный прогон — обязателен перед merge,
его время не оптимизируем. Замер после разметки: **1071 passed, 1 skipped, 203 deselected, 43.14 с**
(полный — 494 с). Маркер `fast` — производный: `tests/conftest.py` в
`pytest_collection_modifyitems(tryfirst=True)` помечает им всё, что не `slow`. Так работают оба
написания: `-m "not slow"` (основное, CI) и `-m fast` (короткая форма из плана), без 1200 декораторов.

Альтернативы: `addopts = "-m 'not slow'"` (сломал бы полный прогон по умолчанию) и ручной `fast`
на каждом тесте (шум в диффе) отклонены.

### Параллельный прогон

`pytest-xdist` добавляется в dev-группу `pyproject.toml`, но не устанавливается этим шагом; команду
получает пользователь. Проверка изоляции:

- настройки, логи и `Game` — на процесс (`DUEL_SETTINGS` из `tempfile.mkdtemp()` в conftest);
- серверы — на `port=0`, кроме поиска игр по UDP;
- `free_udp_port()` получает диапазон от номера воркера (`PYTEST_XDIST_WORKER`) и перебирает порты
  внутри него, поэтому воркеры не выбирают один и тот же порт; без xdist — диапазон по `pid`;
- модульный state в тестах — константы и очищаемые фикстуры; порядок внутри файла сохраняется
  при `--dist loadfile`, а `-n auto` по умолчанию (`load`) тесты файла не перемешивает между собой.

Флаки, найденные при замере, чинятся отдельно: `test_client_game_plays_over_network` терял одиночное
нажатие fire, если сервер склеивал несколько команд за такт (последняя `fire=False` перекрывала
`fire=True`); теперь тест жмёт огонь, пока сервер не начнёт такт, и ждёт `phase=play`, а не только
`waiting=False`. Это правка теста, не игры.

### Протоколы границ

`duel/protocols.py` — только `typing.Protocol`, без импорта pygame и без рантайм-логики. Протоколы
описывают то, что вызывающий уже ждёт от объекта:

| Protocol | Кто реализует | Почему граница |
|---|---|---|
| `LifeProvider` | `duel.lives.LifeProvider` | `Match`/`MatchFlow` принимают провайдера снаружи (A4) |
| `MatchFlow` | `duel.flow.MatchFlow` | `Match` зовёт смерть/выбор/итог через один объект (A4) |
| `Session` | `duel.session.Session` | `Game` и экраны читают партию/снимок через одну сессию (A5) |
| `NetTransport` | `duel.net.Conn`, `duel.ws.WSConn` | комната/сервер шлют в соединение, не зная его тип (A9) |
| `Screen` | `duel/screen_*.py` | экран — модуль с `draw`/`key` на `ScreenContext` (A5b/B3c) |
| `Renderer` | `pygame.Surface` и заглушки | кадр рисуется в поверхность, а не в глобальный `pygame.display` (A1/A5) |

Аннотации ставятся в местах, где объект приходит снаружи: `Match.__init__`/`MatchFlow.__init__`
(`LifeProvider`) и `transport.broadcast` (`Iterable[NetTransport]`). Поля `ScreenContext` не
типизируем: у контекста нет протокола, а подменять его в тестах нечем; `isinstance`-проверки
в `tests/test_protocols.py` возможны, потому что протоколы `runtime_checkable`. Сигнатуры и тела
классов не меняются.

Не типизируем `Inventory`, `CommandCodec`, `config`, manifest и `entities`: это данные/чистые
функции, а не границы замещения; протокол для них ничего не проверяет и только добавит шум.

Альтернатива — поставить mypy и типизировать новые модули — отложена: пакета нет, а A10 разрешает
проверку типов только после установки пользователем.

### Чистота импортов

`tests/test_imports.py` запускает `sys.executable -c` в чистом процессе (в текущем pytest pygame уже
загружен conftest-ом): импортирует `duel.match`, все модули `duel.rules`, `duel.snapshot`,
`duel.lives`, `duel.protocols` и проверяет, что `pygame` и приложение (`duel.game`, `duel.app`,
`duel.render`) не попали в `sys.modules`. Там же — импорт каждого нового модуля A1–A9 по отдельности
(циклы) и `duel.protocols` без побочных эффектов.

### CI и документация

В `ci.yml` перед полным прогоном добавляется шаг `pytest -q -m "not slow"`: быстрый сигнал на push,
полный прогон остаётся. `RUNBOOK.md` получает `-m "not slow"`, `-n auto` и команду установки
`pytest-xdist`; `pyproject.toml` — маркеры и dev-группу. `docs/architecture-plan.md` и
`docs/arch-tasks/A10.md` — итог, метрики и что осталось.

## Risks / Trade-offs

- **Быстрый набор пропускает регрессию сети/UI** → полный прогон остаётся в CI и в Definition of Done;
  маркеры не заменяют его.
- **Новый медленный тест забудут пометить** → быстрый набор начнёт расти; в RUNBOOK записано правило
  «долгий тест — `@pytest.mark.slow`», а CI покажет рост времени шага.
- **`-n auto` не проверен установкой** (пакета нет) → изоляция проверена статически и точечными
  прогонами; гонка UDP-портов исправлена, найденный флейк — тоже; риск случайных падений остаётся
  и записан в refinement.
- **`Protocol` проверяет только наличие методов** (`isinstance`), не сигнатуры → без mypy это
  документация и защита от удаления метода, а не полная типизация.
- **`fast`-маркер через hook** зависит от порядка хуков pytest → проверяется тестом/прогоном
  `-m fast`; если порядок изменится, останется основное `-m "not slow"`.
- **Правка теста `test_client_game_plays_over_network`** может скрыть баг потери одиночного нажатия →
  это отдельный риск игры (не A10), записан в refinement; тест теперь явно жмёт огонь, как игрок.

## Migration Plan

1. Замерить все тесты; записать таблицу и распределение по файлам.
2. Зарегистрировать маркеры, пометить `slow`, добавить `fast`-hook; измерить быстрый набор, при
   необходимости пометить ещё.
3. Добавить `duel/protocols.py`, аннотации и `tests/test_protocols.py`; проверить `isinstance`.
4. Добавить `tests/test_imports.py` и циклы.
5. Добавить `pytest-xdist` в dev-группу, исправить `free_udp_port`, обновить CI и RUNBOOK.
6. pyflakes → быстрый набор → отпечаток → полный прогон; затем refinement и архив изменения.
7. Откат — revert коммита шага; поведение игры не менялось, данные и `PROTO` не трогались.
