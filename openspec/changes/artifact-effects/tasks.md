# Tasks

## 1. Таблица эффектов (поведение не меняется)

- [x] 1.1 `duel/effects.py`: `Effect` (mods, flags, bad, weapon, stack, duration), `EFFECTS` для всех нынешних эффектов в порядке нынешних умножений; `mult(u, stat)`, `has_flag(u, flag)`
- [x] 1.2 `DURATION`, `BAD_EFFECTS`, `WEAPON_ITEMS` — производные от `EFFECTS` (старые имена остаются)
- [x] 1.3 `Unit.speed_mult`, `radius`, `can_fire`, `frozen`, пауза выстрела (rapid) — через `mult`/`has_flag`; `apply()` — по `stack`
- [x] 1.4 `heroes.stat_of` учитывает `mult` для `shot_cd`, `damage`, `melee_damage`, `range`; урон по магу умножается на `taken`, урон мага — на `dealt`
- [x] 1.5 pytest зелёный, `tools/fingerprint.py` совпадает с эталоном (эталон НЕ пересохранять)
- [x] 1.6 Тесты: два замедления перемножаются; эффект с `taken` увеличивает урон пули и удара; производные таблицы совпадают с прежними значениями

## 2. Описания артефактов и шаги (поведение не меняется)

- [x] 2.1 `Art` и `ARTIFACTS` в `duel/items.py` для всех 28 артефактов + снаряжение; `ITEMS`, `HERO_ONLY_ITEMS`, `ITEM_LEVEL`, `CHARGE_ITEMS`, `ITEM_TARGETS`, `ITEM_RANGE` строятся из `ARTIFACTS`
- [x] 2.2 Шаги `give`, `custom` и исполнитель в `ItemsRules.apply_item` (кора и `deflects` — до шагов, событие `used` — после)
- [x] 2.3 Простые артефакты (shield, foe_*, speedsteal, quake, icewalk, firmground…) — шагами `give`; остальные — `custom("<имя>")` на старые методы; `ITEM_HANDLERS` убрать
- [x] 2.4 pytest зелёный, отпечаток совпадает с эталоном
- [x] 2.5 Тест: артефакт только из шага `give(foe, …)` работает без обработчика и отражается корой

## 3. Новые шаги и призыв

- [x] 3.1 Шаги `damage`, `heal` (цель / мобы / область), `steal` (пара эффектов в `EFFECTS`), `pull`/`push` (зона во времени), `dash`/`teleport` с общей `safe_spot`, `clear_bullets`, `summon`
- [x] 3.2 `Summon` в `entities.py` и `SUMMONS` (поведения chase, turret, block); `match.summons`: шаг, урон от пуль и ударов, исчезновение по времени, гибели и смене жизни хозяина
- [x] 3.3 Снимок: `summons`; `fx/summons.py` — вид по умолчанию (кружок цвета стороны с иконкой артефакта); события для звука по умолчанию
- [x] 3.4 Тесты на каждый шаг: эффект в области, урон мобам, кража характеристики, притяжение, телепорт не в стену и не за поле, призыв живёт, кусает/стреляет, умирает

## 4. Пилотные артефакты

- [x] 4.1 «Порча» (witch, `hex`), «Кража скорострельности» (shadow, `ratesteal`), «Шаг в тени» (shadow, `shadowstep`), «Водоворот» (tide, `whirlpool`), «Напалм» (bomber, `napalm`), «Волк» (beastmaster, `wolf`), «Туча» (storm, `cloud`) — описания в `ARTIFACTS`, константы в `duel/config.py`, цены в `ITEM_PRICES`
- [x] 4.2 Иконки (`duel/icons.py`, по умолчанию), названия и описания в `assets/lang/en.json` (только английский), справка
- [x] 4.3 `shop_items`: свои артефакты героя + основателя фракции до `HERO_SHOP_SIZE`
- [x] 4.4 Бот: покупка и применение по подсказке `bot` (fight / farm / escape / any)
- [x] 4.5 Тест на каждый пилот: делает то, что написано в описании
- [x] 4.6 `PROTO` +1 (`duel/net.py`), новый эталон отпечатка, RUNBOOK.md (как добавить артефакт: эффект → шаги → константы → текст)

## 5. Проверка

- [ ] 5.1 `.venv/bin/python -m pyflakes main.py duel tests tools`, `.venv/bin/python -m pytest -q`, `openspec validate --specs --strict`
- [ ] 5.2 Команда лаборатории для пользователя (не запускать самому): `.venv/bin/python tools/lab.py report --games 300 --lives 3 --limit 900`
