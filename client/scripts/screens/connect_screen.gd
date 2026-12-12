# Экран «Играть по сети»: адрес сервера (последний запомнен), «Подключиться». Тексты — до загрузки пакета,
# поэтому английские строки здесь свои (ключей пакета ещё нет).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")

var app
var address: LineEdit
var note: Label


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	address = LineEdit.new()
	address.custom_minimum_size = Vector2(420, 0)
	address.text = Settings.get_value("net", "server", "ws://127.0.0.1:5560/")
	address.placeholder_text = "ws://host:5560/ or wss://host/"
	address.text_submitted.connect(func(_t): _go())
	note = UI.label("", 16, UI.DIM)
	var box := UI.vbox([
		UI.label("Spellgunners", 40, UI.ACCENT),
		UI.label("Server address (ws:// or wss://)", 16),
		address,
		UI.button("Connect", _go, 18),
		note], 12)
	box.position = Vector2(290, 200)
	add_child(box)


func show_note(text: String) -> void:
	note.text = text


func _go() -> void:
	var url := address.text.strip_edges()
	if not url.contains("://"):
		url = "ws://" + url
	if url.count(":") < 2:                     # без порта — порт WebSocket сервера по умолчанию
		url = url.trim_suffix("/") + ":5560/"
	Settings.set_value("net", "server", url)
	app.connect_to(url)
