# Tasks

## 1. Перенос отрисовки

- [x] 1.1 `duel/ui/play.py`: `PlayUI(ScreenContext)` с методами поля, HUD, магазинов, паузы, предпросмотра, подсказок и выбора на поле; тела перенесены дословно
- [x] 1.2 `ScreenContext`: свойства/методы, нужные отрисовке (`layout`, `shop_hover`, `mouse_*`, `key_names`, `armed_slot`, `pause_*`, `pick_field_candidates`, `side_color`, `pointer`, `ensure_layout` и др.)
- [x] 1.3 `screens.py`: `ScreensMixin` — тонкие делегаты `PlayUI`; файл < 400 строк (получилось 150)
- [x] 1.4 `Game.__init__`: `pick_spell = {}`; тест `test_team_net` патчит `duel.ui.play.draw_icon`

## 2. Проверки

- [x] 2.1 `tests/test_ui_frames.py` — 5 хешей совпадают
- [x] 2.2 Точечные тесты отрисовки/магазинов/паузы/2×2 — зелёные
- [x] 2.3 pyflakes, отпечаток, полный прогон — зелёные

## 3. Документы и план

- [x] 3.1 `docs/architecture-plan.md`: доска/метрики, Refinement
- [x] 3.2 `docs/arch-tasks/A12.md`: итог A12-2; `docs/queue/README.md`: A12-2 готов, следующий — A11 close
- [x] 3.3 `openspec validate play-ui-out --strict` и `--specs --strict`

## Workflow follow-up

- Заархивировать изменение после одобрения; `build_web` — при закрытии A11.
