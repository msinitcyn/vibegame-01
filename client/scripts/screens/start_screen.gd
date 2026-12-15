# Браузер: «щёлкните, чтобы начать» перед вступительным роликом. До первого щелчка или клавиши браузер не даёт
# странице звук (правило автозапуска), и ролик, начатый сам, шёл бы немым. Звук Godot включает сам по этому же
# нажатию. На компьютере экран не показывается (main.gd).
extends Control

const UI = preload("res://scripts/ui/ui.gd")

var on_start: Callable
var _started := false
var _down := false
var _hint: Label
var _t := 0.0


func setup(app, start: Callable) -> void:
	on_start = start
	size = app.STAGE
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hint = UI.label("Click or press any key to start", 26, UI.ACCENT)
	_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_hint.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_hint.size = size
	_hint.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_hint)


func _process(dt: float) -> void:
	_t += dt
	_hint.modulate.a = 0.75 + 0.25 * sin(_t * 3.0)


# По отпусканию: нажатие целиком остаётся здесь и не попадает в ролик (Esc и пробел там что-то значат).
func _input(e: InputEvent) -> void:
	if _started or not (e is InputEventKey or e is InputEventMouseButton or e is InputEventScreenTouch):
		return
	get_viewport().set_input_as_handled()
	if e.pressed:
		_down = true
	elif _down:                               # отпускание без нажатия — хвост чужого щелчка, не считаем
		_started = true
		on_start.call()
