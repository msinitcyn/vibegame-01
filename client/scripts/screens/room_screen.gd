# Лобби комнаты и выбор героев — по образцу duel/screen_pick.py: один экран на две половины.
#
# У стороны своя земля-фон (content config HERO_LAND), сетка героев пула со спрайтами (units.gd), карточка
# выбранного героя (heroes.card_stats и иконки кастов icons/<вид>.png) и кнопки этапов внизу половины.
# Ряд мест сверху: имена, «(you)», бот/свободно; в 2×2 на свободное место — бот (seat_bot).
#
# Данные — room_state.pick из duel/pick/model.py: {pool, stages: ["lock", "ready"], exclusion,
# sides: {blue|red: {preview, hero, stage, bot, owners}}}. Клик по герою — draft/preview, кнопка этапа —
# draft/advance|back. Кликабельна только своя половина.
extends Control


const UI = preload("res://scripts/ui/ui.gd")
const Units = preload("res://scripts/render/units.gd")

const W := 1000.0                     # экран — сцена 1000×724 (main.gd STAGE); половина — 500
const H := 724.0
const MARGIN := 12.0                  # отступ половины
const GAP := 6.0                      # между героями в сетке
const GRID_MAX := 72.0                # значок героя, пикс (меньше, если не влезает по ширине)
const GRID_COLS := 8                  # больше в ряд не ставим: 24 героя — 3 ряда
const GRID_Y := 48.0                  # сетка героев под кнопкой устройства
const ACTION_H := 38.0                # строка кнопок стороны
const CARD_GAP := 10.0                # сетка → карточка, карточка → кнопки
const SLOT_H := 180.0                 # место под мага или сценку каста на карточке — одно, чтобы значки не прыгали

var app
var room := {}
var units
var read_only := false                # ролик: только показ — без меню устройства, кнопок и клавиш
# Каркас строится один раз (_build); show_room меняет в нём только то, что изменилось: кнопка под мышью
# не пропадает между нажатием и отпусканием, щелчки не теряются.
var _halves := {}                     # сторона -> {bg, device, device2, grid, tiles, card, actions, *_sig}
var mode_btn: Button                  # своя комната: режим 1×1 / 2×2 (room_setup.mode), посередине сверху
var open_btn: Button                  # сервер в сети: открыть свободные места людям из лобби (room_setup.open)
const MODE_GAP := 56.0                # место под кнопку режима между половинами
var _focus := {"blue": "", "red": ""} # открытый на карточке каст ("" — показан маг)
var _sig := ""


# Окно шире сцены: каждая половина шире на столько — синяя тянется влево до края окна, красная вправо;
# всё в половине (значки героев, карточка, кнопки) раскладывается по её настоящей ширине. В игре — поля окна
# (relayout), в ролике — что остаётся по бокам кадра (scene_player.gd).
var side_extra := 0.0:
	set(v):
		if absf(v - side_extra) < 0.5:
			return
		side_extra = v
		_place_halves()


func relayout() -> void:
	if not read_only:
		side_extra = app.margin


func _half_w() -> float:
	return W / 2.0 + side_extra


# Половины и всё, что зависит от их ширины; значки и карточка соберутся заново.
func _place_halves() -> void:
	var half_w := _half_w()
	for side in _halves:
		var h: Dictionary = _halves[side]
		var rect := Rect2(-side_extra if side == "blue" else W / 2.0, 0, half_w, H)
		for node in [h["half"], h["bg"]]:
			node.position = rect.position
			node.size = rect.size
		_place_devices(side, half_w)
		h["card"].size.x = half_w - 2.0 * MARGIN
		h["actions"].size = Vector2(half_w, ACTION_H)
		h["pool_sig"] = ""
		h["card_sig"] = ""
	if not room.is_empty():
		for side in _halves:
			_update_half(side)


# Кнопки «кто играет» половины: главное место стороны и (2×2) место напарника рядом; у середины — место под
# кнопку режима.
func _place_devices(side: String, half_w: float) -> void:
	var h: Dictionary = _halves[side]
	var a := MARGIN + (MODE_GAP if side == "red" else 0.0)
	var b := half_w - MARGIN - (MODE_GAP if side == "blue" else 0.0)
	var two := str(room.get("mode", "1v1")) == "2v2"
	var w := (b - a - 8.0) / 2.0 if two else b - a
	h["device"].clip_text = true
	h["device2"].clip_text = true
	h["device"].position = Vector2(a, 6)
	h["device"].size = Vector2(w, 34)
	h["device2"].position = Vector2(a + w + 8.0, 6)
	h["device2"].size = Vector2(w, 34)
	h["device2"].visible = two


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	units = Units.new(a.assets)
	set_process_unhandled_input(not read_only)
	_build()


