# Proposal

## Why

После частей 1–4 B3c и повторов/«Последних игр» на `ScreenContext` остались меню, справка, выбор
героев, лобби/сеть, аддоны и админ. Они по-прежнему читают десятки полей `Game`, поэтому A11 не
может убирать адаптеры: экраны — второй адрес состояния.

## What Changes

- `duel/screen_context.py`: декоратор `screen_method` — экранный метод, вызванный у `Game`, получает
  `ScreenContext`; явные свойства полей экранов и белый список экранных хелперов.
- `@screen_method` на экранных методах `MenuScreensMixin`, `NetScreensMixin`, `AddonsMixin`,
  `AdminMixin` и на клавишах/щелчках меню и лобби (`menu_key`, `help_key`, `pick_key`, `join_key`,
  `lobby_key`, `entry_key`, `entering_key`, `account_key`, `account_click`).
- `self.__dict__` в экранных кэшах заменён на `self.memo`; `Game.memo` — тот же словарь.
- Поля и действия, которые экран пока берёт у `Game`, перечислены в `ScreenContext` явно (свойства
  `_forward` и белый список методов); `ctx.game` по-прежнему отсутствует.

## Capabilities

### Modified Capabilities

- `client`: меню, справка, выбор героев, лобби/сеть, аддоны и админ SHALL получать `ScreenContext`.
  Вид, клавиши, порядок отрисовки и переходы MUST NOT меняться.

## Impact

- Правки `duel/screen_context.py`, `duel/screens_menus.py`, `duel/screens_net.py`,
  `duel/client_addons.py`, `duel/client_admin.py`, `duel/client_menus.py`, `duel/client_lobby.py`,
  `duel/game.py`.
- Код экранов остаётся в миксинах до A11-2/A12; это переходный слой, а не конечная архитектура.
- `PROTO`, снимок, команды, правила и повторы не затрагиваются.
