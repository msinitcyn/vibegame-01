# Design

## Context

См. `proposal.md` — Why. После A11-2c `Game` держит `seat_ctl`/`away`/`admin`/`recent`/
`addon_screens`, но `ChatMixin` — самая большая оставшаяся примесь: 39 методов и состояние чата,
консоли и тестовых команд. Миксин читает и пишет не только свои поля, но и сеть, матч, настройки,
повтор, паузу, зажатые клавиши и уведомления. Ограничения: зелёный отпечаток, неизменный `PROTO`,
общая фикстура `game`, браузерный цикл без потоков, три входа консоли и формат сетевых сообщений.

## Goals / Non-Goals

**Goals:**

- Убрать `ChatMixin` из MRO `Game`; держать `game.chat`.
- Перенести состояние чата, консоли и тестовых команд в объект.
- Сделать зависимости явными через узкий `ChatContext`; изменяемые значения — колбэками.
- Сохранить три входа консоли и все точки вызова (ввод, колесо, рисование, сеть).
- Не менять поведение, тексты, вид, сетевые сообщения, форматы и баланс.

**Non-Goals:**

- Не менять чат лобби (`lobby_chat_*` в `client_lobby.py`/`screens_net.py`).
- Не менять тестовые команды по смыслу, `testcmd.py`, серверный `test_mode`.
- Не менять таблицу экранов (`Screen.draw`/`key` — строки) — это A12.
- Не переносить оставшиеся миксины (`Lobby`/`NetClient`/`Menus`/`Input`) — следующие части A11-2.

## Decisions

### `ChatContext` — узкий API приложения

`duel/client_chat.py` получает класс `ChatContext`:

```python
ChatContext(app, net_session, session, away, screen_stack, settings_view, held,
            common_keys, net_stats, test_bot, mates, warm_bot, rec,
            apply_keys, pause_key_p, server_can, set_language, my_net_stats,
            net_match, watching, player_label, side_color)
```

Первые семь — стабильные объекты (`app`, `net_session`, `session`, `away`, `screen_stack`,
`settings_view`, `held`). Остальные — колбэки, потому что их значения меняются у `Game`:
`common_keys` пересобирается `apply_keys`, `net_stats` приходит от сервера, `test_bot`/`mates`/
`warm_bot` меняются при старте партии, `watching`/`net_match`/`my_net_stats` зависят от сети,
`rec` создаёт запись повтора, `player_label`/`side_color` читают снимок/сеть, `apply_keys`/
`pause_key_p`/`server_can`/`set_language` живут в других миксинах. `Chat` не хранит `Game`.

### `Chat` — состояние и методы

Класс остаётся в `duel/client_chat.py`. Состояние — поля объекта (было в `Game.__dict__`):

| Было | Стало |
|---|---|
| `chat_typing` | `typing` |
| `chat_text` | `text` |
| `chat_swallow` | `swallow` |
| `chat_lines` | `lines` |
| `console` | `console` |
| `console_scroll` | `console_scroll` |
| `console_hist` | `history` |
| `console_hist_i` | `history_i` |
| `show_netstats` | `show_netstats` |

Методы: `key_code`, `hint_keys`, `reset`, `shown`, `menu_key`, `key`, `wheel`, `send`, `typed`,
`command`, `system`, `received`, `draw`, `line_images`, `draw_console`, `draw_netstats`,
`draw_bubbles`, `can_chat`, `can_console`, `local_test`, `has_bots`, `test_context`, `test_pids`,
`test_bot_pids`, `test_targets`, `test_target_label`, `test_mode_on`, `test_mode_cmd`, `local_bots`,
`test_give`, `test_ammo`, `test_hp`, `test_money`, `test_bot_cmd`, `test_send`, `console_get`,
`console_set`, `settings_applied`, `console_scroll_by`.

Тела методов переносятся дословно; `self.<зависимость>` становится `self.ctx.<зависимость>`,
`self.<состояние>` — полем объекта. Порядок разбора клавиш, `chat_swallow`, первые символы после
`~`/T, ответы команд, история на 50 строк, прокрутка и `ui`-порядок не меняются.

### Проводка

`Game.__init__` создаёт `self.chat = Chat(ChatContext(...))` после `away` (к этому моменту есть
`session`/`app`/`screen_stack`/`settings_view`/`held`); `self.chat.reset()` заменяет
`self.chat_reset()`. Поля `console_hist*` и `show_netstats` из `Game.__init__` убираются.

Точки вызова:

- `client_input`: `menu_console_key` → `chat.menu_key`, `chat_key` → `chat.key`,
  `chat_typing` → `chat.typing`, `chat_type` → `chat.typed`;
- `game.on_event` (колесо) → `chat.wheel`;
- `screen_table` (консоль вне партии) → `chat.console`/`chat.typing`/`chat.draw_console`;
- `screens`/`screens_net` → `chat.hint_keys`, `chat.can_chat`, `chat.draw`;
- `client_net` → `chat.typing`, `chat.received`, `chat.reset`;
- `client_lobby` (`start_warmup`) → `chat.system`, `chat.hint_keys`;
- `game.start` → `chat.system`, `chat.hint_keys`.

### Сброс состояния

`Chat.reset()` повторяет `chat_reset`: поле ввода, текст, `swallow`, история, консоль, прокрутка и
`history_i`. `Game.__init__`, `leave_net` и тесты зовут `chat.reset()`. Общая фикстура `game` не
получит состояния прошлого теста; сторож проверяет, что старых имён нет в `Game.__dict__`.

### Тесты и сторож

`tests/test_chat.py`, `test_testcmd.py`, `test_range_overlay.py`, `test_net_menu.py`,
`test_net_pause.py`, `test_compat.py`, `test_replay.py` переводятся на `game.chat.*`;
`tests/test_client_objects.py` проверяет отсутствие `ChatMixin` в MRO, экземпляр `Chat`, отсутствие
его состояния в `Game.__dict__`. Сценарии чата, консоли и команд не переписываются по смыслу.

## Risks / Trade-offs

- [Много зависимостей] → `ChatContext` с колбэками; объект не знает `Game`, но конструктор
  длинный. Это цена того, что чат трогает почти всё приложение.
- [Колбэки захвачены на `Game.__init__`] → `Game` не подменяет `net_match`/`rec`/`player_label`;
  если тест подменит, изменение не увидится. В текущих тестах такой подмены нет.
- [Три входа консоли легко разъедутся] → все три перечислены в задачах и покрыты
  `test_range_overlay` (меню), `test_testcmd` (партия), `test_chat` (чат); колесо — в `test_testcmd`.
- [Общая фикстура `game`] → `Chat.reset()` вызывается там же, где раньше `chat_reset`.
- [Браузер] → в объекте нет потоков и блокирующих ожиданий; чат лобби не тронут.

## Migration Plan

1. Создать `ChatContext` и `Chat`, перевести `Game` и все точки вызова; быстрый набор.
2. Перевести тесты, расширить сторож; быстрый набор.
3. pyflakes, отпечаток, полный прогон.
4. Обновить план (доска, метрики, Refinement), A11 и очередь; отчёт пользователю.
5. Откат — revert правок; данные и форматы не меняются.
