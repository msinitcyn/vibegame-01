# Стартовый экран браузера: ролик начинается один раз, по отпусканию клавиши или кнопки мыши.
extends "res://tests/test_case.gd"

const StartScreen = preload("res://scripts/screens/start_screen.gd")


class FakeApp:
	const STAGE := Vector2(1000, 724)


func test_starts_once_on_release() -> void:
	var calls := [0]
	var sc = StartScreen.new()
	sc.setup(FakeApp.new(), func(): calls[0] += 1)
	tree.root.add_child(sc)
	var stray := InputEventKey.new()
	stray.keycode = KEY_ENTER
	tree.root.push_input(stray)
	eq(calls[0], 0, "отпускание без нажатия не считается")
	var key := InputEventKey.new()
	key.keycode = KEY_ESCAPE
	key.pressed = true
	tree.root.push_input(key)
	eq(calls[0], 0, "нажали — ещё ждём")
	var up := InputEventKey.new()
	up.keycode = KEY_ESCAPE
	tree.root.push_input(up)
	var click := InputEventMouseButton.new()
	click.button_index = MOUSE_BUTTON_LEFT
	tree.root.push_input(click)
	eq(calls[0], 1, "отпустили — начали, и только раз")
	sc.free()
