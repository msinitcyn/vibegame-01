# Design

## Context

`b1-fixes` пытался чинить масштаб через `Renderer.from_window(window)`, `logical_size` и
`set_viewport`. В pygame 2.6.1 `Renderer.from_window` — это «easy way to create a Renderer», то есть
**новый** рендерер. Внутренний рендерер `pygame.display` (`pg_renderer` в `src_c/display.c`) в Python
не отдаётся, поэтому изменения на новом рендерере ни на что не влияли.

`pygame.display.set_mode` в режиме SCALED создаёт рендерер сам и задаёт ему логический размер и
viewport. Из исходников это работало; в собранной игре на pygame 2.6.1 `set_mode` падал «failed to
create renderer» — поэтому для неё оставлено переключение окна SDL (как в `app-window`).

## Goals / Non-Goals

**Goals:**

- F11 из оконного запуска заполняет окно кадром без искажений.
- Из исходников используется пересоздание окна, в собранной игре на 2.6 — переключение окна SDL.
- Неудачные попытки не подменяют `screen` поверхностью чужого размера.

**Non-Goals:**

- Не трогать `pygame.display.toggle_fullscreen` (известные проблемы: поле в углу, падение в ролике).
- Не менять внутренности pygame и не использовать ctypes для `pg_renderer`.
- Не трогать правила, снимок, повторы, `PROTO`.

## Decisions

### Решение 1: порядок попыток зависит от сборки и версии pygame

```python
frozen = getattr(sys, "frozen", False)
if frozen and pygame.version.vernum >= (2, 6):
    attempts = [switch, recreate, plain_set_mode, software]
elif frozen:
    attempts = [recreate, switch, plain_set_mode, software]
else:
    attempts = [recreate, plain_set_mode, software]
```

`recreate` — `pygame.display.set_mode((WIDTH, HEIGHT), flags, display=display)`: новый рендерер SCALED
с правильным логическим размером. `switch` — `Window.set_fullscreen`/`set_windowed` без пересоздания
(сборка 2.6). `plain`/`software` — запасные варианты без `display=` и с программной отрисовкой.

Для исходников `switch` не используется: после неудачного `set_mode` он может вернуть поверхность
размером с окно, и кадр станет 1024×768 вместо 1000×724 (видно на dummy-драйвере).

### Решение 2: принимать только логическую поверхность

После каждой попытки проверяем `surf.get_size() == (WIDTH, HEIGHT)`. `SCALED` всегда отдаёт
логическую поверхность; другой размер — признак неудачной попытки (dummy после failed `set_mode`
отдаёт 1024×768). Если все попытки не дали логическую поверхность, остаётся прежний `screen`, а
`fullscreen` не меняется — лучше остаться в окне, чем рисовать в чужой буфер.

### Решение 3: убрать мёртвый код viewport

`Renderer.from_window`/`logical_size`/`set_viewport` из `window_fullscreen` удалены: они создавали
впечатление фикса, но не влияли на display. `window_fullscreen` теперь только переключает окно.

## Risks / Trade-offs

- **`set_mode` из исходников может упасть на экзотическом драйвере** — тогда F11 останется в прежнем
  режиме (с логом), но кадр не сломается. Пользователь сообщит, если это его случай.
- **Собранная игра на 2.6** по-прежнему использует переключение окна и может иметь старый дефект
  масштаба; сборка сейчас на 2.5, где пересоздание первое.
- **Курсор после `set_mode`** может сброситься — возвращаем перекрестие после успешной попытки.

## Migration Plan

Один коммит, откат — revert. Форматы и данные не меняются.

## Open Questions

- Подтвердит ли пользователь F11 на живом окне (X11/Wayland)? До этого изменение не архивируется.
