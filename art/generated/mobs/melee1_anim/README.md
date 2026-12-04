# melee1: шаг «как обезьяна» (Retro Diffusion)

Исходник — `art/archive/generated/mobs/melee1.png` (64×64, профиль вправо), положен на холст 96×96.

- `rotate_0.png` — поворот (`rd_advanced_animation__rotate`), сетка 3×3 по 96: 1 2 3 / 4 · 5 / 6 7 8.
- `dir_right|down|up|left.png` — клетки 1, 3, 6, 5 этой сетки.
- `walk_right|down|up_0.png` — шаг (`rd_advanced_animation__custom_action`, 8 кадров, лист 4×2 по 96)
  из `dir_*`; описание: «plants both long arms on the ground ahead, then swings and pulls both legs forward
  between its arms». Влево — зеркало вправо.
- `melee1_walk_preview.gif` — превью: влево, вверх, вниз, вправо.

В игру ещё не подключено.
