Запасные варианты тайлов земель (Retro Diffusion, rd_tile__single_tile, 64×64) — не используются, лежат на случай,
если переиграем. В игре — assets/sprites/tile_<земля>.png.

- lava_plates_seam.png — базальтовые плиты с лавой в трещинах; по вертикали не бесшовный (полосы через тайл)
- lava_sparks_raw.png — камень с искрами, исходник; в игре он же, затемнённый (×0,65) — tile_lava.png
- <земля>_raw.png — исходники партии 2 (по одному на землю); в игре они затемнены: neutral ×0,55, grass ×0,85,
  light ×0,5, air ×0,5, ice ×0,7, ash ×1, arena ×0,38 (чтобы пули и маги читались)
- ice_noseam_raw.png — ice_raw без рамки по краям тайла (края заменены соседними рядами, яркость рядов и столбцов выровнена); в игре он, ×0,7
- light_sandstone_raw.png — прежний Свет (песчаник кладкой), снят: пёстрый
- desert_raw.png — пустыня Света (исходник); desert_noseam_raw.png — без тёмной кромки тайла; в игре он, ×0,42
- lava_block_raw.png — RD Block textures 32×32 (в игре он, ×4); lava_tile_prev.png — прежний tile_lava; lava_pro_raw.png — неудачная попытка RD Pro
- light_block_raw.png, ash_block_raw.png — RD Block textures 32×32: Свет (солнце), Тьма (мёртвая земля); прежние — light_tile_prev.png, ash_tile_prev.png
- ice/grass/air/arena_block_raw.png — RD Block textures 32×32 (вода, земля с травой, небо, земля мобов); прежние — *_tile_prev.png
- ice_block2_raw.png (мелкие льдины), grass_block2_raw.png (трава сверху, в игре он) — RD Block textures; *_seamless.png — шов убран смешением со сдвигом на полтайла (seamfix), в игре они
- tile_ice.png = ice_block2_seamless.png, приглушённый: насыщенность ×0,55, яркость ×0,8
- tile_lava/grass/air/arena.png — их block-исходники, приглушённые как вода (насыщенность ×0,55, яркость ×0,8); Свет и Тьма — без изменений
- tile_ice/lava.png дополнительно: контраст ×0,5 к среднему цвету тайла (маги виднее)
