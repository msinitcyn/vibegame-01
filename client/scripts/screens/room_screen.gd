# Лобби комнаты и выбор героев — по образцу duel/screen_pick.py: один экран на две половины.
#
# У стороны своя земля-фон (content config HERO_LAND), сетка героев пула со спрайтами (units.gd), карточка
# выбранного героя (heroes.card_stats и иконки кастов icons/<вид>.png) и кнопки этапов внизу половины.
# Ряд мест сверху: имена, «(you)», бот/свободно; в 2×2 на свободное место — бот (seat_bot).
#
# Данные — room_state.pick из duel/pick/model.py: {pool, stages: ["lock", "ready"], exclusion,
# sides: {blue|red: {preview, hero, stage, bot, owners}}}. Клик по герою — draft/preview, кнопка этапа —
# draft/advance|back. За одним компьютером (app.hotseat) кликабельны обе половины, по сети — только своя;
# в хотсите к сообщению добавлено поле seat, чтобы сервер отдал его нужному месту (duel/server/room.py).
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Units = preload("res://scripts/render/units.gd")

const TOP := 0.0                     # ряд мест сверху
const MARGIN := 12.0                  # отступ половины
const GAP := 6.0                      # между героями в сетке
const GRID_MAX := 72.0                # значок героя, пикс (меньше, если не влезает по ширине)
const GRID_COLS := 8                  # больше в ряд не ставим: 24 героя — 3 ряда
const ACTION_H := 38.0                # строка кнопок стороны
const CARD_GAP := 10.0                # сетка → карточка, карточка → кнопки

var app
var room := {}
var units
var _sig := ""
var _cards := {}
var _leave: Button
var _focus := {"blue": "", "red": ""}
var _bgs := {}
var _hits: Array = []      # [кнопка, действие]: клик ловим и в _input, если GUI не дошёл


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	units = Units.new(a.assets)
	tree_entered.connect(func():
		if not room.is_empty():
			_sig = ""
			_refresh())


func _input(e: InputEvent) -> void:
	if e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT and e.pressed:
		for h in _hits:
			var b = h[0]
			if not is_instance_valid(b):
				continue
			if b.is_visible_in_tree() and b.get_global_rect().has_point(e.position):
				h[1].call()
				get_viewport().set_input_as_handled()
				return
		for side in ["blue", "red"]:
			if _focus[side] != "" and _cards.has(side):
				var card: Control = _cards[side]
				if card.get_global_rect().has_point(e.position):
					_focus[side] = ""
					_build_card(side)
					return


func _button(text: String, cb: Callable, size := 16) -> Button:
	var b := UI.button(text, cb, size)
	_hits.append([b, cb])
	return b


func _unhandled_input(e: InputEvent) -> void:
	if not (e is InputEventKey) or not e.pressed or e.echo:
		return
	match e.keycode:
		KEY_ESCAPE:
			app.leave_room()
		KEY_A:
			_move("blue", -1)
		KEY_D:
			_move("blue", 1)
		KEY_LEFT:
			_move("red", -1)
		KEY_RIGHT:
			_move("red", 1)
		KEY_W:
			_cast_step("blue", -1)
		KEY_S:
			_cast_step("blue", 1)
		KEY_UP:
			_cast_step("red", -1)
		KEY_DOWN:
			_cast_step("red", 1)
		KEY_ENTER, KEY_SPACE:
			_act_first("blue")
		KEY_KP_ENTER:
			_act_first("red")


func _move(side: String, step: int) -> void:
	var pool: Array = _pick().get("pool", [])
	if pool.is_empty():
		return
	var cur := _current(side)
	var i: int = pool.find(cur) if cur in pool else 0
	_send_draft(side, "preview", str(pool[(i + step + pool.size()) % pool.size()]))


func _cast_step(side: String, step: int) -> void:
	var casts := _casts(_current(side))
	if casts.is_empty():
		return
	var cur: String = _focus[side]
	var i: int = casts.find(cur) if cur in casts else -1
	var j := (i + step + 1 + casts.size()) % casts.size() if i >= 0 else (0 if step > 0 else casts.size() - 1)
	_focus[side] = str(casts[j])
	_build_card(side)


func _act_first(side: String) -> void:
	for a in _actions(side):
		_send_draft(side, str(a[0]))
		return


