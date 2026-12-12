# Лобби комнаты: места, выбор героев (задача 3.3) — образец duel/pick (модель), duel/pick_control.py.
# room_state.pick: {pool, stages: ["lock", "ready"], sides: {blue|red: {preview, hero, stage, bot, owners}}}.
# Своя сторона (если мы в owners): щелчок по герою — preview; «Забить» / «Готов» — advance; отмена — back.
# 2×2: на свободное место — бот (seat_bot), убрать — снова.
extends Control

const UI = preload("res://scripts/ui/ui.gd")

var app
var room := {}
var root: VBoxContainer


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	root = UI.vbox([], 10)
	root.position = Vector2(30, 20)
	add_child(root)


func show_room(r: Dictionary) -> void:
	room = r
	_refresh()


func _side_of(pid) -> String:
	return "" if pid == null else ("blue" if str(pid).begins_with("blue") else "red")


func _refresh() -> void:
	var t = app.assets
	UI.clear(root)
	var title: String = t.text("net.lobby_title")
	if not app.local:                     # своя игра — без «сервер, комната»
		title += "  —  " + t.text_args("net.room_on", {"server": app.server_name, "room": int(room.get("room", 0))})
	root.add_child(UI.label(title, 22, UI.ACCENT))
	var pick: Dictionary = room.get("pick", {}) if room.get("pick") is Dictionary else {}
	var seats: Dictionary = room.get("seats", {}) if room.get("seats") is Dictionary else {}
	var cols := UI.hbox([], 30)
	for side in ["blue", "red"]:
		cols.add_child(_side_column(side, pick, seats))
	root.add_child(cols)
	var mine := _side_of(app.seat)
	var side_info: Dictionary = pick.get("sides", {}).get(mine, {})
	if app.seat != null and _is_owner(side_info):
		root.add_child(_hero_grid(pick, mine, side_info))
		root.add_child(_actions(pick, mine, side_info))
	elif app.seat == null:
		root.add_child(UI.label(t.text("net.watch_hint"), 16, UI.DIM))
	root.add_child(UI.hbox([UI.button(t.text("net.btn_leave"), func(): app.leave_room())]))


func _is_owner(side_info: Dictionary) -> bool:
	return app.seat in side_info.get("owners", [])


func _side_column(side: String, pick: Dictionary, seats: Dictionary) -> Control:
	var t = app.assets
	var info: Dictionary = pick.get("sides", {}).get(side, {})
	var col := UI.vbox([], 6)
	col.custom_minimum_size = Vector2(440, 0)
	var hero = info.get("hero") if info.get("hero") else info.get("preview")
	var stage: int = int(info.get("stage", 0))
	var state_txt: String = t.text("pick.ready_done") if stage >= 2 else (t.text("pick.locked") if stage == 1 else t.text("pick.choosing"))
	if info.get("bot"):
		state_txt += "  (" + t.text("pick.bot_side") + ")"
	col.add_child(UI.label("%s: %s" % [t.text("hero." + str(hero)) if hero else "—", state_txt], 20, UI.TEAM[side]))
	for pid in [side, side + "2"]:
		if not seats.has(pid):
			continue
		var s: Dictionary = seats[pid]
		var who: String
		match s.get("who"):
			"human":
				who = s.get("name", "") if s.get("name") else t.text("acc.guest_default")
			"bot":
				who = t.text("name.bot")
			"away":
				who = "%s (%s)" % [s.get("name", ""), t.text("net.away")]
			_:
				who = t.text("net.free_seat")
		if pid == app.seat:
			who += "  (" + t.text("net.you") + ")"
		var row := UI.hbox([UI.label("%s: %s" % [t.text("name." + pid), who], 16)])
		if room.get("mode") == "2v2" and app.seat != null and s.get("who") in [null, "bot"]:
			var on: bool = s.get("who") == null
			row.add_child(UI.button(t.text("team.add_bot" if on else "team.remove_bot"), func():
				app.send({"type": "seat_bot", "seat": pid, "on": on})))
		col.add_child(row)
	return col


func _hero_grid(pick: Dictionary, side: String, info: Dictionary) -> Control:
	var t = app.assets
	var grid := GridContainer.new()
	grid.columns = 6
	grid.add_theme_constant_override("h_separation", 8)
	var locked: bool = int(info.get("stage", 0)) > 0
	var colors: Dictionary = app.assets.content.get("config", {}).get("HERO_COLOR", {})
	for hero in pick.get("pool", []):
		var b := UI.button(t.text("hero." + str(hero)), func():
			app.send({"type": "draft", "side": side, "action": "preview", "hero": hero}), 18)
		b.custom_minimum_size = Vector2(140, 48)
		b.disabled = locked
		var c = colors.get(hero)
		if c is Array:
			b.add_theme_color_override("font_color", Color8(int(c[0]), int(c[1]), int(c[2])))
		if hero == info.get("preview"):
			b.add_theme_stylebox_override("normal", _selected_box())
		grid.add_child(b)
	return grid


func _selected_box() -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = Color8(60, 55, 30)
	s.border_color = UI.ACCENT
	s.set_border_width_all(2)
	s.set_corner_radius_all(6)
	return s


func _actions(pick: Dictionary, side: String, info: Dictionary) -> Control:
	var t = app.assets
	var stages: Array = pick.get("stages", ["lock", "ready"])
	var stage: int = int(info.get("stage", 0))
	var row := UI.hbox([], 12)
	if stage < stages.size():
		row.add_child(UI.button(t.text("pick.do." + str(stages[stage])), func():
			app.send({"type": "draft", "side": side, "action": "advance"}), 20))
	if stage > 0:
		row.add_child(UI.button(t.text("pick.undo." + str(stages[stage - 1])), func():
			app.send({"type": "draft", "side": side, "action": "back"}), 20))
	return row