func _unhandled_input(e: InputEvent) -> void:
	if not (e is InputEventKey) or not e.pressed or e.echo:
		return
	match e.keycode:
		KEY_ESCAPE:
			app.leave_room()
		KEY_A, KEY_LEFT:                      # стрелки и WASD — за свою сторону
			_move(_my_side(), -1)
		KEY_D, KEY_RIGHT:
			_move(_my_side(), 1)
		KEY_W, KEY_UP:
			_cast_step(_my_side(), -1)
		KEY_S, KEY_DOWN:
			_cast_step(_my_side(), 1)
		KEY_ENTER, KEY_SPACE, KEY_KP_ENTER:
			_act_first(_my_side())


func _my_side() -> String:
	return "red" if str(app.session.seat).begins_with("red") else "blue"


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
	_set_focus(side, str(casts[j]))


func _act_first(side: String) -> void:
	for a in _actions(side):
		_send_draft(side, str(a[0]))
		return


var queue_panel: PanelContainer
var queue_label: Label


# Сервер маленький: партий разом — не больше предела, остальные ждут по очереди (room_state.queue).
func _show_queue() -> void:
	if queue_panel == null:
		return
	var q = room.get("queue")
	queue_panel.visible = q is Dictionary
	if not q is Dictionary:
		return
	var text: String = _t("room.queue", "Everyone's ready! Our server is tiny for now — the game isn't even in beta yet — "
		+ "so it runs only {limit} games at once. You're #{pos} in line; the game starts by itself as soon as a spot frees up. "
		+ "Thanks for waiting!")
	var limit := int(q.get("limit", 0))
	if limit == 1:
		text = text.replace("{limit} games", "1 game")
	queue_label.text = text.replace("{limit}", str(limit)).replace("{pos}", str(int(q.get("pos", 1))))
	queue_panel.reset_size()
	queue_panel.position = Vector2((W - queue_panel.size.x) / 2.0, H * 0.42)


func show_room(r: Dictionary) -> void:
	room = r
	_show_queue()
	var sig := JSON.stringify({"mode": r.get("mode"), "pick": r.get("pick"), "seats": r.get("seats"),
		"captains": r.get("captains"), "seat": app.session.seat if not read_only else null})
	if sig != _sig:
		_sig = sig
		for side in _halves:
			_update_half(side)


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
	if info.get("bot") == true:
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
	return app.assets.faction(hero)


func _interactive(side: String) -> bool:
	if app.session.seat == null:
		return false
	return _acting_seat(side) != ""


# Каким своим местом действовать за сторону выбора (за одним компьютером своих мест несколько); "" — ничьим.
func _acting_seat(side: String) -> String:
	var owners = _side_info(side).get("owners", [])
	if not owners is Array:
		return ""
	for s in app.session.my_seats:
		if owners.has(str(s)):
			return str(s)
	return ""


func _actions(side: String) -> Array:
	var info := _side_info(side)
	if not _interactive(side):
		return []
	var stages := _stages()
	var out := []
	if info.get("bot") == true:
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


func phase_lobby() -> bool:
	return str(room.get("phase", "")) == "lobby"


func _status_text(side: String) -> String:
	var t = app.assets
	var info := _side_info(side)
	if info.get("bot") == true:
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
	return app.assets.hero_color(hero, UI.TEXT)


func _sprite(hero: String) -> String:
	return app.assets.hero_sprite(hero)


func _land_texture(hero: String):
	var ground: String = app.assets.hero_ground(hero)
	if ground == "":
		return null
	var tile = app.assets.texture("sprites/tile_%s.png" % ground)
	return tile if tile != null else app.assets.texture("sprites/bg_%s.png" % ground)


func _casts(hero: String) -> Array:
	var shops: Dictionary = app.assets.content.get("shops", {})
	var shop = shops.get(hero)
	if shop == null:
		shop = shops.get(_faction(hero))
	var casts = shop.get("casts", []) if shop is Dictionary else []
	return casts if casts is Array else []


# ------------------------------------------------------------------ каркас

