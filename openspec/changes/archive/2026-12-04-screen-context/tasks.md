# Tasks

## 1. Контекст

- [x] 1.1 `duel/screen_context.py`: `ScreenContext` (session/app/net_session/play_view/screen_stack,
  временный `game`), делегаты `hit`/`hovered`/`button`/`wrap`
- [x] 1.2 `Game.context` — свойство; проверить, что контекст собирается после `Game.__init__`

## 2. Первый экран

- [x] 2.1 `duel/screen_crash_ask.py`: `draw(ctx)`, `key(ctx, sc)`, `answer(ctx, yes)`
- [x] 2.2 `Game.draw_crash_ask`/`crash_ask_key`/`crash_answer` — делегаты; таблица `SCREENS` не
  менялась

## 3. Тесты и проверки

- [x] 3.1 `tests/test_screen_context.py`: контекст, делегаты, отрисовка, ответ; `test_crash_reports`
- [x] 3.2 `pyflakes main.py duel tests tools` — чисто
- [x] 3.3 Отпечаток правил без пересохранения
- [x] 3.4 Полный `pytest -q` — зелёный
- [x] 3.5 `openspec validate screen-context --strict`

## 4. Документация

- [x] 4.1 Обновить `B3c.md` (первый экран сделан) и `docs/architecture-plan.md`
- [x] 4.2 Заархивировать изменение; `openspec validate --specs --strict`
