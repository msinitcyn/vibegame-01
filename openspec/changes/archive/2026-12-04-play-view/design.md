# Design

## Context

`Game` держит восемь полей кадра: `pending`, `countdown`, `time_acc`, `popups`, `win_time`,
`go_flash`, `pick_field`, `death_seen`. Они меняются в `restart`/`start`/`count_down`/повторе и
читаются вводом и отрисовкой. Это последний крупный клубок данных перед контекстом экранов (`B3c`).

## Goals / Non-Goals

**Goals:**

- `PlayView` — один владелец состояния кадра партии.
- `Game.pending`/`countdown`/`popups`/… — свойства-адаптеры; ввод, меню и повтор не переписываются.
- `death_clock`/`death_shown` перестают использовать `self.__dict__` для `death_seen`.
- Поведение отсчёта, паузы, попапов, повтора и анимации гибели не меняется.

**Non-Goals:**

- Не трогать `Session`, `App`, `NetSession`, `ScreenStack`.
- Не менять снимок, команды, реплеи и `PROTO`.
- Не переносить экраны на контекст — это `B3c`.

## Решение 1: состав `PlayView`

```python
class PlayView:
    pending: dict        # команды до следующего такта
    countdown: float     # отсчёт перед локальной партией
    time_acc: float      # накопленное время кадров (фиксированный такт)
    popups: list         # [текст, x, y, время, цвет]
    win_time: int        # тики показа победителя
    go_flash: float      # «В бой!»
    pick_field: dict     # выбранная карточка героя
    death_seen: dict     # тики гибели для анимации духа
```

`PlayView` — чистые данные без pygame. Конструктор задаёт те же значения по умолчанию, что были в
`Game`/`restart`.

### Решение 2: адаптеры, а не замена имён

`play_view_property(name)` — геттер/сеттер в `self.play_view`; 8 объявлений в `Game`. Замена
`self.pending` на `self.play_view.pending` в 44 местах — шум и потеря совместимости с тестами,
которые читают `game.pending`/`game.popups`.

### Решение 3: `death_seen` без `__dict__`

`death_clock`/`death_shown` использовали `self.__dict__.setdefault("death_seen", {})`; теперь поле
живёт в `PlayView`, и функции читают `self.death_seen` (адаптер). Это единственное место, где
пришлось поправить код, а не только добавить свойства.

## Risks / Trade-offs

- **`pending` — горячее поле** (44 обращения): каждое чтение теперь через свойство; накладные
  расходы незаметны, но новый код должен идти через `PlayView`.
- **`pick_field` раньше создавался лениво** в `refresh_snap`; теперь есть всегда пустой словарь —
  поведение экранов то же.
- **`death_seen`** больше не лежит в `Game.__dict__`; тесты, которые туда лазили, обновлены (их нет).

## Migration Plan

Один коммит, откат — revert. Форматы не меняются.

## Open Questions

Нет.