func _build() -> void:
	var half_w := W / 2.0
	var actions_y := H - MARGIN - ACTION_H
	for i in 2:
		var side: String = "blue" if i == 0 else "red"
		var half := Control.new()
		half.position = Vector2(i * half_w, 0)
		half.size = Vector2(half_w, H)
		half.clip_contents = true
		half.mouse_filter = Control.MOUSE_FILTER_IGNORE
		var bg := LandBack.new()             # фон земли половины (под ней; размер — _place_halves)
		add_child(bg)
		add_child(half)

		var device := Button.new()            # кто играет местом; поверх — переключатель вариантов (_seat_switch)
		device.focus_mode = Control.FOCUS_NONE
		device.position = Vector2(MARGIN, 6)
		device.size = Vector2(half_w - 2.0 * MARGIN, 34)
		device.disabled = false               # ролик: вид как в игре, мышь не принимает
		if read_only:
			device.mouse_filter = Control.MOUSE_FILTER_IGNORE
		half.add_child(device)
		var device2 := Button.new()           # 2×2: место напарника (blue2 / red2)
		device2.focus_mode = Control.FOCUS_NONE
		device2.disabled = false
		device2.visible = false
		if read_only:
			device2.mouse_filter = Control.MOUSE_FILTER_IGNORE
		half.add_child(device2)

		var grid := Control.new()
		grid.position = Vector2(0, GRID_Y)
		grid.mouse_filter = Control.MOUSE_FILTER_IGNORE
		half.add_child(grid)

		var card := Control.new()            # щелчок мимо значков каста — снова маг
		card.position.x = MARGIN
		card.size.x = half_w - 2.0 * MARGIN
		card.mouse_filter = Control.MOUSE_FILTER_IGNORE if read_only else Control.MOUSE_FILTER_STOP
		card.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT and _focus[side] != "":
				_set_focus(side, ""))
		half.add_child(card)

		var actions := HBoxContainer.new()
		actions.alignment = BoxContainer.ALIGNMENT_CENTER
		actions.add_theme_constant_override("separation", 10)
		actions.position = Vector2(0, actions_y)
		actions.size = Vector2(half_w, ACTION_H)
		half.add_child(actions)
		_halves[side] = {"half": half, "bg": bg, "device": device, "device2": device2, "grid": grid, "tiles": [], "card": card,
			"actions": actions, "pool_sig": "", "card_sig": "", "act_sig": ""}
	mode_btn = Button.new()
	mode_btn.focus_mode = Control.FOCUS_NONE
	mode_btn.position = Vector2(W / 2.0 - MODE_GAP + 6.0, 6)
	mode_btn.size = Vector2(2.0 * MODE_GAP - 12.0, 34)
	mode_btn.visible = false
	if read_only:
		mode_btn.mouse_filter = Control.MOUSE_FILTER_IGNORE
	mode_btn.pressed.connect(func():
		var to := "1v1" if str(room.get("mode", "1v1")) == "2v2" else "2v2"
		app.send({"type": "room_setup", "mode": to})
		if to == "2v2" and app.session.local:    # своя партия: новые места — ботам (свободными их никто не займёт)
			for s in ["blue2", "red", "red2"]:   # seat_bot ставит бота только на свободное место
				app.send({"type": "seat_bot", "seat": s, "on": true}))
	add_child(mode_btn)
	open_btn = Button.new()
	open_btn.focus_mode = Control.FOCUS_NONE
	open_btn.position = Vector2(W / 2.0 - MODE_GAP + 6.0, 46)
	open_btn.size = Vector2(2.0 * MODE_GAP - 12.0, 30)
	open_btn.visible = false
	open_btn.pressed.connect(func(): app.send({"type": "room_setup", "open": room.get("open") != true}))
	add_child(open_btn)
	_place_halves()
	queue_label = UI.label("", 18, UI.ACCENT)        # очередь на сервере (все готовы, а мест нет) — посередине
	queue_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	queue_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	queue_label.custom_minimum_size = Vector2(560, 0)
	queue_panel = UI.panel(queue_label)
	queue_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	queue_panel.visible = false
	add_child(queue_panel)


