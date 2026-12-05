# Tasks

## 1. `AddonScreens` — объект вместо миксина

- [x] 1.1 `duel/client_addons.py`: `class AddonScreens` с конструктором `(app, ui, screen_stack, addons, on_key, ui_mouse)`; состояние `list_index/rows/screen/index/scroll/sel/sel_anchor/drag/text_box/notice_until/notice` — поля объекта, шрифт — `_mono`; методы `open/list_rows/key_list/draw_list/open_item/build/selectable/current/fire/text_click/text_drag/selection_text/copy/key_item/text/wheel/click/label/draw_item/mono`; проверить `python -c "from duel.client_addons import AddonScreens"`
- [x] 1.2 `Game` держит `addon_screens`, не наследует `AddonsMixin`; четыре тонких делегата `draw_addons`/`addons_key`/`draw_addon`/`addon_key`; `ScreenContext` — свойство `addon_screens`, `open_addons` в объект, убрать `addon_*`/`mono`-пересылки; проверить `grep -c "AddonsMixin" duel/game.py` = 0
- [x] 1.3 `client_input.py` (`text`, `text_drag`, `drag`) и `game.on_event` (колесо) — через объект; проверить `tests/test_addons.py` после перевода

## 2. Тесты и сторож

- [x] 2.1 Перевести `tests/test_addons.py` на `game.addon_screens.*`; все сценарии аддонов зелёные, включая `test_lab_addon_runs_report_and_opens_replays`
- [x] 2.2 Расширить `tests/test_client_objects.py`: нет `AddonsMixin` в MRO, `game.addon_screens` — экземпляр, его состояние не в `Game.__dict__`, `ScreenContext` отдаёт объект
- [x] 2.3 Проверить, что `duel/addons.py` и встроенные аддоны не менялись (`git diff --stat`)

## 3. Проверки

- [x] 3.1 pyflakes: `.venv/bin/python -m pyflakes main.py duel tests tools` — чисто
- [x] 3.2 Отпечаток: `.venv/bin/python -m pytest -q tests/test_match.py -k fingerprint` — зелёный без пересохранения
- [x] 3.3 Полный прогон `.venv/bin/python -m pytest -q` — зелёный; `PROTO` не менялся

## 4. Документы и план

- [x] 4.1 `docs/architecture-plan.md`: план — доска (раздел 6) и метрики (раздел 3), Refinement по шаблону раздела 8
- [x] 4.2 `docs/arch-tasks/A11.md`: итог A11-2c, следующий шаг A11-2d; `docs/queue/README.md`: статус пункта
- [x] 4.3 `openspec validate addons-object --strict` и `openspec validate --specs --strict`

## Workflow follow-up

- Заархивировать изменение `addons-object` после одобрения пользователя (пункт `отчёт` → коммит).
