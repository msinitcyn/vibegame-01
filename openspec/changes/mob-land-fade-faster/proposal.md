## Why

Земля перебитого кемпа сходит слишком медленно: `MOB_BLOB_SHRINK = 1.2` пикс/с — пятно радиусом 150 тает
около двух минут. Зачистка кемпа должна заметно освобождать место, но постепенно, а не мгновенно.

## What Changes

- Земля перебитого кемпа сходит за время `MOB_BLOB_FADE_TIME` (по умолчанию 10 с), независимо от размера пятна:
  скорость сжатия = радиус в момент гибели кемпа / `MOB_BLOB_FADE_TIME`.
- Одинаково в арене и в приключении (решение пользователя 2027-01-01).
- `MOB_BLOB_SHRINK` убрать (заменяется временем).

## Capabilities

### New Capabilities
<!-- нет -->

### Modified Capabilities
- `match`: требование «Мобы» — перебитый лагерь сводит землю за `MOB_BLOB_FADE_TIME`.

## Impact

- `duel/rules/mobland.py` (сжатие пятна), `duel/config/field.py` (`MOB_BLOB_SHRINK` → `MOB_BLOB_FADE_TIME`),
  KNOB_NAMES в `tests/test_config_package.py`.
- Клиент рисует пятна по той же формуле (`client/scripts/render/mob_land.gd`) — радиус приходит в снимке,
  проверить, что клиент не считает сжатие сам.
- Боты: оценка «земля мобов скоро сойдёт» (если где-то считается по `MOB_BLOB_SHRINK`) — перевести на время.
- Эталон правил арены сдвигается — пересохранить `tests/data/fingerprint.json`; ролики `assets/records/demos`.