# Обновить половину по комнате: каждое — только если изменилось.
func _update_half(side: String) -> void:
	var h: Dictionary = _halves[side]
	var cur := _current(side)
	var bg: LandBack = h["bg"]
	var tex = _land_texture(cur)
	var tint := _hero_color(cur)
	if bg.tex != tex or bg.tint != tint:
		bg.tex = tex
		bg.tint = tint
		bg.queue_redraw()
	var two := str(room.get("mode", "1v1")) == "2v2"
	_seat_switch(h["device"], side)
	_seat_switch(h["device2"], side + "2")
	if h["device2"].visible != two:
		_place_devices(side, _half_w())
	if side == "blue" and mode_btn != null:  # режим меняют люди комнаты до отсчёта (сервер с room_setup)
		mode_btn.text = "2 vs 2" if two else "1 vs 1"
		mode_btn.visible = read_only or (app.session.seat != null and phase_lobby() \
			and app.session.server_features.has("room_setup"))     # ролик: переключатель режима — для вида
		if not read_only:
			mode_btn.disabled = not two and not app.session.server_features.has("team")   # сервер без 2×2 — только 1×1
		open_btn.visible = mode_btn.visible and not app.session.local and not read_only
		open_btn.text = app.assets.text("room.open" if room.get("open") == true else "room.private")
	_update_grid(side)
	var card: Control = h["card"]
	card.position.y = GRID_Y + h["grid"].size.y + CARD_GAP
	card.size.y = H - MARGIN - ACTION_H - CARD_GAP - card.position.y
	var csig := "%s|%s|%s" % [_display_hero(side), _focus[side], _card_status(side)]
	if csig != h["card_sig"]:
		h["card_sig"] = csig
		_build_card(side)
	_update_actions(side)


# Кто может сесть на место pid (не своё и не занятое человеком): [[id, подпись, выбран ли]]. Пока — бот и
# «свободно» (только на сервере в сети: в своей партии из лобби никто не придёт); дальше — разные боты.
# Не больше SWITCH_MAX вариантов: больше — переделать переключатель (например, обратно в список).
const SWITCH_MAX := 5


func _seat_options(pid: String) -> Array:
	var info: Dictionary = _seats().get(pid, {}) if _seats().get(pid) is Dictionary else {}
	var who = info.get("who")
	if read_only or app.session.my_seats.has(pid) or who == "human" or who == "away" \
			or not app.session.server_features.has("room_setup"):
		return []
	var t = app.assets
	# бот — по кнопке на уровень: easy / normal / hard и сети ИИ сервера (свежие первыми; у своего сервера —
	# из assets/ai, куда кладёт обучение); уровень один на комнату (bot_level)
	var current := str(room.get("bot_level", _bot_level(info)))
	var levels: Array = []
	for lv in (room.get("bots") if room.get("bots") is Array else [current]):
		levels.append(str(lv))
	if not current in levels:
		levels.push_front(current)
	var room_for := SWITCH_MAX - (0 if app.session.local else 1)
	var out := []
	for lv in levels.slice(0, room_for):
		out.append(["bot:" + lv, _level_text(lv), who == "bot" and lv == current])
	if not app.session.local:
		out.append(["free", t.text("seats.to_free"), who != "bot"])
	return out


func _level_text(lv: String) -> String:
	var t = app.assets
	if lv.begins_with("ai:"):
		return t.text_args("bot_level.ai", {"name": lv.substr(3)})
	return t.text("bot_level." + lv)


# Кнопка места btn: два и больше вариантов — поверх неё горизонтальный переключатель (выбранный подсвечен,
# щелчок по другому — room_setup); иначе — просто надпись, кто там.
func _seat_switch(btn: Button, pid: String) -> void:
	var opts := _seat_options(pid)
	var old: Node = btn.get_node_or_null("Switch")
	var sig := str(opts)
	if opts.size() < 2:
		if old != null:
			old.queue_free()
		btn.text = _device_text(pid)
		btn.mouse_filter = Control.MOUSE_FILTER_IGNORE
		return
	btn.text = ""
	if old != null and old.get_meta("sig", "") == sig:
		return
	if old != null:
		btn.remove_child(old)
		old.queue_free()
	var row := HBoxContainer.new()
	row.name = "Switch"
	row.set_meta("sig", sig)
	row.set_anchors_preset(Control.PRESET_FULL_RECT)
	row.add_theme_constant_override("separation", 2)
	for o in opts:
		var b := Button.new()
		b.text = str(o[1])
		b.clip_text = true
		b.toggle_mode = true
		b.button_pressed = bool(o[2])
		b.focus_mode = Control.FOCUS_NONE
		b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		b.add_theme_font_size_override("font_size", 15)
		var id := str(o[0])
		var was := bool(o[2])
		b.pressed.connect(func():
			b.set_pressed_no_signal(was)       # подсветку двигает только ответ сервера (вдруг откажет)
			_on_seat_option(pid, id))
		row.add_child(b)
	btn.add_child(row)


# Уровень бота места: из room_state; там пусто (место свободно, 2×2) — уровень из настроек.
func _bot_level(info: Dictionary) -> String:
	var lv = info.get("level")
	if lv == null or str(lv) == "":
		lv = preload("res://scripts/settings.gd").get_value("bot", "level", "normal")
	return str(lv)


