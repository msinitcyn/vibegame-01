# Design

## Context

`Game.__init__` сам грузит настройки, включает звук, создаёт окно и шрифты, а `toggle_fullscreen`
(~40 строк с запасными путями) и циклы `run`/`run_web` живут в `game.py`. После A5 партия вынесена в
`Session`, поэтому окно и звук — следующий очевидный владелец. См. `proposal.md`.

## Goals / Non-Goals

**Goals:**

- `App` — единственный владелец окна, режима экрана, часов, звука, настроек и шрифтов.
- `App` запускает главный и браузерный цикл; `Game` отдаёт кадр и делает своё закрытие.
- `Game.settings`/`screen`/`audio`/… и `Game.toggle_fullscreen()` остаются доступными как адаптеры,
  чтобы экраны, ввод и тесты не переписывались.
- F11 и запасные пути (`software_mode`, пересоздание окна, `sdl_window`) — без изменения поведения.

**Non-Goals:**

- Не переносить `Session`, сеть, экраны, ввод (`pads`, `held`), `pending`/`countdown`/`popups`.
- Не менять вид, настройки, звук, порядок кадров и закрытие сети/сервера.
- Не трогать `main.py`, `web/main.py`, снимок, команды, `PROTO`.

## Decisions

### Решение 1: `App` владеет окном и циклом, `Game` — кадром и закрытием

`duel/app.py`:

```python
class App:
    settings, audio, screen, fullscreen, clock, font, measure_font, small, tiny, tiny_text, big
    def toggle_fullscreen(); def sdl_window(); def window_fullscreen(on); def software_mode(flags)
    def run(frame)          # while frame(): pass
    async def run_web(frame)  # while frame(): await asyncio.sleep(0)
```

`App.__init__(windowed)` повторяет нынешний блок `Game.__init__` один в один: `pygame.init`,
`settings.load`, `set_lang`, `Audio` + громкости, заголовок и значок, `set_mode`, курсор, часы,
шрифты. `Game.__init__` оставляет `gc.disable()`, создание `Session` и `App`, затем прежние поля.

`Game.run`:

```python
try:
    self.start_update_check()
    self.app.run(self.frame)
finally:
    ...закрыть сеть и свой сервер...
```

`Game.run_web` — `await self.app.run_web(self.frame)` в таком же `try/finally`. Закрытие сети и
сервера остаётся в `Game`: `App` не должен знать о `net`/`lobby_conn`/`host_server`.

Альтернатива — `App` владеет и закрытием — отклонена: это вернуло бы сеть в окно.

### Решение 2: адаптеры-свойства, методы F11 — в `App`

`Game.settings`, `audio`, `screen`, `fullscreen`, `clock`, `font`, `measure_font`, `small`, `tiny`,
`tiny_text`, `big` — свойства `app_property(name)` (геттер и сеттер в `self.app`). Это нужно, потому
что `screens.py` временно подменяет `self.screen` на большой сурфейс 2×2, а тесты подменяют `font`,
`small` и `settings` — все они должны писать в одно место.

`toggle_fullscreen`, `sdl_window`, `window_fullscreen`, `software_mode` переезжают в `App` целиком.
`Game.toggle_fullscreen` удаляется, `InputMixin.on_key` вызывает `self.app.toggle_fullscreen()`.
Тесты F11 (`tests/test_controls.py`) патчат `game.app.window_fullscreen` и зовут `game.app.sdl_window()`
— проверяемое поведение то же, меняется только владелец. Альтернатива — оставить методы на `Game` —
отклонена: тогда `App` стал бы просто мешком данных, а F11 продолжал бы знать о `Game`.

### Решение 3: что остаётся на `Game`

`pygame.display.flip = self.show_frame` (кадр меню с уведомлением), `gc.disable()`/`collect_garbage`,
`self.held`/`self.pads` (ввод), `shaker`, `addons`, `session`. Это следующий шаг (`B3`), не `B1`.

## Risks / Trade-offs

- **Тесты F11** патчат методы `Game`; их цели меняются на `game.app`. Поведение и проверки — те же.
- **`_sdl_window`/`_sdl_renderer`** теперь в `App.__dict__`; тест, который их чистит, обновляется.
- **Два `pygame.init()`?** Нет: `App` вызывает один раз, `Game` больше не вызывает.
- **Цикл**: `Game.main_loop` исчезает; `run` вызывает `App.run(self.frame)`. Если внешний код зовёт
  `main_loop`, он сломается — проверено, что зовёт только `run`.
- **`Game` стал меньше**, но адаптеры добавляют строки; выигрыш — в `app.py` и в том, что окно больше
  не в `Game`.

## Migration Plan

Один шаг, без миграции данных. Откат — revert коммита. `main.py`/`web/main.py` не меняются.

## Open Questions

- Нужен ли `App.shutdown()` (закрыть звук/окно) или этим по-прежнему занимается `main.py`? Пока нет:
  `main.py` вызывает `pygame.quit()` после `run()`.
- Должен ли `App` владеть `pads`/`held`? Нет, это ввод (`B3`).
