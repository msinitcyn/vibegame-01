# «Подключаюсь…» — домашний экран, пока идёт подключение к серверу (client/config/navigation.json: в браузере
# home.joining). Ход подключения и докачки пакета — в строке внизу экрана (main.gd status).
extends Control

const UI = preload("res://scripts/ui/ui.gd")


func setup(app) -> void:
	size = app.STAGE
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var label := UI.label("Connecting…", 22, UI.DIM)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.position = Vector2(0, size.y / 2 - 14)
	label.size = Vector2(size.x, 30)
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(label)