func _on_seat_option(pid: String, id: String) -> void:
	if id.begins_with("bot:"):                   # бот нужного уровня: сначала место — боту, затем уровень комнаты
		var info: Dictionary = _seats().get(pid, {}) if _seats().get(pid) is Dictionary else {}
		if info.get("who") != "bot":
			app.send({"type": "room_setup", "seat": pid, "who": "bot"})
		app.send({"type": "bot_level", "level": id.substr(4)})
		return
	app.send({"type": "room_setup", "seat": pid, "who": id})


func _device_text(side: String) -> String:
	var seats: Dictionary = _seats()
	var info: Dictionary = seats.get(side, {}) if seats.get(side) is Dictionary else {}
	var team := "blue" if side.begins_with("blue") else "red"     # side — место (blue, blue2, red, red2)
	var short := str(room.get("mode", "1v1")) == "2v2"
	var who := ""
	var t = app.assets
	match info.get("who"):
		"human": who = str(info.get("name", ""))
		"bot": who = "bot"
		"away": who = "away"
		_: who = "free"
	var dev := ""
	if who == "bot":                              # бот — «Bot — normal», без раскладки и имени
		var level := _bot_level(info)
		var bot: String = t.text_args("seats.bot_level", {"level": t.text("bot_level." + level)})
		return bot if short else bot + "  ·  " + _status_text(team)
	var caps: Dictionary = room.get("captains", {}) if room.get("captains") is Dictionary else {}
	if str(caps.get(team, "")) == side:
		dev = "★ " + dev
	var extra := who
	if who != "free" and not short:          # 2×2: две кнопки на половину — без статуса выбора (он на карточке)
		extra += " · " + _status_text(team)
	return extra if dev == "" else dev + "  ·  " + extra


# ------------------------------------------------------------------ сетка героев

# Значки пула: новый пул — новые значки; иначе у тех же значков меняются только отметки.
func _update_grid(side: String) -> void:
	var h: Dictionary = _halves[side]
	var grid: Control = h["grid"]
	var pool = _pick().get("pool", [])
	if not (pool is Array):
		pool = []
	var psig := str(pool)
	if psig != h["pool_sig"]:
		h["pool_sig"] = psig
		UI.clear(grid)
		h["tiles"] = []
		var n: int = pool.size()
		var half_w := _half_w()
		var cols: int = maxi(1, mini(n, GRID_COLS))
		var size: float = minf(GRID_MAX, (half_w - 2.0 * MARGIN - (cols - 1) * GAP) / cols)
		var rows: int = ceili(float(n) / cols)
		var gw: float = cols * size + (cols - 1) * GAP if n > 0 else 0.0
		grid.position.x = (half_w - gw) / 2.0
		grid.size = Vector2(gw, rows * size + (rows - 1) * GAP if n > 0 else 0.0)
		for i in n:
			var hero := str(pool[i])
			var tile := HeroTile.new()
			tile.units = units
			tile.hero = hero
			tile.sprite = _sprite(hero)
			tile.color = _hero_color(hero)
			tile.land = _land_texture(hero)
			tile.flip = side == "red"
			tile.position = Vector2((i % cols) * (size + GAP), (i / cols) * (size + GAP))
			tile.size = Vector2(size, size)
			tile.tooltip_text = _t("hero." + hero, hero)
			tile.on_click = func(): _on_hero_click(side, hero)
			if read_only:                     # ролик: ни щелчков, ни подсказок
				tile.mouse_filter = Control.MOUSE_FILTER_IGNORE
			grid.add_child(tile)
			h["tiles"].append(tile)
	var cur := _current(side)
	var held := _held(side)
	var blocked := _blocked(side)
	var can_click: bool = _can_preview(side)
	for tile in h["tiles"]:
		tile.set_marks(tile.hero == cur, tile.hero == held, blocked.has(tile.hero), can_click)


# Можно ли щёлкать героев стороны. Человек — пока не закрепил (этап 0); бот — пока ему не выбран герой:
# у стороны бота этап всегда последний (сервер: PickSession.set_roles), по нему не судить.
func _can_preview(side: String) -> bool:
	if read_only or not _interactive(side):
		return false
	var info := _side_info(side)
	if info.get("bot") == true:
		return _info_hero(side) == ""
	return int(info.get("stage", 0)) == 0


func _on_hero_click(side: String, hero: String) -> void:
	if not _can_preview(side):
		return
	_focus[side] = ""
	_send_draft(side, "preview", hero)


func _send_draft(side: String, action: String, hero := "") -> void:
	var msg := {"type": "draft", "side": side, "action": action}
	if hero != "":
		msg["hero"] = hero
	app.send(msg)


