# melee3, range1, range3: шаг в 4 направлениях (Retro Diffusion)

Как melee1 (`melee1_anim/README.md`): исходник из `art/archive/generated/mobs/` на холсте 96×96 → `rotate_0.png`
(поворот, сетка 3×3) → `dir_*` (вправо — клетка 1, вниз — 3, вверх — 7 (средняя нижняя), влево — 5) →
`walk_right|down|up_0.png` (custom_action, 8 кадров, лист 4×2 по 96). Влево — зеркало вправо.
У range1 и range3 перед поворотом убран нарисованный выстрел (плевок, брызги).

- melee3 — «heavy stomping steps, shoulders rolling, bone claws swinging»
- range1 — «waddling on short legs, big belly bouncing, small bat wings flapping»
- range3 — «crawling, tentacles writhing and pulling its body along, body squashing and stretching»

`<моб>_anim/<моб>_walk_preview.gif` — превью (влево, вверх, вниз, вправо). В игру ещё не подключено.

## range1: вниз и вверх переделаны

Чистого вида спереди в повороте не было — `range1_anim/front_try/`: перерисовка клетки 2 (RD Core, img2img, 0.6)
в 64×64 «symmetric front view», выбран `f96_2.png` (на холсте 96) → `dir_down.png`. Шаг вниз и вверх
перезапущен с описанием «stepping with left foot then right foot in turn, feet stay close to the ground… no jumping».

## range1 v2: один гоблин во всех направлениях (`range1_anim/v2/`)

Поворот из первого кадра нового шага вниз (`front_src.png`) → `rotate_0.png`; вправо — клетка 4, вверх — 7.
`raw_*.png` — клетки как есть (на голове лишний крючок), `dir_right|up.png` — крючок стёрт. Шаг вправо и вверх —
из `dir_*`, вниз — прежний `../walk_down_0.png`. Превью — `range1_v2_walk_preview.gif`.

## melee3 и range3 v2 (`<моб>_anim/v2/`)

Как range1 v2: чистый вид спереди (RD Core img2img из клетки 3 поворота, 64×64 «symmetric front view»; выбран
`f96_1` → `front_src.png` = `dir_down.png`) → поворот → вправо — клетка 4, вверх — клетка 7 → шаг в трёх
направлениях. В игре — `assets/sprites/mob_strong_melee|ranged` (tools/mob_dir_sheet.py).
