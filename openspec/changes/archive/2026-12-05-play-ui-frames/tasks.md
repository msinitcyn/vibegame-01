# Tasks

## 1. Сторож кадров

- [x] 1.1 `tests/test_ui_frames.py`: 5 сцен (HUD 1×1, HUD 2×2, магазин, пауза, предпросмотр), фиксированное время, явные мышь/снимок
- [x] 1.2 `tests/data/ui_frames.json`: эталонные хеши; повторный прогон стабилен
- [x] 1.3 Пересохранение — только `UI_FRAMES_SAVE=1`

## 2. Проверки

- [x] 2.1 `.venv/bin/python -m pytest -q tests/test_ui_frames.py` — зелёный дважды подряд
- [x] 2.2 pyflakes и полный прогон — зелёные

## 3. Документы и план

- [x] 3.1 `docs/architecture-plan.md`: доска/метрики, Refinement; `docs/arch-tasks/A12.md`: пометка о стороже
- [x] 3.2 `docs/queue/README.md`: A12-2 разделён на часть 1 (сторож) и часть 2 (перенос)
- [x] 3.3 `openspec validate play-ui-frames --strict` и `--specs --strict`

## Workflow follow-up

- Заархивировать изменение после одобрения; часть 2 — `play-ui-out` (перенос отрисовки, `screens.py` < 400).