func show_room(r: Dictionary) -> void:
	room = r
	var sig := JSON.stringify({
		"mode": r.get("mode"),
		"pick": r.get("pick"),
		"seats": r.get("seats"),
	})
	if sig != _sig:
		_sig = sig
		_refresh()


# ------------------------------------------------------------------ данные

func _pick() -> Dictionary:
	var p = room.get("pick")
	return p if p is Dictionary else {}


func _seats() -> Dictionary:
	var s = room.get("seats")
	return s if s is Dictionary else {}


func _side_info(side: String) -> Dictionary:
	var sides = _pick().get("sides", {})
	var info = sides.get(side) if sides is Dictionary else null
	return info if info is Dictionary else {}


func _stages() -> Array:
	var s = _pick().get("stages", ["lock", "ready"])
	return s if s is Array else ["lock", "ready"]


func _info_hero(side: String) -> String:
	var info := _side_info(side)
	var h = info.get("hero")
	return str(h) if h != null and str(h) != "" else ""


func _held(side: String) -> String:
	var info := _side_info(side)
	if bool(info.get("bot")):
		return _info_hero(side)
	return _info_hero(side) if int(info.get("stage", 0)) > 0 else ""


func _current(side: String) -> String:
	var h := _held(side)
	if h != "":
		return h
	var p = _side_info(side).get("preview")
	return str(p) if p != null else ""


func _blocked(side: String) -> Dictionary:
	var out := {}
	var other := "red" if side == "blue" else "blue"
	var oh := _held(other)
	if oh == "":
		return out
	var by_hero: bool = str(_pick().get("exclusion", "faction")) == "hero"
	for h in _pick().get("pool", []):
		var hero := str(h)
		if (by_hero and hero == oh) or (not by_hero and _faction(hero) == _faction(oh)):
			out[hero] = true
	return out


func _faction(hero: String) -> String:
	var f = app.assets.content.get("heroes", {}).get("faction", {}).get(hero)
	return str(f) if f != null else hero


func _interactive(side: String) -> bool:
	if app.seat == null:
		return false
	if app.hotseat:                       # за одним компьютером обе половины — свои
		return true
	var owners = _side_info(side).get("owners", [])
	return owners is Array and owners.has(str(app.seat))


func _actions(side: String) -> Array:
	var info := _side_info(side)
	if not _interactive(side):
		return []
	var stages := _stages()
	var out := []
	if bool(info.get("bot")):
		if _info_hero(side) == "":
			if not _blocked(side).has(str(info.get("preview", ""))):
				out.append(["advance", "pick.do.bot"])
		else:
			out.append(["back", "pick.undo.bot"])
		return out
	var stage: int = int(info.get("stage", 0))
	if stage < stages.size() and (stage > 0 or not _blocked(side).has(str(info.get("preview", "")))):
		out.append(["advance", "pick.do." + str(stages[stage])])
	if stage > 0:
		out.append(["back", "pick.undo." + str(stages[stage - 1])])
	return out


func _status_text(side: String) -> String:
	var t = app.assets
	var info := _side_info(side)
	if bool(info.get("bot")):
		return t.text("pick.chosen") if _info_hero(side) != "" else t.text("pick.bot_side")
	var stage: int = int(info.get("stage", 0))
	if stage >= _stages().size():
		return t.text("pick.ready_done")
	if stage > 0:
		return t.text("pick.chosen")
	return t.text("pick.choosing")


func _cfg() -> Dictionary:
	return app.assets.content.get("config", {})


func _hero_color(hero: String) -> Color:
	var c = _cfg().get("HERO_COLOR", {}).get(hero)
	if c is Array and c.size() >= 3:
		return Color8(int(c[0]), int(c[1]), int(c[2]))
	return UI.TEXT


func _sprite(hero: String) -> String:
	return str(_cfg().get("HERO_SPRITE", {}).get(hero, ""))


func _land_texture(hero: String):
	var hl = _cfg().get("HERO_LAND", {}).get(hero)
	if hl is Array and hl.size() > 0:
		var n := str(hl[0]).trim_prefix("bg_")
		var tile = app.assets.texture("sprites/tile_%s.png" % n)
		if tile != null:
			return tile
		return app.assets.texture("sprites/%s.png" % str(hl[0]))
	return null


func _casts(hero: String) -> Array:
	var shops: Dictionary = app.assets.content.get("shops", {})
	var shop = shops.get(hero)
	if shop == null:
		shop = shops.get(_faction(hero))
	var casts = shop.get("casts", []) if shop is Dictionary else []
	return casts if casts is Array else []


