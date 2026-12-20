# Курсор-прицел: на поле, пока игрок управляет магом мышью, вместо стрелки — перекрестие. Центр перекрестия —
# точка прицела (controls.gd шлёт её серверу как aim_at): пуля летит ровно туда. Белое с тёмной обводкой — видно
# на любой земле; без цвета — не зависит от различения цветов.
#
#   Crosshair.show(on)   # каждый кадр: нужен ли прицел; меняет курсор, только когда надо
extends RefCounted

const SIZE := 45                     # пикселей, нечётное — у центра есть пиксель
const ARM := 13                      # длина плеча
const GAP := 7                       # пустота вокруг центра (видно, что под прицелом)
const LINE := 3                      # толщина белой линии (нечётная)
const RIM := 2                       # тёмная обводка вокруг

static var _tex: ImageTexture
static var _on := false


static func show(on: bool) -> void:
	if on == _on:
		return
	_on = on
	if on:
		Input.set_custom_mouse_cursor(_texture(), Input.CURSOR_ARROW, Vector2(SIZE / 2, SIZE / 2))
	else:
		Input.set_custom_mouse_cursor(null)


static func _texture() -> ImageTexture:
	if _tex != null:
		return _tex
	var img := Image.create(SIZE, SIZE, false, Image.FORMAT_RGBA8)
	var c := SIZE / 2
	var h := LINE / 2
	for layer in 2:                  # сначала тёмная подложка шире на RIM, поверх — белое
		var grow := RIM if layer == 0 else 0
		var col := Color(0, 0, 0, 0.9) if layer == 0 else Color(1, 1, 1)
		var rects := [
			Rect2i(c + GAP - grow, c - h - grow, ARM + 2 * grow, LINE + 2 * grow),          # вправо
			Rect2i(c - GAP - ARM - grow, c - h - grow, ARM + 2 * grow, LINE + 2 * grow),    # влево
			Rect2i(c - h - grow, c + GAP - grow, LINE + 2 * grow, ARM + 2 * grow),          # вниз
			Rect2i(c - h - grow, c - GAP - ARM - grow, LINE + 2 * grow, ARM + 2 * grow),    # вверх
			Rect2i(c - 1 - grow, c - 1 - grow, 3 + 2 * grow, 3 + 2 * grow),                 # точка в центре
		]
		for r in rects:
			img.fill_rect(r, col)
	_tex = ImageTexture.create_from_image(img)
	return _tex
