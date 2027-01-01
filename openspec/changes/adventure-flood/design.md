## Context

- Сейчас: `adventure_tick` (`duel/adventure.py`) с `ADVENTURE_CHASE_START` каждые `ADVENTURE_CHASE_EVERY` с ставит
  кемп `ADVENTURE_CHASE_TIER` в клетку на шаг дальше от входа (`lv.dist`), земля кемпа растёт до
  `ADVENTURE_CHASE_LAND_MAX`; `chase_next` мигает за `ADVENTURE_CHASE_WARN`.
- Земля мобов — пятна `MobBlob` (`duel/rules/mobland.py`), у пятна может быть своя скорость роста и предел
  (`grow`, `max`); без живой пачки пятно сейчас сходит.

## Goals / Non-Goals

**Goals:** заливка лабиринта землёй мобов от входа по шагам; без мобов погони; предупреждение.

**Non-Goals:** мобы, рождающиеся из залитой земли; заливка в арене.

## Decisions

1. **Фронт по шагам:** с `ADVENTURE_CHASE_START` каждые `ADVENTURE_FLOOD_EVERY` с фронт заливки переходит на
   следующий шаг `lv.dist` — заливаются **все** клетки этого шага (не одна случайная, как кемп погони).
   Клетка выхода заливается последней (вместе со своим шагом) — до неё можно дойти по залитому.
2. **Пятно заливки** — `MobBlob` в середине клетки с меткой `FLOOD_KEY + номер клетки`, флаг `flood`:
   растёт от нуля до радиуса, перекрывающего клетку и проходы (`ADVENTURE_FLOOD_R`), со скоростью
   `ADVENTURE_FLOOD_R / ADVENTURE_FLOOD_EVERY` (клетка залита к приходу следующего шага), **не сходит**
   (пачки нет — но это не «перебитый кемп»: правило сжатия пропускает `flood`), **никого не злит**
   (`mob_packs_at` не отдаёт метки `flood` — злиться некому).
3. **Урон** — как у земли мобов (`MOBLAND_DPS`), со временем ×(1 + `ADVENTURE_FLOOD_GROW` × шаг фронта) —
   чем дольше маг медлит, тем больнее; `ADVENTURE_FLOOD_GROW = 0` — без роста.
4. **Предупреждение:** за `ADVENTURE_CHASE_WARN` с до шага — клетки этого шага в снимке (`flood_next`:
   список `[x, y, r]` и время), клиент мигает ими и на чёрном поле.
5. **Скорость:** клеток 96 — пятен заливки до 96; `on_mob_land` суммирует все пятна — проверить тест бюджета
   такта (`ADVENTURE_TICK_BUDGET`); при нужде — сетка клеток заливки вместо пятен (клетка залита ⇔ шаг ≥ её
   `dist`, граница — дробная часть роста).
6. **Убрать:** `ADVENTURE_CHASE_TIER`, `ADVENTURE_CHASE_POWER`, `ADVENTURE_CHASE_GROW`, `ADVENTURE_CHASE_LAND`,
   `ADVENTURE_CHASE_LAND_MAX`, `ADVENTURE_CHASE_LAND_GROW`, `CHASE_KEY`-кемпы; остаются `ADVENTURE_CHASE_START`,
   `ADVENTURE_CHASE_WARN`; новые — `ADVENTURE_FLOOD_EVERY` (≈ 10 с), `ADVENTURE_FLOOD_R`, `ADVENTURE_FLOOD_GROW`
   (≈ 0.1) — в `duel/config/adventure.py`, KNOB_NAMES.

## Open Questions (решает пользователь)

- Рождаются ли мобы из залитой земли (редко, слабые) — пока нет.

## Risks / Trade-offs

- Весь уровень залит — пройти можно только по урону: `ADVENTURE_FLOOD_EVERY` подобрать так, чтобы быстрый
  игрок успевал к выходу, а медленный — чувствовал давление.
