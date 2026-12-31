# Лобби сервера (задача 3.2) — как duel/client_lobby.py и duel/ui/net.py: кто в сети (вызвать), идущие партии
# (смотреть, войти в 2×2 со свободным местом), «Найти соперника», «Играть с ботом», «2×2», чат лобби.
# Данные — сообщение lobby (раз в 0,5 с), lobby_chat_log / lobby_chat, challenged / challenge_over / declined.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")

var app
var data := {}
var chat_lines: Array = []
var seeking := false
var incoming = null                 # {"from", "name", "left"} — нас вызвали
var outgoing = null                 # имя того, кого вызвали мы
var notice := ""

var players_box: VBoxContainer
var games_box: VBoxContainer
var chat_box: VBoxContainer
var chat_edit: LineEdit
var head: Label
var seek_btn: Button
var popup: PanelContainer
var notice_label: Label


# Клавиши — из client/config/navigation.json (keys.lobby). Esc там нет: лобби — домашний экран на сервере.
func _unhandled_input(e: InputEvent) -> void:
	if not (e is InputEventKey) or not e.pressed or e.echo or chat_edit.has_focus():
		return
	var act: String = app.nav.key_action("lobby", e.keycode)
	var call = _actions().get(act, app.actions().get(act))
	if call is Callable and call.is_valid():
		call.call()
		get_viewport().set_input_as_handled()


# Действия самого лобби (кнопки и клавиши из navigation.json; общие — main.gd actions()).
func _actions() -> Dictionary:
	return {"seek": _toggle_seek, "play": _play, "chat": func(): if chat_edit.visible: chat_edit.grab_focus()}


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	var t = app.assets
	head = UI.label("", 22, UI.ACCENT)
	notice_label = UI.label("", 16, Color8(255, 110, 90))
	var buttons := UI.hbox([])
	for it in app.nav.buttons("lobby", _actions()):     # кнопки — client/config/navigation.json (buttons.lobby)
		var b := UI.button(t.text(it["text"]), it["call"])
		buttons.add_child(b)
		if it["action"] == "seek":
			seek_btn = b
	players_box = UI.vbox([], 4)
	games_box = UI.vbox([], 4)
	chat_box = UI.vbox([], 2)
	chat_edit = LineEdit.new()
	chat_edit.placeholder_text = t.text("lobby.chat_title")
	chat_edit.max_length = 120
	chat_edit.text_submitted.connect(func(text):
		if text.strip_edges() != "":
			app.send({"type": "lobby_chat", "text": text.strip_edges()})
		chat_edit.text = "")
	left_panel = _scroll(players_box, Vector2(430, 300))
	right_panel = _scroll(games_box, Vector2(480, 300))
	var left := left_panel
	var right := right_panel
	chat_panel = _scroll(chat_box, Vector2(930, 150))
	var chat := chat_panel
	var root := UI.vbox([head, notice_label, buttons, UI.hbox([left, right], 10), chat, chat_edit], 8)
	root.position = Vector2(25, 15)
	add_child(root)
	popup = PanelContainer.new()
	popup.position = Vector2(300, 280)
	popup.visible = false
	add_child(popup)


var left_panel: Control
var right_panel: Control
var chat_panel: Control


# Чат лобби — только если сервер его включил (features: lobby_chat); нет — списки игроков и партий выше.
func _sync_chat() -> void:
	var on: bool = app.session != null and app.session.server_features.has("lobby_chat")
	if chat_panel == null or chat_panel.visible == on:
		return
	chat_panel.visible = on
	chat_edit.visible = on
	var h := 300.0 if on else 300.0 + 150.0 + 8.0 + chat_edit.get_combined_minimum_size().y + 8.0
	left_panel.custom_minimum_size.y = h
	right_panel.custom_minimum_size.y = h


func _wrapped(l: Label) -> Label:
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return l


func _scroll(inner: Control, size: Vector2) -> Control:
	var s := ScrollContainer.new()
	s.custom_minimum_size = size
	s.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED   # длинные строки — переносом, не прокруткой
	inner.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s.add_child(inner)
	return UI.panel(s)


# «Играть»: своя комната на сервере — выбор героев, там режим и кто на местах (бот, второй игрок за компьютером,
# открыть людям из лобби). Старый сервер без room_setup — как раньше, партия с ботом.
func _play() -> void:
	if app.session.server_features.has("room_setup"):
		app.send({"type": "play"})
	else:
		app.send({"type": "bot_game", "level": str(Settings.get_value("bot", "level", "normal"))})


func _toggle_seek() -> void:
	seeking = not seeking
	app.send({"type": "seek" if seeking else "unseek"})
	_refresh_buttons()


func _refresh_buttons() -> void:
	if seek_btn != null:
		seek_btn.text = app.assets.text("lobby.unseek" if seeking else "lobby.seek")


func on_message(msg: Dictionary) -> void:
	var t = app.assets
	match msg.get("type"):
		"lobby":
			data = msg
			_sync_chat()
			_refresh()
		"lobby_chat_log":
			chat_lines = msg.get("lines", [])
			_refresh_chat()
		"lobby_chat":
			chat_lines.append(msg)
			chat_lines = chat_lines.slice(-50)
			_refresh_chat()
		"challenged":
			incoming = msg
			_refresh_popup()
		"challenge_over":
			incoming = null
			outgoing = null
			_refresh_popup()
		"full":
			notice = t.text("lobby.full")
			_refresh()
		"declined":
			notice = t.text_args("lobby.declined.%s" % str(msg.get("why")), {"name": outgoing if outgoing else "?"})
			outgoing = null
			_refresh_popup()
			_refresh()