# ------------------------------------------------------------------ кадр

func _refresh() -> void:
	if not is_inside_tree():
		return
	UI.clear(self)
	_hits.clear()
	_cards.clear()
	_leave = null
	if _focus.get("blue", "") == "__reset": pass
	var vp := get_viewport_rect().size
	var w: float = maxf(vp.x, 800.0)
	var h: float = maxf(vp.y, 600.0)
	var half_w := w / 2.0
	var half_h := h - TOP
	var actions_y := half_h - MARGIN - ACTION_H
	for i in 2:
		var side: String = "blue" if i == 0 else "red"
		var half := Control.new()
		half.position = Vector2(i * half_w, TOP)
		half.size = Vector2(half_w, half_h)
		half.clip_contents = true
		add_child(half)
		var bg := LandBack.new()
		bg.tex = _land_texture(_current(side))
		bg.tint = _hero_color(_current(side))
		bg.size = Vector2(half_w, half_h)
		half.add_child(bg)
		_bgs[side] = bg
		var layout := MenuButton.new()
		layout.text = _device_text(side)
		layout.focus_mode = Control.FOCUS_NONE
		layout.position = Vector2(MARGIN, 6)
		layout.size = Vector2(half_w - 2.0 * MARGIN, 34)
		var pop := layout.get_popup()
		pop.add_item("Keyboard left + mouse", 0)
		pop.add_item("Keyboard right", 1)
		var seats: Dictionary = _seats()
		var info: Dictionary = seats.get(side, {}) if seats.get(side) is Dictionary else {}
		var pads := Input.get_connected_joypads()
		for pi in pads.size():
			pop.add_item("Gamepad %d" % (pi + 1), 100 + int(pads[pi]))
		if room.get("mode") == "1v1" and side == "red":
			pop.add_item("Bot (normal)", 2)
		elif room.get("mode") == "2v2":
			pop.add_item("Bot (normal)", 2)
			if info.get("who") == "bot":
				pop.add_item("Remove bot", 3)
		pop.id_pressed.connect(func(id):
			if id <= 1:
				var want := "g_" if id == 0 else "g2_"
				var other := "red" if side == "blue" else "blue"
				if str(app.hotseat_devices.get(other, "")) == want:
					app.hotseat_devices[other] = "g2_" if want == "g_" else "g_"
				app.hotseat_devices[side] = want
			elif id >= 100:
				var other := "red" if side == "blue" else "blue"
				app.hotseat_devices[side] = "pad:%d" % (id - 100)
				if str(app.hotseat_devices.get(other, "")).begins_with("pad:"):
					app.hotseat_devices[other] = "g2_" if side == "blue" else "g_"
			elif id == 2 and room.get("mode") == "1v1":
				app.start_bot_room()
			elif id == 2:
				app.send({"type": "seat_bot", "seat": side, "on": true})
			elif id == 3:
				app.send({"type": "seat_bot", "seat": side, "on": false})
			_refresh())
		half.add_child(layout)

		var grid := _hero_grid(side, half_w)
		half.add_child(grid)

		var card := Control.new()
		card.position = Vector2(MARGIN, grid.position.y + grid.size.y + CARD_GAP)
		card.size = Vector2(half_w - 2.0 * MARGIN, actions_y - CARD_GAP - card.position.y)
		half.add_child(card)
		_cards[side] = card
		_build_card(side)

		var row := _actions_row(side, half_w)
		row.position = Vector2(0, actions_y)
		half.add_child(row)



func _add_leave(w: float) -> void:
	var b := _button("←", func(): app.leave_room(), 18)
	b.position = Vector2(w / 2.0 - 24, 6)
	b.size = Vector2(48, 34)
	add_child(b)