# Кнопки этапов («Забить», «Готов», «Отменить») или строка, почему их нет.
func _update_actions(side: String) -> void:
	var h: Dictionary = _halves[side]
	var acts := [] if read_only else _actions(side)
	var text := ""
	if acts.is_empty() and not read_only:
		if app.session.seat == null:
			text = app.assets.text("net.watching") if side == "blue" else ""
		elif not _interactive(side):
			text = _status_text(side)
	var sig := "%s|%s" % [str(acts), text]
	if sig == h["act_sig"]:
		return
	h["act_sig"] = sig
	var row: HBoxContainer = h["actions"]
	UI.clear(row)
	if text != "":
		row.add_child(UI.label(text, 14, UI.DIM))
	for a in acts:
		var action: String = str(a[0])
		var b := UI.button(app.assets.text(str(a[1])), func(): _send_draft(side, action), 16)
		b.custom_minimum_size = Vector2(154, 34)
		if action == "advance":
			b.add_theme_color_override("font_color", UI.ACCENT)
		row.add_child(b)


# ------------------------------------------------------------------ карточка героя

func _display_hero(side: String) -> String:
	return _current(side) if _current(side) != "" else str(_side_info(side).get("preview", ""))


func _build_card(side: String) -> void:
	var t = app.assets
	if not _halves.has(side):
		return
	var card: Control = _halves[side]["card"]
	UI.clear(card)
	var hero := _display_hero(side)
	if hero == "":
		var dash := UI.label("—", 18, UI.DIM)
		dash.mouse_filter = Control.MOUSE_FILTER_IGNORE
		card.add_child(dash)
		return
	var color := _hero_color(hero)
	var info := _side_info(side)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 4)
	box.position = Vector2(8, 0)
	box.size = card.size - Vector2(16, 0)
	card.add_child(box)

	# шапка: имя героя — у середины экрана, статус (бот / забит / готов) — отдельно, у внешнего края половины
	var header := HBoxContainer.new()
	header.custom_minimum_size = Vector2(0, 32)
	var hp := PanelContainer.new()
	hp.add_theme_stylebox_override("panel", _plate(Color(0.03, 0.035, 0.055, 0.7), 3.0))
	var name := UI.label(_t("hero." + hero, hero), 21, color)
	hp.add_child(name)
	var status_text := _card_status(side)
	var sp := PanelContainer.new()
	sp.add_theme_stylebox_override("panel", _plate(Color(0.03, 0.035, 0.055, 0.7), 3.0))
	sp.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	sp.add_child(UI.label(status_text, 13, UI.DIM))
	sp.visible = status_text != ""
	var push := Control.new()
	push.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for part in ([sp, push, hp] if side == "blue" else [hp, push, sp]):
		header.add_child(part)
	box.add_child(header)

	if _focus[side] != "" and not _focus[side] in _casts(hero).map(func(k): return str(k)):
		_focus[side] = ""                      # каст другого мага (прошлая партия, сменился маг) — показать мага
	var focus: String = _focus[side]
	var light := _light_land(hero)             # светлая земля (Свет, Ветер) — светлые подложки и тёмный текст
	var plate_col := Color8(250, 246, 232, 175) if light else Color8(8, 8, 14, 165)
	var title_col := Color8(95, 50, 10) if light else Color8(255, 222, 140)
	var text_col := Color8(22, 22, 30) if light else Color8(235, 235, 235)
	# место под мага и под сценку каста — одно и то же, заранее: щёлкнули по касту — значки не прыгают
	var slot := Vector2(box.size.x, SLOT_H)
	if focus != "":                            # сценка каста — настоящая игра по сценарию, со звуком
		var holder := Control.new()
		holder.custom_minimum_size = slot
		holder.clip_contents = true
		var demo_path: String = app.pack.files_dir() + "records/demos/%s.rec.gz" % focus if app.pack != null else ""
		if demo_path != "" and FileAccess.file_exists(demo_path):
			# load, а не preload: проигрыватель сам показывает этот экран (сцена «выбор героя») — цикл
			var demo = load("res://scripts/scene/scene_player.gd").new()
			var ds := Vector2(minf(slot.x, slot.y * 2), slot.y)      # кадр сценки 2:1, по центру места
			demo.setup_demo(app, focus, ds)
			demo.position = Vector2(floorf((slot.x - ds.x) / 2), 0)
			holder.add_child(demo)
		else:
			var big := CastIcon.new()
			big.tex = _icon_tex(str(focus))
			big.r = 60
			big.custom_minimum_size = holder.custom_minimum_size
			holder.add_child(big)
		box.add_child(holder)
	else:
		var view := SpriteView.new()
		view.units = units
		view.sprite = _sprite(hero)
		view.flip = side == "red"
		view.custom_minimum_size = Vector2(0, slot.y)
		view.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		box.add_child(view)

	var spells := CenterContainer.new()
	spells.add_child(_casts_grid(hero, side))
	box.add_child(spells)
	if focus != "":                            # название, табличка и описание — каждое на своей подложке
		var title := PanelContainer.new()
		title.add_theme_stylebox_override("panel", _plate(plate_col, 6.0))
		title.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		title.add_child(UI.label(app.assets.item_name(focus), 18, title_col))
		box.add_child(title)
		var rows := []
		for row in app.assets.content.get("items", {}).get(focus, {}).get("stats", []):
			rows.append([_t("stat." + str(row[0]), str(row[0])), str(row[1]), str(row[2])])
		if not rows.is_empty():
			box.add_child(_stats_plate(rows, plate_col, light))
		var help_plate := PanelContainer.new()
		help_plate.add_theme_stylebox_override("panel", _plate(plate_col, 8.0))
		var help := UI.label(app.assets.item_help(focus), 13, text_col)
		help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		help.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		help.custom_minimum_size = Vector2(box.size.x - 16, 0)
		help_plate.add_child(help)
		box.add_child(help_plate)
	else:
		var rows := []
		var raw = app.assets.content.get("heroes", {}).get("card_stats", {}).get(hero, [])
		if raw is Array:
			for row in raw:
				if row is Array and row.size() >= 2:
					rows.append([_t("stat." + str(row[0]), str(row[0])), str(row[1]), str(row[2]) if row.size() > 2 else ""])
		box.add_child(_stats_plate(rows, plate_col, light))
	_pass_clicks(box)


