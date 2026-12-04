# Design

## Context

`Game` — точка сборки приложения: 876 строк, 12 миксинов (`ScreensMixin`, `NetClientMixin`,
`LobbyMixin`, `MenusMixin`, `InputMixin`, `ChatMixin`, `AddonsMixin`, `RecentMixin`, `AdminMixin`,
`SeatsMixin`, `AwayMixin`, `ScreenFrames`). Все они делят один `self`; по AST (`tools/attr_map.py`)
в `Game` и миксинах 256 полей состояния, 127 из них создаются в `Game.__init__`, а 107 пишутся более
чем из одного класса. `duel/match.py` от этого уже не зависит: A1–A4 вынесли геометрию, инвентарь,
кодек команд и жизненный цикл партии.

См. `proposal.md` — Why. Полная карта полей:
`.venv/bin/python tools/attr_map.py` (Markdown) или `--tsv`/`--attr snap`.

## Goals / Non-Goals

**Goals:**

- Зафиксировать карту владения: какие поля `self.*` есть, кто их пишет и кто читает, к какому
  владельцу они относятся.
- Выделить `Session` — один объект для текущей партии: матч, снимок, пауза, повтор.
- Оставить `Game` фасадом: `main.py`, `web/main.py` и тесты, создающие `Game`, не меняются;
  старые поля — свойства-адаптеры.
- Строить геометрию кадра до обработки событий и не читать layout прошлого кадра при hit-testing.

**Non-Goals:**

- Не переносить окно, главный цикл и звук в `App` — это `A5b`.
- Не переносить сеть и лобби в `NetSession` — это `A5b` (53 записи в `NetClientMixin`).
- Не вводить `ScreenStack`/роутер и не заставлять экраны принимать `Session` — это `A5b`.
- Не переписывать экраны и меню, не менять их вид и поведение.
- Не менять правила, снимок, команды, реплеи и `PROTO`.

## Инвентаризация: кто владеет состоянием

### Таблица 1. Миксины и их вклад в общее состояние

Счёт — по AST-карте: `writes` — поля, которые класс присваивает, `reads` — которые читает
(методы и `__dict__` отфильтрованы).

| Класс | Файл | Методов | Пишет полей | Читает полей |
|---|---|---:|---:|---:|
| `Game` | `duel/game.py` | 51 | 148 | 46 |
| `ScreensMixin` | `duel/screens.py` | 52 | 7 | 34 |
| `MenuScreensMixin` | `duel/screens_menus.py` | 41 | 5 | 29 |
| `NetScreensMixin` | `duel/screens_net.py` | 22 | 3 | 39 |
| `InputMixin` | `duel/client_input.py` | 42 | 22 | 48 |
| `MenusMixin` | `duel/client_menus.py` | 78 | 44 | 40 |
| `LobbyMixin` | `duel/client_lobby.py` | 51 | 51 | 44 |
| `NetClientMixin` | `duel/client_net.py` | 23 | 53 | 30 |
| `ChatMixin` | `duel/client_chat.py` | 33 | 11 | 29 |
| `SeatsMixin` | `duel/client_seats.py` | 15 | 8 | 11 |
| `RecentMixin` | `duel/client_recent.py` | 9 | 7 | 14 |
| `AdminMixin` | `duel/client_admin.py` | 10 | 8 | 13 |
| `AddonsMixin` | `duel/client_addons.py` | 20 | 12 | 18 |
| `AwayMixin` | `duel/client_away.py` | 11 | 2 | 8 |
| `ScreenFrames` | `duel/screen_table.py` | 4 | 0 | 4 |

### Таблица 2. Группы состояния и целевой владелец