func _seat_bar(w: float) -> Control:
	var t = app.assets
	var bar := Control.new()
	bar.size = Vector2(w, TOP)
	var bg := ColorRect.new()
	bg.color = Color8(14, 16, 22)
	bg.size = bar.size
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bar.add_child(bg)
	var line := ColorRect.new()
	line.color = Color8(70, 64, 44)
	line.position = Vector2(0, TOP - 2.0)
	line.size = Vector2(w, 2)
	line.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bar.add_child(line)

	var row := UI.hbox([], 12)
	row.position = Vector2(12, 3)
	row.size = Vector2(w - 24, TOP - 8)
	var left := _seat_group("blue")
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(left)

	var center := VBoxContainer.new()
	center.add_theme_constant_override("separation", 2)
	center.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	var title := UI.label(t.text("net.lobby_title"), 14, UI.ACCENT)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	center.add_child(title)
	var leave := _button(t.text("net.btn_leave"), func(): app.leave_room(), 12)
	leave.custom_minimum_size = Vector2(86, 21)
	center.add_child(leave)
	row.add_child(center)

	var right := _seat_group("red")
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(right)
	bar.add_child(row)
	return bar


func _device_text(side: String) -> String:
	var seats: Dictionary = _seats()
	var info: Dictionary = seats.get(side, {}) if seats.get(side) is Dictionary else {}
	var who := ""
	var t = app.assets
	match info.get("who"):
		"human": who = str(info.get("name", ""))
		"bot": who = "bot"
		"away": who = "away"
		_: who = "free"
	var dev: String = t.text("seats.kb_left") if str(app.hotseat_devices.get(side, "g_")) == "g_" else t.text("seats.kb_right")
	if who == "bot":                              # бот — «Bot — normal», без раскладки и имени
		var level := str(info.get("level", preload("res://scripts/settings.gd").get_value("bot", "level", "normal")))
		return t.text_args("seats.bot_level", {"level": t.text("bot_level." + level)}) + "  ·  " + _status_text(side)
	var caps: Dictionary = room.get("captains", {}) if room.get("captains") is Dictionary else {}
	var team := "blue" if side.begins_with("blue") else "red"
	if str(caps.get(team, "")) == side:
		dev = "★ " + dev
	var extra := who
	if who == "human" or who != "free":
		extra += " · " + _status_text(side)
	return dev + ("  ·  " + extra if extra != "" else "")


func _seat_group(side: String) -> Control:
	var t = app.assets
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 1)
	var layout_label := UI.label("Keyboard left + mouse" if side == "blue" else "Keyboard right", 13, UI.DIM)
	layout_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT if side == "red" else HORIZONTAL_ALIGNMENT_LEFT
	layout_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	col.add_child(layout_label)
	var seats := _seats()
	for pid in [side, side + "2"]:
		if not seats.has(pid):
			continue
		var s = seats[pid]
		if not (s is Dictionary):
			s = {}
		var who: String
		match s.get("who"):
			"human":
				who = str(s.get("name", "")) if s.get("name") else t.text("acc.guest_default")
			"bot":
				who = t.text("name.bot")
			"away":
				who = "%s (%s)" % [s.get("name", ""), t.text("net.away")]
			_:
				who = t.text("net.free_seat")
		if pid == app.seat:
			who += "  (" + t.text("net.you") + ")"
		var line := HBoxContainer.new()
		line.alignment = BoxContainer.ALIGNMENT_BEGIN if side == "blue" else BoxContainer.ALIGNMENT_END
		line.add_theme_constant_override("separation", 6)
		line.add_child(UI.label("%s: %s" % [t.text("name." + str(pid)), who], 14, UI.TEAM[side]))
		var on: bool = s.get("who") == null
		if room.get("mode") == "2v2" and app.seat != null \
				and (s.get("who") == null or s.get("who") == "bot"):
			var bot := UI.button(t.text("team.add_bot" if on else "team.remove_bot"),
				func(): app.send({"type": "seat_bot", "seat": pid, "on": on}), 11)
			bot.custom_minimum_size = Vector2(58, 20)
			line.add_child(bot)
		col.add_child(line)
	return col


# ------------------------------------------------------------------ сетка героев

