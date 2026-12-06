# Design

## Context

См. `proposal.md`. `ScreenContext._SCREEN_METHODS` уже умеет отдавать методы экранов; нужно
убрать их из MRO `Game` и оставить один диспетчер.

## Decisions

- `duel/ui/menus.py:MenuScreens(ctx)` и `duel/ui/net.py:NetScreens(ctx)` — тела перенесены дословно,
  `@screen_method` снят, неизвестные имена пересылаются в контекст (`__getattr__/__setattr__`).
- `duel/screens.py:screen_methods(game, name)` перебирает `PlayUI`/`MenuScreens`/`NetScreens` и
  создаёт объект с `game.context`.
- `Game.__getattr__` зовёт диспетчер; `ScreensMixin` удалён.
- `ScreenContext.__getattr__` для `_SCREEN_METHODS` возвращает `getattr(self._game, name)` — это
  проходит через `Game.__getattr__`.
- Старые модули — реэкспорты (`MenuScreensMixin = MenuScreens`), чтобы не ломать возможные импорты.

## Risks

- [`__getattr__` скрывает опечатки] → явный `AttributeError` диспетчера.
- [Каждый точечный вызов создаёт объект] → дешёво; внутри кадра один объект.
- [Реэкспорты старых имён] → удалить при A13-3, если не используются.
