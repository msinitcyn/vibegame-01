# Proposal

## Why

A12-2 переносит отрисовку партии из `screens.py` в `duel/ui/`; отпечаток правил картинку не ловит.
До переноса нужен сторож: байтовые хеши кадров для типовых сцен. Это первая часть A12-2
(правило очереди: пункт больше одного захода); вторая часть — сам перенос.

## What Changes

- `tests/test_ui_frames.py` и `tests/data/ui_frames.json`: 5 сцен — HUD 1×1, HUD 2×2, магазин с
  подсказкой, пауза, предпросмотр артефакта в руке.
- Время замораживается (`pygame.time.get_ticks`), мышь и снимок заданы явно; кадр рисуется в
  dummy-видео, хеш — `sha256(pygame.image.tobytes(screen, "RGB"))`.
- Тест сравнивает текущий кадр с эталоном; пересохранение — только осознанно:
  `UI_FRAMES_SAVE=1 pytest -q tests/test_ui_frames.py`.
- Продакшн-код не меняется; `screens.py` пока не трогается.

## Capabilities

### New Capabilities

Нет.

### Modified Capabilities

- `client`: добавляется требование «Кадры отрисовки партии»: типовые кадры партии SHALL совпадать
  с эталонными байт-в-байт, пока отрисовка не меняется намеренно.

## Impact

- Тесты: новый `tests/test_ui_frames.py`, эталон `tests/data/ui_frames.json`.
- Документы: `docs/architecture-plan.md`, `docs/arch-tasks/A12.md`, `docs/queue/README.md`.
- Не затрагивается: код игры, правила, баланс, `PROTO`, сеть.