func _refresh() -> void:
	var t = app.assets
	var me = data.get("you")
	var my_name := ""
	for p in data.get("players", []):
		if p.get("id") == me:
			my_name = p.get("name", "")
	head.text = "%s — %s" % [data.get("server", ""), t.text_args("lobby.me", {"name": my_name})]
	if app.hosting_lan():                 # своя игра для сети: другим — адрес этого компьютера
		head.text += "   " + t.text_args("lobby.lan_address", {"addr": app.lan_address()})
	notice_label.text = notice
	UI.clear(players_box)
	var players: Array = data.get("players", [])
	players_box.add_child(UI.label(t.text_args("lobby.players", {"n": players.size()}), 18, UI.ACCENT))
	var others := 0
	for p in players:
		if p.get("id") == me:
			continue
		others += 1
		var status: String = t.text("lobby.st." + str(p.get("status", "lobby")))
		var row := UI.hbox([UI.label("%s  —  %s" % [p.get("name", "?"), status], 16)])
		if p.get("status") in ["lobby", "seeking"]:
			var who: String = p.get("name", "?")
			row.add_child(UI.button(t.text("lobby.challenge"), func():
				outgoing = who
				notice = ""
				app.send({"type": "challenge", "to": p.get("id")})
				_refresh_popup()))
		players_box.add_child(row)
	if others == 0:
		players_box.add_child(_wrapped(UI.label(t.text("lobby.no_players"), 15, UI.DIM)))
	UI.clear(games_box)
	var games: Array = data.get("games", [])
	games_box.add_child(UI.label(t.text_args("lobby.games", {"n": games.size()}), 18, UI.ACCENT))
	for g in games:
		games_box.add_child(_game_row(g))
	if games.is_empty():
		games_box.add_child(_wrapped(UI.label(t.text("lobby.no_games"), 15, UI.DIM)))


func _game_row(g: Dictionary) -> Control:
	var t = app.assets
	var sides := []
	for pid in ["blue", "blue2", "red", "red2"]:
		if g.has(pid):
			var s: Dictionary = g[pid]
			var who: String = s.get("name", "") if s.get("name") else t.text("net.free_seat")
			if s.get("name") == "bot":
				who = t.text("name.bot")
			sides.append("%s (%s)" % [who, t.text("hero." + str(s.get("hero")))])
	var phase: String = g.get("phase", "")
	var st: String = t.text_args("lobby.g.play", {"t": "%d:%02d" % [int(g.get("time", 0)) / 60, int(g.get("time", 0)) % 60]}) \
		if phase == "play" else t.text("lobby.g." + ("pick" if phase == "lobby" else phase))
	var row := UI.hbox([UI.label("%s — %s" % [" / ".join(sides), st], 15)])
	var room = g.get("room")
	if int(g.get("open", 0)) > 0 and phase == "lobby":     # открытая комната со свободным местом — войти
		row.add_child(UI.button(t.text("lobby.join_team"), func():
			app.send({"type": "join", "room": room, "role": "player", "name": app.player_name()})))
	row.add_child(UI.button(t.text("lobby.watch"), func():
		app.send({"type": "join", "room": room, "role": "spectator", "name": app.player_name()})))
	return row


func _refresh_chat() -> void:
	UI.clear(chat_box)
	if chat_lines.is_empty():
		chat_box.add_child(_wrapped(UI.label(app.assets.text("lobby.chat_empty"), 14, UI.DIM)))
	for line in chat_lines:
		chat_box.add_child(_wrapped(UI.label("%s: %s" % [line.get("name", "?"), line.get("text", "")], 14)))


func _refresh_popup() -> void:
	var t = app.assets
	UI.clear(popup)
	popup.visible = incoming != null or outgoing != null
	if incoming != null:
		var from = incoming.get("from")
		popup.add_child(UI.vbox([
			UI.label(t.text_args("lobby.challenged", {"name": incoming.get("name", "?")}), 20, UI.ACCENT),
			UI.hbox([
				UI.button(t.text("lobby.accept"), func():
					app.send({"type": "answer", "from": from, "accept": true})
					incoming = null
					_refresh_popup()),
				UI.button(t.text("lobby.decline"), func():
					app.send({"type": "answer", "from": from, "accept": false})
					incoming = null
					_refresh_popup())])]))
	elif outgoing != null:
		popup.add_child(UI.vbox([
			UI.label(t.text_args("lobby.waiting", {"name": outgoing}), 20, UI.ACCENT),
			UI.button(t.text("lobby.cancel"), func():
				app.send({"type": "cancel"})
				outgoing = null
				_refresh_popup())]))


# Строка над кнопками (отказ сервера, вышли из комнаты с причиной); app/nav.gd go_home(note), main.gd show_error.
func show_note(text: String) -> void:
	notice = text
	if notice_label != null:
		notice_label.text = text


func entered_room() -> void:
	seeking = false
	incoming = null
	outgoing = null
	notice = ""
	_refresh_buttons()
	_refresh_popup()