# Щелчки по карточке (подложки, текст, сценка) доходят до самой карточки — она закрывает каст;
# значки кастов — кнопки, их щелчок свой. В ролике мышь не ловит ничего.
func _pass_clicks(node: Node) -> void:
	for c in node.get_children():
		if c is Control and read_only:
			c.mouse_filter = Control.MOUSE_FILTER_IGNORE
		elif c is CastIcon:
			continue
		elif c is Control and c.mouse_filter == Control.MOUSE_FILTER_STOP:
			c.mouse_filter = Control.MOUSE_FILTER_PASS
		_pass_clicks(c)


# Строка под именем на карточке: забит / готов / бот. Есть всегда (пустая — тоже): надпись появилась —
# ничего не сдвигается.
func _card_status(side: String) -> String:
	var info := _side_info(side)
	var shown: bool = int(info.get("stage", 0)) > 0 or info.get("bot") == true
	return _status_text(side) if shown else ""


func _set_focus(side: String, kind: String) -> void:
	_focus[side] = kind
	if _halves.has(side):
		_halves[side]["card_sig"] = ""
		_update_half(side)


# Светлая ли земля героя (средняя яркость тайла > 140, как в duel/screen_pick.py): тогда подложки светлые.
var _light_cache := {}
func _light_land(hero: String) -> bool:
	if not _light_cache.has(hero):
		var lum := 0.0
		var tex = _land_texture(hero)
		if tex != null:
			var img: Image = tex.get_image()
			if img != null and not img.is_empty():
				img = img.duplicate()
				if img.is_compressed():
					img.decompress()
				img.resize(1, 1, Image.INTERPOLATE_BILINEAR)
				var c := img.get_pixel(0, 0)
				lum = (0.299 * c.r + 0.587 * c.g + 0.114 * c.b) * 255
		_light_cache[hero] = lum > 140
	return _light_cache[hero]


# Табличка «подпись — значение» в две колонки; растущие с уровнем — строкой во всю ширину, рост справа
# (duel/screen_pick.py draw_stats).
func _stats_plate(rows: Array, plate_col: Color, light: bool) -> Control:
	var label_col := Color8(90, 80, 60) if light else Color8(150, 155, 175)
	var value_col := Color8(20, 60, 130) if light else Color8(150, 210, 255)
	var grow_col := Color8(30, 110, 40) if light else Color8(120, 200, 120)
	var panel := PanelContainer.new()
	panel.add_theme_stylebox_override("panel", _plate(plate_col, 8.0))
	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 0)
	panel.add_child(vb)
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 10)
	vb.add_child(grid)
	for row in rows:
		if str(row[2]) != "":
			continue
		var l := UI.label(str(row[0]), 13, label_col)
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		grid.add_child(l)
		var v := UI.label(str(row[1]), 13, value_col)
		v.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		v.custom_minimum_size = Vector2(50, 0)
		grid.add_child(v)
	for row in rows:
		if str(row[2]) == "":
			continue
		var line := HBoxContainer.new()
		var l := UI.label(str(row[0]), 13, label_col)
		l.custom_minimum_size = Vector2(120, 0)
		line.add_child(l)
		var v := UI.label(str(row[1]), 13, value_col)
		v.custom_minimum_size = Vector2(80, 0)
		v.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		line.add_child(v)
		line.add_child(UI.label("  " + str(row[2]), 12, grow_col))
		vb.add_child(line)
	return panel