func _hero_grid(side: String, half_w: float) -> Control:
	var grid := Control.new()
	var pool = _pick().get("pool", [])
	if not (pool is Array):
		pool = []
	var n: int = pool.size()
	if n == 0:
		return grid
	var cols: int = maxi(1, mini(n, GRID_COLS))
	var size: float = minf(GRID_MAX, (half_w - 2.0 * MARGIN - (cols - 1) * GAP) / cols)
	var rows: int = ceili(float(n) / cols)
	var gw: float = cols * size + (cols - 1) * GAP
	var gh: float = rows * size + (rows - 1) * GAP
	grid.position = Vector2((half_w - gw) / 2.0, 48.0)
	grid.size = Vector2(gw, gh)

	var info := _side_info(side)
	var cur := _current(side)
	var held := _held(side)
	var blocked := _blocked(side)
	var can_click: bool = _interactive(side) and int(info.get("stage", 0)) == 0
	for i in n:
		var hero := str(pool[i])
		var tile := HeroTile.new()
		tile.units = units
		tile.hero = hero
		tile.sprite = _sprite(hero)
		tile.color = _hero_color(hero)
		tile.flip = side == "red"
		tile.selected = hero == cur
		tile.held = hero == held
		tile.blocked = blocked.has(hero)
		tile.interactive = can_click
		tile.position = Vector2((i % cols) * (size + GAP), (i / cols) * (size + GAP))
		tile.size = Vector2(size, size)
		tile.tooltip_text = _t("hero." + hero, hero)
		tile.on_click = _clicker(side, hero)
		grid.add_child(tile)
	return grid


func _clicker(side: String, hero: String) -> Callable:
	return func():
		if not _interactive(side) or int(_side_info(side).get("stage", 0)) > 0:
			return
		_focus[side] = ""
		_send_draft(side, "preview", hero)


func _hoverer(_side: String, _hero: String) -> Callable:
	return func(_on: bool): pass


func _send_draft(side: String, action: String, hero := "") -> void:
	var msg := {"type": "draft", "side": side, "action": action}
	if hero != "":
		msg["hero"] = hero
	if app.hotseat:                   # одно соединение на два места: сервер раздаёт по полю seat
		msg["seat"] = side
	app.send(msg)


func _actions_row(side: String, half_w: float) -> Control:
	var t = app.assets
	var row := HBoxContainer.new()
	row.alignment = BoxContainer.ALIGNMENT_CENTER
	row.add_theme_constant_override("separation", 10)
	row.size = Vector2(half_w, ACTION_H)
	var acts := _actions(side)
	if acts.is_empty():
		var text := ""
		if app.seat == null:
			text = t.text("net.watching") if side == "blue" else ""
		elif not _interactive(side):
			text = _status_text(side)
		if text != "":
			row.add_child(UI.label(text, 14, UI.DIM))
	for a in acts:
		var action: String = str(a[0])
		var b := _button(t.text(str(a[1])), func(): _send_draft(side, action), 16)
		b.custom_minimum_size = Vector2(154, 34)
		if action == "advance":
			b.add_theme_color_override("font_color", UI.ACCENT)
		row.add_child(b)
	return row


# ------------------------------------------------------------------ карточка героя

func _display_hero(side: String) -> String:
	return _current(side) if _current(side) != "" else str(_side_info(side).get("preview", ""))


func _build_card(side: String) -> void:
	var t = app.assets
	var card: Control = _cards.get(side)
	if card == null:
		return
	UI.clear(card)
	var hero := _display_hero(side)
	if hero == "":
		card.add_child(UI.label("—", 18, UI.DIM))
		return
	var color := _hero_color(hero)
	var info := _side_info(side)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 4)
	box.position = Vector2(8, 0)
	box.size = card.size - Vector2(16, 0)
	card.add_child(box)

	var header := HBoxContainer.new()
	var hp := PanelContainer.new()
	hp.add_theme_stylebox_override("panel", _plate(Color(0.03, 0.035, 0.055, 0.7), 3.0))
	if side == "blue":
		var push := Control.new()
		push.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		header.add_child(push)
		header.add_child(hp)
	else:
		header.add_child(hp)
		var push2 := Control.new()
		push2.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		header.add_child(push2)
	var name := UI.label(_t("hero." + hero, hero), 21, color)
	name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	name.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT if side == "blue" else HORIZONTAL_ALIGNMENT_LEFT
	var lines := VBoxContainer.new()             # имя и под ним статус (бот / забит / готов) — в одной подложке
	lines.add_theme_constant_override("separation", 0)
	lines.add_child(name)
	var status := _status_text(side)
	if int(info.get("stage", 0)) > 0 or bool(info.get("bot")):
		var st := UI.label(status, 13, UI.DIM)
		st.horizontal_alignment = name.horizontal_alignment
		lines.add_child(st)
	hp.add_child(lines)
	box.add_child(header)

	var focus: String = _focus[side]
	if focus != "":
		var demo := SubViewportContainer.new()
		demo.custom_minimum_size = Vector2(300, 190)
		demo.stretch = true
		demo.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		var vp := SubViewport.new()
		vp.size = Vector2i(1000, 500)
		vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		var rs := preload("res://scripts/screens/replay_screen.gd").new()
		rs.setup(app, focus, Callable(), false, true, 1000, 500)
		vp.add_child(rs)
		demo.add_child(vp)
		box.add_child(demo)
	else:
		var view := SpriteView.new()
		view.units = units
		view.sprite = _sprite(hero)
		view.flip = side == "red"
		view.custom_minimum_size = Vector2(0, 158)
		view.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		box.add_child(view)

	var spells := CenterContainer.new()
	spells.add_child(_casts_grid(hero, side))
	box.add_child(spells)
	if focus != "":
		box.add_child(UI.label(app.assets.item_name(focus), 18, color))
		var info2: Dictionary = app.assets.content.get("items", {}).get(focus, {})
		var bits := []
		if info2.get("mana") != null: bits.append("Mana %s" % str(info2["mana"]))
		if info2.get("range") != null: bits.append("Range %s" % str(info2["range"]))
		if info2.get("charges") != null: bits.append("Charges %s" % str(info2["charges"]))
		if not bits.is_empty():
			box.add_child(UI.label("   ".join(bits), 12, UI.DIM))
		var help := UI.label(app.assets.item_help(focus), 12, UI.TEXT)
		help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		help.custom_minimum_size = Vector2(card.size.x, 0)
		box.add_child(help)
	else:
		var stats_panel := PanelContainer.new()
		stats_panel.add_theme_stylebox_override("panel", _plate(Color(0.03, 0.035, 0.055, 0.62), 4.0))
		stats_panel.add_child(_stats_box(hero))
		box.add_child(stats_panel)


