# «Играть онлайн»: сервер в интернете, игры в локальной сети (на компьютере), «Создать игру для сети», свой адрес
# (последний запомнен), «Назад» — в меню.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const LanFinder = preload("res://scripts/net/lan_finder.gd")
const PUBLIC := ["Spellgunners", "wss://spellgunners.duckdns.org/"]     # как duel/config/net.py: PUBLIC_SERVER

var app
var address: LineEdit
var note: Label
var lan_box: VBoxContainer           # найденные в сети игры (кнопки)
var finder                           # LanFinder, пока экран открыт


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)


func build() -> void:
	UI.clear(self)
	finder = null                        # убран вместе с детьми; снова — при входе экрана на сцену
	lan_box = null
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
	var lan := []
	if not OS.has_feature("web"):        # браузер не умеет UDP — сети не видит и сервер не запустит
		lan_box = UI.vbox([], 6)
		lan = [UI.label(_t("net.lan_title", "Games on this network"), 18, UI.ACCENT), lan_box,
			UI.button(_t("net.host_lan", "Create game for network"), _host, 18)]
		_show_lan([])
		if is_inside_tree():
			_start_finder()
	var box := UI.vbox([
		UI.label(_t("net.servers_title", "Play online"), 32, UI.ACCENT),
		pub] + lan + [
		UI.label(_t("net.web_hint", "Server address (ws:// or wss://)"), 16),
		UI.hbox([address, UI.button("OK", func(): _go(address.text), 18)]),
		note], 12)
	box.position = Vector2(250, 120)
	add_child(box)
	add_child(UI.back_button(func(): app.nav.back()))


# Поиск идёт, пока экран на виду.
func _notification(what: int) -> void:
	if what == NOTIFICATION_ENTER_TREE:
		_start_finder()
	elif what == NOTIFICATION_EXIT_TREE and finder != null:
		finder.queue_free()
		finder = null


func _start_finder() -> void:
	if lan_box == null or finder != null:
		return
	finder = LanFinder.new()
	add_child(finder)
	finder.changed.connect(func(): if finder != null: _show_lan(finder.games))


func _show_lan(games: Array) -> void:
	if lan_box == null:
		return
	UI.clear(lan_box)
	if games.is_empty():
		lan_box.add_child(UI.label(_t("net.lan_none", "Searching…"), 16))
	for g in games:
		var url: String = g["url"]
		var who: String = _t("net.lan_players", "{n} players").replace("{n}", str(g["players"]))
		lan_box.add_child(UI.button("%s — %s" % [g["name"], who], func(): app.connect_to(url), 16))


func _host() -> void:
	if not app.host_lan():
		show_note("Cannot start a server (no spellgunners-server next to the game)")

func _t(key: String, fallback: String) -> String:
	return app.assets.text_or(key, fallback) if app.assets != null else fallback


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


# Esc — назад (туда, откуда открыт), как на остальных экранах; _input — чтобы не съело поле ввода.
func _input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE and is_visible_in_tree():
		get_viewport().set_input_as_handled()
		app.nav.back()