func _casts_grid(hero: String, side: String) -> Control:
	var grid := GridContainer.new()
	grid.columns = 4
	grid.add_theme_constant_override("h_separation", 16)
	grid.add_theme_constant_override("v_separation", 10)
	for kind in _casts(hero):
		var k := str(kind)
		var b := CastIcon.new()                  # значок в тёмном кружке с ободком, как в старом клиенте
		b.tex = _icon_tex(k)
		b.selected = _focus[side] == k
		b.tooltip_text = app.assets.item_name(k)
		b.disabled = read_only
		b.pressed.connect(func(): _set_focus(side, "" if _focus[side] == k else k))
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


func _t(key: String, fallback: String) -> String:
	return app.assets.text_or(key, fallback) if app.assets != null else fallback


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
	var land: Texture2D                    # тайл земли героя — фон значка (в натуральную величину, повтором)
	var flip := false
	var selected := false
	var held := false
	var blocked := false
	var interactive := false
	var on_click := Callable()

	func _ready() -> void:
		texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED     # тайл земли — повтором
		gui_input.connect(_on_gui_input)
		resized.connect(queue_redraw)

	func set_marks(is_selected: bool, is_held: bool, is_blocked: bool, can_click: bool) -> void:
		if [selected, held, blocked, interactive] == [is_selected, is_held, is_blocked, can_click]:
			return
		selected = is_selected
		held = is_held
		blocked = is_blocked
		interactive = can_click
		mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND if interactive else Control.CURSOR_ARROW
		queue_redraw()

	func _on_gui_input(event: InputEvent) -> void:
		if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
			if on_click.is_valid():
				on_click.call()
			accept_event()

	func _draw() -> void:
		draw_rect(Rect2(Vector2.ZERO, size), color.darkened(0.62))
		if land != null:
			draw_texture_rect(land, Rect2(Vector2.ZERO, size), true)
			draw_rect(Rect2(Vector2.ZERO, size), Color(0.03, 0.035, 0.05, 0.25))   # как фон половины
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

	# Красную половину отражаем холстом.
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
		var m := minf(minf(size.x, size.y), 158.0)    # маг прежнего размера, хоть место под ним и чуть выше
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


# Значок каста на карточке (duel/screen_pick.py draw_card): тёмный кружок, значок, ободок — белый у выбранного,
# светлее под мышью. Щелчок — pressed.
class CastIcon extends Button:
	const R := 24.0                 # SPELL_R старого клиента
	var tex: Texture2D
	var r := R
	var selected := false

	func _init() -> void:
		flat = true
		focus_mode = Control.FOCUS_NONE
		custom_minimum_size = Vector2(2 * R + 8, 2 * R + 8)
		mouse_entered.connect(queue_redraw)
		mouse_exited.connect(queue_redraw)

	func _draw() -> void:
		var c := size / 2
		draw_circle(c, r + 4, Color8(20, 22, 30))
		if tex != null:
			draw_texture_rect(tex, Rect2(c - Vector2(r, r), Vector2(2 * r, 2 * r)), false)
		var hover := is_hovered() and not selected
		var ring := Color8(235, 235, 235) if selected else (Color8(150, 154, 172) if hover else Color8(70, 74, 92))
		draw_arc(c, r + 4, 0, TAU, 48, ring, 3.0 if selected else 1.0, true)


# Открыть каст на карточке стороны (проверки: --pick-focus, dev_driver.gd).
func set_focus(side: String, kind: String) -> void:
	_set_focus(side, kind)


# Картинка вещи — как в бою: путь из пакета (там учтена подмена ICON_ALIAS — своей картинки у вещи может не быть).
func _icon_tex(kind: String) -> Texture2D:
	var path = app.assets.content.get("items", {}).get(kind, {}).get("icon")
	return app.assets.texture(str(path) if path is String and path != "" else "icons/%s.png" % kind)
