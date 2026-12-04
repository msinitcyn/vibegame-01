# Иконки артефактов (пиксель-арт)

Каждый файл — `32×32` PNG с прозрачным фоном. Игра масштабирует его
ближайшим соседом (nearest neighbour), поэтому пиксели остаются чёткими.

- Редактируйте в Aseprite, Piskel, GIMP или любом редакторе PNG.
- Не меняйте размер холста: 32×32.
- Имя файла должно совпадать с id артефакта: `bloodrage.png`, `heat.png`, ...
- Если файла нет, рисуется процедурный значок из `duel/icons.py`.

## Манифест

`manifest.json` — источник истины о том, какой вариант сырья (`art/generated/icons/<id>_<variant>.png`)
финальный. У 25 иконок есть варианты `v0/v1`, у `blessed_blade` и `homing` — по шесть; девять иконок
сырья не имеют и лежат в `art/generated/icons/manual/`. В записи: `id`, `file`, `size`, `source`,
`variant`, `hash` (sha256 пикселей RGBA, не файла — перекодирование без смены картинки не считается
изменением).

```bash
.venv/bin/python tools/assets.py validate   # покрытие, 32×32, альфа, хеши, source
.venv/bin/python tools/assets.py build      # собрать недостающие; чужие файлы не трогает
.venv/bin/python tools/assets.py build --check   # собрать во временный каталог и сравнить
```

`assets/icons/*.png` по-прежнему можно править напрямую. `build` **не перезапишет** отличающийся файл
без `--force` (сообщит id) и **никогда не удаляет** лишние файлы. После правки обновите `hash` в
манифесте — иначе `validate` покажет расхождение, а `build` откажется перезаписывать.

- Пересоздать отсутствующие процедурные: `.venv/bin/python tools/export_icons.py`
- Перезаписать все процедурные: `.venv/bin/python tools/export_icons.py --force`
