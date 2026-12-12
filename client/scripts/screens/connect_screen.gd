# «Играть онлайн»: сервер в интернете или свой адрес (последний запомнен), «Назад» — в меню.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const PUBLIC := ["Spellgunners", "wss://spellgunners.duckdns.org/"]     # как duel/config/net.py: PUBLIC_SERVER

var app
var address: LineEdit
var note: Label


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	var public: Array = PUBLIC
	if app.assets:
		var p = app.assets.content.get("config", {}).get("PUBLIC_SERVER")
		if p is Array and p.size() == 2:
			public = p
	address = LineEdit.new()
	address.custom_minimum_size = Vector2(420, 0)
	address.text = Settings.get_value("net", "server", "ws://127.0.0.1:5560/")
	address.placeholder_text = "ws://host:5560/ or wss://host/"
	address.text_submitted.connect(func(_t): _go(address.text))
	note = UI.label("", 16, Color8(255, 110, 90))
	var pub := UI.button("%s — %s" % [_t("net.public_server", "Server “%s”" % public[0]).replace("{name}", public[0]),
		_t("net.public_where", "on the internet")], func(): _go(public[1]), 18)
	var box := UI.vbox([
		UI.label(_t("net.servers_title", "Play online"), 32, UI.ACCENT),
		pub,
		UI.label(_t("net.web_hint", "Server address (ws:// or wss://)"), 16),
		UI.hbox([address, UI.button("OK", func(): _go(address.text), 18)]),
		note,
		UI.button(_t("settings.back", "Back"), func(): app.open_menu(), 18)], 12)
	box.position = Vector2(250, 170)
	add_child(box)


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s


func show_note(text: String) -> void:
	if note:
		note.text = text


func _go(raw: String) -> void:
	var url := raw.strip_edges()
	if not url.contains("://"):
		url = "ws://" + url
	if url.begins_with("ws://") and url.count(":") < 2:       # без порта — порт WebSocket сервера по умолчанию
		url = url.trim_suffix("/") + ":5560/"
	if url == raw.strip_edges() or raw == address.text:
		Settings.set_value("net", "server", url)
	app.connect_to(url)
