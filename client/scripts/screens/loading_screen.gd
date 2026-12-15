# Браузер: загрузка пакета содержимого сразу при открытии страницы (main.gd: _boot_site) — полоса и мегабайты.
# Текстов пакета ещё может не быть, поэтому строка — прямо здесь.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const BAR := Vector2(420, 14)

var pack
var _label: Label


func setup(app) -> void:
	pack = app.pack
	size = app.STAGE
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	_label = UI.label("", 18, UI.DIM)
	_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_label.position = Vector2(0, size.y / 2 + 24)
	_label.size = Vector2(size.x, 26)
	_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_label)


func _process(_dt: float) -> void:
	_label.text = "Loading…" if pack.core_bytes <= 0 else "Loading… %.1f / %.1f MB" % [
		pack.core_bytes_done / 1e6, pack.core_bytes / 1e6]
	queue_redraw()


func _draw() -> void:
	var at := (size - BAR) / 2
	var k: float = clampf(float(pack.core_bytes_done) / maxf(1.0, pack.core_bytes), 0.0, 1.0)
	draw_rect(Rect2(at, BAR), Color(0.15, 0.16, 0.22))
	draw_rect(Rect2(at, Vector2(BAR.x * k, BAR.y)), UI.ACCENT)
