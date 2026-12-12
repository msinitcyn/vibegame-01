# Слой свечения поля: цвета складываются с тем, что под ним (BLEND_MODE_ADD; в pygame — BLEND_RGB_ADD).
# Рисовать в чужом _draw нельзя, поэтому поле во время своего _draw записывает круги и линии в rec
# (те же имена методов, что у CanvasItem: fx.gd не различает), а слой повторяет их в своём _draw.
extends Node2D


class Recorder:
	extends RefCounted
	var ops := []

	func draw_circle(c: Vector2, r: float, color: Color) -> void:
		ops.append([0, c, r, color])

	func draw_line(a: Vector2, b: Vector2, color: Color, width := 1.0) -> void:
		ops.append([1, a, b, color, width])


var rec := Recorder.new()


func _ready() -> void:
	var mat := CanvasItemMaterial.new()
	mat.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	material = mat


# Начать новый кадр: старые записи — прочь, перерисовать.
func begin() -> void:
	rec.ops.clear()
	queue_redraw()


func _draw() -> void:
	for op in rec.ops:
		if op[0] == 0:
			draw_circle(op[1], op[2], op[3])
		else:
			draw_line(op[1], op[2], op[3], op[4])