func _casts_grid(hero: String, side: String) -> Control:
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 5)
	for kind in _casts(hero):
		var k := str(kind)
		var tex = app.assets.texture("icons/%s.png" % k)
		var cell: Control
		var icon := TextureRect.new()
		icon.texture = tex
		icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		icon.custom_minimum_size = Vector2(40, 40)
		cell = icon
		cell.tooltip_text = app.assets.item_name(k)
		var b := Button.new()
		b.flat = true
		b.focus_mode = Control.FOCUS_NONE
		b.custom_minimum_size = Vector2(44, 44)
		b.add_child(cell)
		var cb := func(): _focus[side] = "" if _focus[side] == k else k; _build_card(side)
		b.pressed.connect(cb)
		_hits.append([b, cb])
		grid.add_child(b)
	return grid


func _plate(c: Color, radius: float) -> StyleBoxFlat:
	var st := StyleBoxFlat.new()
	st.bg_color = c
	st.set_corner_radius_all(int(radius))
	st.content_margin_left = 6
	st.content_margin_right = 6
	st.content_margin_top = 2
	st.content_margin_bottom = 2
	return st


func _stats_box(hero: String) -> Control:
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 1)
	var rows = app.assets.content.get("heroes", {}).get("card_stats", {}).get(hero, [])
	if not (rows is Array):
		return box
	var flat := []
	var grow := []
	for row in rows:
		if not (row is Array) or row.size() < 2:
			continue
		if row.size() > 2 and str(row[2]) != "":
			grow.append(row)
		else:
			flat.append(row)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 10)
	for row in flat:
		grid.add_child(UI.label(_t("stat." + str(row[0]), str(row[0])), 12, UI.TEXT))
		grid.add_child(UI.label(str(row[1]), 12, Color8(150, 210, 255)))
	for row in grow:
		var line := HBoxContainer.new()
		line.add_child(UI.label(_t("stat." + str(row[0]), str(row[0])), 12, UI.TEXT))
		var v := UI.label(str(row[1]), 12, Color8(150, 210, 255))
		v.custom_minimum_size = Vector2(90, 0)
		v.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		line.add_child(v)
		var g := UI.label(str(row[2]), 11, Color8(120, 200, 120))
		g.custom_minimum_size = Vector2(100, 0)
		line.add_child(g)
		box.add_child(line)
	box.add_child(grid)
	return box


func _t(key: String, fallback: String) -> String:
	if app.assets == null:
		return fallback
	var s: String = app.assets.text(key)
	return fallback if s == key else s


# ------------------------------------------------------------------ рисование

