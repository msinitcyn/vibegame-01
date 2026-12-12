# Проигрыватель записей .rec.gz (задача 5.1): gzip → строки JSON, первый кадр сцены — static, дальше разности.
# Сборка состояния — тем же Delta.apply, отрисовка — FieldView. Запись идёт по кругу.
extends Control

const Delta = preload("res://scripts/state/delta.gd")
const FieldView = preload("res://scripts/render/field_view.gd")
const UI = preload("res://scripts/ui/ui.gd")

var app
var field: Node2D
var header := {}
var frames := []
var state = null
var stage = -1
var index := 0
var acc := 0.0
var speed := 1.0
var paused := false
var label: Label
var record_name := ""
var on_back := Callable()


func setup(a, rec: String, back := Callable()) -> void:
	app = a
	record_name = rec
	on_back = back


func _ready() -> void:
	field = FieldView.new()
	field.assets = app.assets
	field.pack = app.pack
	field.me = null
	add_child(field)
	var layer := CanvasLayer.new()
	add_child(layer)
	label = UI.label("", 18, UI.ACCENT)
	label.position = Vector2(20, 690)
	layer.add_child(label)
	_load()


func _load() -> void:
	var full: String = app.pack.files_dir() + "records/demos/%s.rec.gz" % record_name
	var text := _gunzip(full)
	if text == "":
		label.text = "record not found: " + full
		return
	var lines := text.split("\n")
	if lines.size() < 2:
		label.text = "empty record"
		return
	header = JSON.parse_string(lines[0])
	if not header is Dictionary:
		label.text = "bad record header"
		return
	frames.clear()
	for i in range(1, lines.size()):
		if lines[i].strip_edges() == "":
			continue
		var fr = JSON.parse_string(lines[i])
		if fr is Dictionary:
			frames.append(fr)
	_rewind()
	_update_label()


# Распаковать .rec.gz: StreamPeerGZIP, как сжатие содержимого в connection.gd.
func _gunzip(path: String) -> String:
	if not FileAccess.file_exists(path):
		return ""
	var raw := FileAccess.get_file_as_bytes(path)
	if raw.is_empty():
		return ""
	var gz := StreamPeerGZIP.new()
	gz.start_decompression()
	gz.put_data(raw)
	var out := PackedByteArray()
	while gz.get_available_bytes() > 0:
		var part = gz.get_data(gz.get_available_bytes())
		if part[0] != OK:
			break
		out.append_array(part[1])
	return out.get_string_from_utf8()


func _rewind() -> void:
	index = 0
	acc = 0.0
	state = null
	stage = -1


func _process(delta: float) -> void:
	if frames.is_empty() or paused:
		return
	var fps := float(header.get("fps", 30))
	var step := 1.0 / maxf(1.0, fps)
	acc += delta * speed
	var guard := 0
	while acc >= step and guard < 120:
		acc -= step
		_advance()
		guard += 1
	field.state = state
	field.queue_redraw()


func _advance() -> void:
	if index >= frames.size():
		_rewind()
		_advance()
		return
	var fr: Dictionary = frames[index]
	index += 1
	if int(fr.get("s", 0)) != stage:      # новая сцена — состояние с нуля
		stage = int(fr.get("s", 0))
		state = null
	if fr.has("static"):
		state = Delta.apply(null, {"static": fr["static"]})
	if fr.has("snap"):
		state = Delta.apply(state, fr["snap"])
	_update_label()


func _update_label() -> void:
	var title := str(header.get("name", record_name))
	label.text = "%s   %d/%d   %s   [Space] pause   [Esc] menu" % [title, index, frames.size(),
		"paused" if paused else "%.1fx" % speed]


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_SPACE:
			paused = not paused
			_update_label()
		elif e.keycode == KEY_ESCAPE:
			if on_back.is_valid():
				on_back.call()
			else:
				app.open_menu()
		elif e.keycode == KEY_RIGHT:
			_advance()
		elif e.keycode == KEY_LEFT:
			_rewind()
