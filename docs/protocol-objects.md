# Объекты снимка (протокол v2)

Сгенерировано `tools/protocol_docs.py --objects` по партиям ботов. «Всегда» — поле было у каждого
увиденного объекта; иначе — бывает не всегда. Виды без примеров в этих партиях — без полей.

## Поля верхнего уровня

| Поле | Типы |
|---|---|
| `field` | list |
| `mode` | str |
| `next_wave` | float |
| `team_lives` | NoneType, dict |
| `time` | float |
| `wave` | int |
| `winner` | NoneType |

## `acid`

_(в этих партиях не встретились)_

## `ammo_packs`

| Поле | Типы | Всегда |
|---|---|---|
| `id` | int | да |
| `kind` | str |  |
| `life` | float | да |
| `n` | int | да |
| `x` | float | да |
| `y` | float | да |

## `artifacts`

_(в этих партиях не встретились)_

## `beams`

| Поле | Типы | Всегда |
|---|---|---|
| `age` | float | да |
| `id` | int | да |
| `owner` | str | да |
| `pts` | list | да |

## `blasts`

_(в этих партиях не встретились)_

## `bullets`

| Поле | Типы | Всегда |
|---|---|---|
| `a` | float | да |
| `id` | int | да |
| `owner` | str | да |
| `x` | float | да |
| `y` | float | да |

## `clones`

_(в этих партиях не встретились)_

## `deflects`

_(в этих партиях не встретились)_

## `fire_trail`

_(в этих партиях не встретились)_

## `fountains`

| Поле | Типы | Всегда |
|---|---|---|
| `hero` | str | да |
| `r` | int | да |
| `team` | str | да |
| `x` | float | да |
| `y` | float | да |

## `hands`

_(в этих партиях не встретились)_

## `hits`

| Поле | Типы | Всегда |
|---|---|---|
| `age` | float | да |
| `id` | int | да |
| `on` | str | да |
| `owner` | str | да |
| `x` | float | да |
| `y` | float | да |

## `holes`

_(в этих партиях не встретились)_

## `ice`

_(в этих партиях не встретились)_

## `mob_shots`

| Поле | Типы | Всегда |
|---|---|---|
| `id` | int | да |
| `owner` | NoneType | да |
| `x` | float | да |
| `y` | float | да |

## `mobs`

| Поле | Типы | Всегда |
|---|---|---|
| `aggro` | NoneType, float | да |
| `aim` | NoneType, float | да |
| `behavior` | str | да |
| `burning` | bool | да |
| `facing` | int | да |
| `flash` | float | да |
| `frozen` | float |  |
| `heal_fx` | float | да |
| `hp` | int | да |
| `id` | int | да |
| `max_hp` | int | да |
| `peace` | float | да |
| `r` | float | да |
| `ranged` | bool | да |
| `swap` | float | да |
| `swap_by` | NoneType | да |
| `swap_dir` | NoneType | да |
| `swing` | float | да |
| `swing_dir` | float | да |
| `swing_hit` | bool | да |
| `target` | NoneType, str | да |
| `tier` | str | да |
| `windup` | float | да |
| `x` | float | да |
| `y` | float | да |
| `zombie` | NoneType | да |
| `zombie_life` | float | да |

## `money`

_(в этих партиях не встретились)_

## `obstacles`

| Поле | Типы | Всегда |
|---|---|---|
| `angle` | float | да |
| `facing` | int | да |
| `flash` | float | да |
| `hidden` | bool | да |
| `hp` | NoneType | да |
| `id` | int | да |
| `kind` | str | да |
| `len` | float | да |
| `life` | NoneType | да |
| `look` | str | да |
| `max_hp` | NoneType | да |
| `owner` | NoneType | да |
| `r` | float | да |
| `start` | float | да |
| `x` | float | да |
| `y` | float | да |

## `players`

| Поле | Типы | Всегда |
|---|---|---|
| `aim` | float | да |
| `ammo` | int | да |
| `ash` | float | да |
| `ash_rise` | NoneType | да |
| `burn` | NoneType, str | да |
| `cast` | NoneType, dict | да |
| `charge_fx` | float | да |
| `charges` | list | да |
| `cleanse_fx` | float | да |
| `clear_fx` | float | да |
| `counts` | list | да |
| `dead` | NoneType | да |
| `effects` | dict | да |
| `evade_flash` | float | да |
| `evil_eye` | bool | да |
| `exposed` | float | да |
| `fire_fx` | NoneType, dict | да |
| `gear` | list | да |
| `gear_fx` | float | да |
| `gear_fx_kind` | NoneType, str | да |
| `ghost` | NoneType | да |
| `heal_fx` | float | да |
| `hero` | str | да |
| `heroes_played` | list | да |
| `hit_flash` | float | да |
| `hp` | float, int | да |
| `id` | str | да |
| `in_shop` | bool | да |
| `item_cd` | list | да |
| `item_mana` | list | да |
| `item_sell` | list | да |
| `items` | list | да |
| `land_burn` | float | да |
| `land_burn_cd` | float | да |
| `lasso_by` | NoneType | да |
| `last_killed` | NoneType | да |
| `level` | int | да |
| `lives` | int | да |
| `lives_total` | int | да |
| `mana` | int | да |
| `max_hp` | int | да |
| `max_mana` | int | да |
| `melee_flash` | float | да |
| `mirage` | NoneType | да |
| `money` | int | да |
| `moving` | bool | да |
| `mx` | int | да |
| `my` | int | да |
| `out` | bool | да |
| `pick_options` | list | да |
| `picking` | bool | да |
| `queue` | list | да |
| `r` | float | да |
| `reach` | int | да |
| `respawn` | NoneType | да |
| `reveal` | float | да |
| `shield_break` | float | да |
| `shield_flash` | float | да |
| `shield_hits` | int | да |
| `shop` | NoneType, str | да |
| `shot` | float | да |
| `stolen` | NoneType | да |
| `stolen_left` | NoneType | да |
| `team` | str | да |
| `tether` | NoneType | да |
| `wings` | NoneType | да |
| `x` | float | да |
| `xp` | int | да |
| `xp_next` | int | да |
| `y` | float | да |
| `zap` | NoneType | да |

## `pulls`

_(в этих партиях не встретились)_

## `rings`

_(в этих партиях не встретились)_

## `rockets`

_(в этих партиях не встретились)_

## `sentries`

_(в этих партиях не встретились)_

## `shops`

| Поле | Типы | Всегда |
|---|---|---|
| `hero` | NoneType, str | да |
| `id` | int | да |
| `kind` | str | да |
| `r` | float | да |
| `stock` | list | да |
| `x` | float | да |
| `y` | float | да |

## `smokes`

_(в этих партиях не встретились)_

## `stumps`

_(в этих партиях не встретились)_

## `summons`

_(в этих партиях не встретились)_

## `supply`

| Поле | Типы | Всегда |
|---|---|---|
| `kind` | str | да |
| `left` | float | да |
| `ready` | bool | да |
| `team` | NoneType, str | да |
| `x` | float | да |
| `y` | float | да |

## `surges`

_(в этих партиях не встретились)_

## `walls`

| Поле | Типы | Всегда |
|---|---|---|
| `angle` | float | да |
| `cx` | float | да |
| `cy` | float | да |
| `id` | int | да |
| `life` | float | да |
| `owner` | str | да |
| `x` | float | да |
| `y1` | float | да |
| `y2` | float | да |

## `water`

_(в этих партиях не встретились)_

## `winds`

_(в этих партиях не встретились)_

## `zones`

_(в этих партиях не встретились)_
