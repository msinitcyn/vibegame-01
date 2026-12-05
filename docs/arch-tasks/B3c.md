# B3c. `ScreenContext` — экраны получают контекст, а не весь `Game` — **все части сделаны (2026-12-05)**

> Создано после B3b (2026-12-04). `Game` уже фасад для партии (`Session`), окна (`App`), сети
> (`NetSession`), кадра (`PlayView`) и текущего экрана (`ScreenStack`), но экраны по-прежнему читают
> `Game` целиком. Это последний крупный остаток `A5b` — делать по одному экрану.

**Зависит от:** B3b. **Изменение OpenSpec:** `screen-context` (на первую группу экранов).
**Спека:** `client`.

## Зачем

`Game` — 830 строк и 12 миксинов; экранные методы читают десятки полей `Game` и вызывают его же
хелперы. Из-за этого новый экран снова тянет весь `Game`. Нужен узкий контекст, который переживёт
разделение приложения на модули (`client/screens/*` в целевой архитектуре).

## Шаги (первая группа — 2–3 простых экрана)

1. `duel/screen_context.py`: `ScreenContext` — `session`, `app`, `net_session`, `play_view` и
   `screen_stack`; для совместимости — `game` (сначала), чтобы непереведённые экраны работали.
2. `Game.context` — свойство, собирающее контекст из готовых объектов.
3. Перевести на контекст **простые экраны без собственного состояния**: `crash_ask`, `lang_pick`,
   `update` (или `help`). Их методы получают `ctx` вместо `self`; `Screen` в `screen_table.py`
   получает признак «метод принимает ctx» (или отдельный словарь фабрик).
4. Тесты: экран работает через контекст; `Game.state` и переходы те же; `Game` не читается внутри
   переведённых методов.
5. Следующие группы — настройки/клавиши, повторы/недавние, лобби/сеть, выбор героев — отдельными
   изменениями, по одному-два экрана.

**Готово (для первой группы):** переведённые экраны не читают `Game` (кроме `ctx.game` в
непереведённых местах); поведение и вид те же; отпечаток и полный прогон зелёные.

**Итог части 1 (2026-12-04):** `duel/screen_context.py` (`ScreenContext`, `screen_context`): session,
app, net_session, play_view, screen_stack, временный `game`; делегаты `hit`/`hovered`/`button`/`wrap`.
`Game.context` — свойство. `duel/screen_crash_ask.py` (`draw`/`key`/`answer`) — логика экрана
«Отправлять отчёты?» вынесена из `Game`; `Game.draw_crash_ask`/`crash_ask_key`/`crash_answer` —
делегаты, таблица `SCREENS` не менялась. Тесты `tests/test_screen_context.py` (4). Метрики:
`duel/` +75 (`screen_context.py` 40, `screen_crash_ask.py` 42, `game.py` 830→836); тесты +4; полный
прогон — 1219 passed, 2 skipped, 403.13 с.

**Итог части 2 (2026-12-04):** `duel/screen_lang_pick.py` (`LangPick`: индекс, возврат, ролик;
`draw`/`key`/`choose`) и `duel/screen_update.py` (`draw`/`key`); `Game.lang_pick`, делегаты
`open_lang_pick`/`lang_order`/`choose_lang`/`lang_pick_key`/`draw_lang_pick`/`draw_update`/`update_key`;
`ScreenContext.apply_keys`/`start_intro`; `update_frame` (установка) остался в `Game`. Тесты —
существующие `test_first_start`/`test_update`/`test_mouse_ui` через делегаты. Метрики: `duel/` +74
(`screen_lang_pick.py` 72, `screen_update.py` 53, `game.py` 836→838); тесты 1221; полный прогон —
1219 passed, 2 skipped, 406.07 с.

**Итог части 3 (2026-12-04):** `duel/settings_view.py` (`SettingsView`, `KeysView`, `view_property`);
десять полей настроек/клавиш ушли с `Game` в объекты, `Game` — адаптеры; `settings_rows` — динамическое
свойство над `SettingsView.rows`. Сами экраны `draw_settings`/`settings_key`/`draw_keys`/`keys_key`
пока в `Game` — их перевод на контекст следующий. Тесты `tests/test_settings_view.py` (5). Метрики:
`duel/` +65 (`settings_view.py` 43, `game.py` 838→860); тесты +5; полный прогон — 1224 passed, 2 skipped, 409.79 с.

**Итог части 4 (2026-12-04):** `duel/screen_settings.py` (`draw`/`key`/`click`) и
`duel/screen_keys.py` (`open_screen`/`draw`/`key`/`pick` + хелперы) — экраны настроек и клавиш на
`ScreenContext`; `Game` — делегаты, `KEY_ROWS` оставлен для тестов; `ScreenContext` получил делегаты
действий. Метрики: `duel/` +123 (`screen_settings.py` 199, `screen_keys.py` 179); тесты 1226; полный
прогон — 1224 passed, 2 skipped, 414.60 с.

**Итог части 5 (2026-12-05):** `duel/screen_replays.py` (список, папки, `key`/`click`, общий
`draw_row`) и `duel/screen_recent.py` (список, вкладки, `key`/`wheel`/`click`, `rows`/`players`);
`Game` — делегаты; `ScreenContext` получил свойства/делегаты повторов и «Последних игр», `ctx.game`
заменён приватным `_game`. Тесты `test_replays_menu`/`test_recent_games` без изменений; быстрый
набор 1093 passed, 1 skipped.

**Итог частей 6–7 (2026-12-05):** остальные экраны (меню, справка, выбор героев, лобби/сеть,
аддоны, админ) получают `ScreenContext` через `screen_method`: метод, вызванный у `Game`, подменяет
`self` на `game.context`. Поля экранов перечислены в контексте явными свойствами (`_forward`),
экранные хелперы — в белом списке `_SCREEN_METHODS`/`_SCREEN_STATIC_METHODS`; `ctx.game` нет.
`self.__dict__` экранных кэшей заменён на `self.memo`. **Отклонение от плана:** код экранов пока
остаётся в миксинах — его перенос в объекты/модули делает A11-2 (и A12 для отрисовки партии), а не
B3c; это позволило не переписывать 2000 строк экранов вслепую. Ролик (`movie_frame`) остаётся
на `Game`: это не экран меню, он передаёт себя в `Movie.render`; в остаток B3c не входил.

**Итог части 8 (2026-12-05):** `duel/ui/screen.py` (`ScreenUI`: `hits`, `hit`/`hovered`/`button`/
`back_button`/`wrap`), `Game.ui`, `Game.hits` — свойство; `hit`/`hovered`/`button`/`wrap` убраны из
`ScreensMixin`; экраны и отрисовка партии зовут `self.ui.*`; `movie_pick` подменяет `game.ui`.
`Updater` и `update_frame` переехали в `App`; `Game.updater` — `app_property`, `Game.update_frame` —
делегат. Новый тест-сторож: `Game` больше не имеет `hit`/`hovered`/`button`/`wrap`, `game.hits is
game.ui.hits`.

**Осталось:** ничего. B3c закрыт 2026-12-05; следующий шаг — A11 (`docs/arch-tasks/A11.md`).

**Не делать:** не переписывать все экраны сразу; не менять вид, меню, клавиши, сеть и правила.

## После B3c

`A5b` закрыт: экраны получают контекст, `ctx.game` нет, UI-хелперы и `Updater` вынесены. Дальше —
`A11` (`docs/arch-tasks/A11.md`): убрать адаптеры-свойства, затем миксины; отрисовка партии — A12.