# Земля-фон половины: бесшовный кусок текстуры земли героя (sprites/bg_*.png) и затемнение.
class LandBack extends Control:
	var tex: Texture2D
	var tint := Color(0.3, 0.3, 0.3)

	func _ready() -> void:
		mouse_filter = Control.MOUSE_FILTER_IGNORE
		texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED

	func _draw() -> void:
		draw_rect(Rect2(Vector2.ZERO, size), tint.darkened(0.35))
		if tex != null:
			# как tiled_image старого клиента: тайл 32×32 растянут вчетверо, без швов
			var ts := 128.0
			var x := 0.0
			while x < size.x:
				var y := 0.0
				while y < size.y:
					draw_texture_rect(tex, Rect2(Vector2(x, y), Vector2(ts, ts)), false)
					y += ts
				x += ts
		draw_rect(Rect2(Vector2.ZERO, size), Color(0.03, 0.035, 0.05, 0.22))


# Значок героя в сетке: цвет земли, спрайт (units.gd), имя героя в подсказке, «✓»/«LOCKED» и рамка выбора.
class HeroTile extends Control:
	const ACCENT := Color8(255, 210, 80)
	const LOCKED := Color8(230, 160, 160)
	const CHECK := Color8(190, 175, 255)

	var units
	var hero := ""
	var sprite := ""
	var color := Color.WHITE
	var flip := false
	var selected := false
	var held := false
	var blocked := false
	var interactive := false
	var on_click := Callable()
	var on_hover := Callable()

	func _ready() -> void:
		mouse_filter = Control.MOUSE_FILTER_STOP
		mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND if interactive else Control.CURSOR_ARROW
		gui_input.connect(_on_gui_input)
		resized.connect(queue_redraw)

	func _on_gui_input(event: InputEvent) -> void:
		if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
			if on_click.is_valid():
				on_click.call()
			accept_event()

	func _draw() -> void:
		draw_rect(Rect2(Vector2.ZERO, size), color.darkened(0.62))
		if blocked:
			draw_rect(Rect2(Vector2.ZERO, size), Color(0.05, 0.05, 0.07, 0.55))
		elif not selected:
			draw_rect(Rect2(Vector2.ZERO, size), Color(0.03, 0.04, 0.06, 0.18))
		if units != null and sprite != "":
			var tint := Color(1, 1, 1, 0.35 if blocked else 1.0)
			_draw_unit(tint)
		var border := color if selected else Color(0.24, 0.26, 0.34)
		draw_rect(Rect2(Vector2(1.5, 1.5), size - Vector2(3, 3)), border, false, 3.0 if selected else 1.5)
		if blocked:
			_tag("LOCKED", LOCKED)
		elif held:
			_tag("✓", CHECK)

	# units.draw_unit с отрицательной шириной в Godot 4.7 не зеркалит, а сдвигает спрайт вправо:
	# красную половину отражаем холстом.
	func _draw_unit(tint: Color) -> void:
		if flip:
			draw_set_transform(Vector2(size.x, 0), 0.0, Vector2(-1, 1))
			units.draw_unit(self, sprite, size * 0.5, size.x * 0.18, "idle", false, true, false, tint)
			draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
		else:
			units.draw_unit(self, sprite, size * 0.5, size.x * 0.18, "idle", false, true, false, tint)

	func _tag(text: String, col: Color) -> void:
		var f := get_theme_default_font()
		if f == null:
			return
		draw_string(f, Vector2(0, size.y - 3), text, HORIZONTAL_ALIGNMENT_CENTER, size.x, 11, col)


# Крупный спрайт героя на карточке.
class SpriteView extends Control:
	var units
	var sprite := ""
	var flip := false

	func _ready() -> void:
		mouse_filter = Control.MOUSE_FILTER_IGNORE
		resized.connect(queue_redraw)

	func _draw() -> void:
		var m := minf(size.x, size.y)
		if m <= 0:
			return
		draw_circle(size * 0.5, m * 0.42, Color(0.04, 0.05, 0.07, 0.55))
		if units != null and sprite != "":
			if flip:
				draw_set_transform(Vector2(size.x, 0), 0.0, Vector2(-1, 1))
				units.draw_unit(self, sprite, size * 0.5 + Vector2(0, m * 0.05), m * 0.16,
					"idle", false, true, false)
				draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
			else:
				units.draw_unit(self, sprite, size * 0.5 + Vector2(0, m * 0.05), m * 0.16,
					"idle", false, true, false)