| Группа | Ключевые поля | Кто пишет сейчас | Владелец по плану |
|---|---|---|---|
| Окно, устройства, звук | `screen`, `fullscreen`, `focused`, `clock`, `audio`, `settings`, `font`, `measure_font`, `small`, `tiny`, `tiny_text`, `big`, `pads`, `held`, `mouse_captured`, `mouse_pos`, `ui_mouse`, `hover_from`, `walk_*`, `armed`, `aim_source`, `aim_reset`, `stick_aim`, `drag_item`, `item_hover`, `shaker`, `updater` | `Game`, `InputMixin`, `MenusMixin` | `App` (+ `Input`) — A5b |
| Партия | `match`, `snap`, `paused`, `replay`, `replay_speed`, `replay_paused`, `replay_acc`, `replay_back`, `recorder`, `rec_match`, `start_hp`, `lives`, `mode`, `heroes`, `seats`, `seat_bots`, `test_bot`, `mates`, `countdown`, `net_countdown`, `time_acc`, `pending`, `popups`, `win_time`, `go_flash`, `pick_field`, `death_seen` | `Game`, `InputMixin`, `LobbyMixin`, `NetClientMixin`, `MenusMixin` | `Session` — ядро в этом шаге; `pending`/`countdown`/`popups` — A5b |
| Сеть и лобби | `net`, `me`, `warmup`, `net_*` (`waiting`, `seats`, `phase`, `paused`, `hold`, `menus`, `pauses`, `can_hold`, `countdown`, `room`, `spectators`, `addr`, `token`, `end`, `test_mode`), `lobby_*`, `finder`, `incoming`, `outgoing`, `seeking`, `host_server`, `address`, `join_*`, `reconnect_*`, `net_port`, `discovery_port` | `Game`, `LobbyMixin`, `NetClientMixin`, `AwayMixin` | `NetSession` — A5b |
| Экраны и меню | `state`, `menu`, `menu_index`, `menu_message`, `settings_*`, `main_rows`, `advanced_rows`, `keys_*`, `lang_*`, `help_*`, `replay_list`, `replay_index`, `replay_back`, `replay_folders`, `recent_*`, `addon_*`, `movie`, `movie_back`, `demo_snap`, `sound_demo`, `watching`, `pick*`, `admin_*`, `acc_*`, `entry_*`, `seat_*`, `toast`, `notice_until`, `hits`, `layout` | почти все миксины и `ScreensMixin` | `ScreenStack`/`Screen` — A5b |
| Чат и статистика | `chat_*`, `console_hist`, `console_hist_i`, `show_netstats`, `net_log*` | `ChatMixin`, `Game`, `NetClientMixin` | `Screen` (чат) — A5b |
| Аккаунт и свой сервер | `server_db`, `account_user`, `account_admin` | `Game`, `LobbyMixin` | `App`/`ServerLink` — A5b |

### Таблица 3. Поля, которые пишут несколько классов (главный риск)

| Поле | Пишут | Читают |
|---|---|---|
| `state` | `Game`, `Input`, `Lobby`, `Menus`, `NetClient`, `Recent`, `Admin`, `Addons`, `Away` | все экранные миксины |
| `snap` | `Game`, `Lobby`, `NetClient` | `Game`, `Input`, `Menus`, `Chat`, `Lobby`, `Screens` |
| `match` | `Game`, `Lobby` | `Game`, `Input`, `Lobby`, `Chat` |
| `paused` | `Game`, `Input` | `Game`, `Input`, `NetClient`, `Screens` |
| `replay` | `Game`, `Menus` | `Game`, `Menus`, `Chat`, `Screens` |
| `pending` | `Game`, `Lobby`, `NetClient` | `Game`, `Input`, `Lobby`, `Menus`, `NetClient` |
| `countdown` | `Game`, `Input`, `Lobby` | `Game` |
| `win_time` | `Game`, `Lobby`, `Menus` | `Game`, `Input`, `Lobby`, `Screens` |
| `popups` | `Game`, `Lobby`, `Menus` | `Game`, `Screens` |
| `net` | `Game`, `NetClient` | `Game`, `Input`, `Chat`, `NetClient`, `NetScreens`, `Screens` |
| `warmup` | `Game`, `Lobby`, `NetClient` | `Game`, `Input`, `Chat`, `Lobby`, `NetClient`, `ScreenFrames` |
| `settings_index` | `Game`, `Input`, `Menus`, `MenuScreens` | `Input`, `Menus`, `MenuScreens` |

Вывод: один `Session` на партию убирает четыре самых «горячих» поля (`match`, `snap`, `paused`,
`replay`) из общего пространства имён. Сеть, экраны и цикл — следующие по величине, но их нельзя
трогать в одном шаге с партией: `NetClientMixin` пишет 53 поля, `LobbyMixin` — 51.

## Decisions

### Решение 1: `Session` — владелец партии, `Game` — фасад на свойствах

`duel/session.py`:

```python
class Session:
    match, snap, paused            # партия, её снимок и пауза
    replay, replay_speed, replay_paused, replay_acc, replay_back
    recorder, rec_match            # запись повтора текущей партии
    def attach(match)              # сделать матч текущим и сразу снять снимок
    def refresh()                  # переснять снимок с текущего матча
    def step(commands, dt)         # такт партии + новый снимок, вернуть события
```

`Game.__init__` создаёт `self.session = Session()` до первого обращения к партии. Поля партии на
`Game` — свойства `session_property(name)`: геттер и сеттер читают/пишут единственное место. Список
адаптеров: `match`, `snap`, `paused`, `replay`, `replay_speed`, `replay_paused`, `replay_acc`,
`replay_back`, `recorder`, `rec_match`.

Почему не заменить все `self.match` на `self.session.match`: это более 200 правок в 12 файлах, шум в
диффе и потеря совместимости с тестами, которые читают `game.match` (205 обращений в `tests/`).
Почему не `Session`-миксин: это 13-й миксин в том же пространстве имён — та же проблема, только с
новым именем. Почему не `__getattr__`: опечатка в имени поля должна падать, а не молча создавать
второй источник истины.

`Game.refresh_snap()` остаётся публичным (его зовут `client_lobby`) и делегирует `session.refresh()`;
`Game.update()` зовёт `session.step(commands, dt)` вместо пары `match.step` + `refresh_snap`.

### Решение 2: сеть, цикл и попапы — не в этом шаге

`pending`, `countdown`, `time_acc` — состояние цикла и очереди ввода; `popups`, `win_time`,
`go_flash`, `death_seen`, `pick_field` — состояние показа партии. Их место — `App`/`MatchRunner`/
экран, а не `Session` с матчем. Переносить их вместе с сетью в тот же шаг — значит смешать четыре
владельца и потерять главную проверку шага. Они перечислены в `A5b.md` с порядком переноса.

### Решение 3: геометрия кадра строится до ввода

`Game.frame()` строит `self.layout` сразу после `collect_garbage()` и **до**
`pygame.event.get()`. `draw()` по-прежнему пересобирает layout после `update()` — матч мог шагнуть
внутри кадра. Сборка стоит 0.07 мс (замер на 1×1, 300 повторов), то есть две сборки на кадр
незаметны рядом с отрисовкой (3.7 мс).

`item_at`, `status_at` и `pick_field_click` читают `ensure_layout()`, а не `self.layout` напрямую:
если ввод позвали без кадра (тест, будущий экран), геометрия построится по текущему снимку, а не
останется от прошлого. Пиксели и зоны клика не меняются — меняется только порядок и владелец.

Альтернатива — передавать layout параметром в каждый обработчик — отклонена: это переписало бы
`InputMixin` целиком, а выгода та же.

## Risks / Trade-offs

- **Свойства-адаптеры** добавляют слой между `Game` и `Session`; забытое поле не попадёт в `Session`.
  Смягчение: список адаптеров — явный, тест `tests/test_session.py` сверяет каждый.
- **`hasattr` изменился:** `hasattr(game, "replay")` теперь истинно всегда (`Session.replay = None`).
  Проверено: код спрашивает `if self.replay:`/`getattr(..., None)`, а не наличие атрибута.
- **`self.__dict__`:** `death_seen` остаётся на `Game` (его читают через `__dict__` в
  `death_clock`/`death_shown`), поэтому в `Session` не переезжает.
- **Двойная сборка layout** на кадр: 0.07 мс; при 60 fps это ~0.4 % бюджета кадра.
- **Тесты, которые создают `Game` без `restart()`:** `Session.snap` — пустой словарь, `match` — None;
  `build_frame_layout` на пустом снимке даёт пустые списки, как и раньше при `snap = {}`.

## Migration Plan

Один шаг, без миграции данных. Откат — revert коммита: `Session` и адаптеры не меняют формат снимка,
команд, реплеев и `PROTO`. `main.py`, `web/main.py` и тесты не правятся.

## Open Questions

- Нужен ли `paused` в `Session` или это состояние `App`? Оставлено в `Session`: пауза относится к
  партии и не переживает выход из неё. Пересмотреть в `A5b`, когда появится цикл.
- Нужен ли `Session.step()` или такт должен вести `MatchRunner`? Пока один вызов `match.step` +
  снимок; вопрос `A5b`.
