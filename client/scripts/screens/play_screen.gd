# Экран партии: поле, панель, звук, управление. Данные — от приложения (main.gd):
#   play.on_static(msg) / play.on_snap(msg) / play.room = room_state / play.seat = своё место (null — зритель)
# Сверху поля — надписи фаз: отсчёт, итог с «Реванш» / «В лобби».
extends Node2D

const Delta = preload("res://scripts/state/delta.gd")
const Buffer = preload("res://scripts/state/buffer.gd")
const FieldView = preload("res://scripts/render/field_view.gd")
const Controls = preload("res://scripts/input/controls.gd")
const Hud = preload("res://scripts/ui/hud.gd")
const Sfx = preload("res://scripts/audio/sfx.gd")
const UI = preload("res://scripts/ui/ui.gd")
const Shop = preload("res://scripts/ui/shop.gd")

const HUD_H := 84

var app
var state: Variant = null
var buffer = Buffer.new()
var view_state: Variant = null
var room := {}
var seat = null
var field: Node2D
var hud: Node2D
var sfx
var controls = Controls.new()
var controls2 = Controls.new()
var hotseat := false
var over_box: Control
var replay_box: Control
var replay_pause: Button
var replay_paused := false
var replay_speed := 1.0
var hint_panel: PanelContainer
var hint_label: Label
var hint_left := 0.0
var scenario_back: Button
var shop: Control
var pause_box: Control
var paused_by_menu := false
var controls_hint: Label
var play_time := 0.0
var death_box: Control
var death_key := ""
var remote_pause: Label
var burn_btn: Button
var _ping_at := 0
var my_shots := 0                 # сколько раз выстрелил свой маг (для проверок)


func setup(a) -> void:
	app = a
	Controls.setup("g_", Controls.load_bindings())
	Controls.setup("g2_", Controls.RED_DEFAULTS)
	controls2.prefix = "g2_"
	field = FieldView.new()
	field.assets = app.assets
	add_child(field)
	hud = Hud.new()
	hud.assets = app.assets
	add_child(hud)
	sfx = Sfx.new()
	add_child(sfx)
	sfx.setup(app.assets)
	controls.items_info = app.assets.content.get("items", {})
	layer = CanvasLayer.new()          # кнопки поверх поля; CanvasLayer не прячется вместе с экраном — см. _notification
	add_child(layer)
	over_box = UI.hbox([
		UI.button(app.assets.text("net.rematch"), func(): app.send({"type": "ready", "ready": true}), 20),
		UI.button(app.assets.text("net.to_menu" if app.local else "net.to_lobby"), func(): app.leave_room(), 20)], 16)
	over_box.position = Vector2(370, 460)
	over_box.theme = app.theme
	over_box.visible = false
	layer.add_child(over_box)
	replay_box = UI.hbox([
		_ctl_button("−10 s", func(): _seek(-10.0)),
		_ctl_button("+10 s", func(): _seek(10.0)),
		_ctl_button("1×", func(): _cycle_speed()),
		_ctl_button("Pause", func(): _toggle_replay_pause()),
		_ctl_button(app.assets.text("replays.leave"), func(): app.open_lobby())], 8)
	replay_box.position = Vector2(330, 660)
	replay_box.theme = app.theme
	replay_box.visible = false
	layer.add_child(replay_box)
	hint_label = UI.label("", 20, UI.ACCENT)
	hint_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint_label.custom_minimum_size = Vector2(600, 0)
	hint_panel = UI.panel(hint_label)
	hint_panel.position = Vector2(200, 120)
	hint_panel.visible = false
	layer.add_child(hint_panel)
	scenario_back = UI.button(app.assets.text("replays.leave"), func(): app.open_lobby(), 18)
	scenario_back.position = Vector2(20, 660)
	scenario_back.visible = false
	layer.add_child(scenario_back)
	burn_btn = UI.button("Burn [Q]", func(): app.send({"type": "cmd", "burn": true}), 16)
	burn_btn.position = Vector2(820, 620)
	burn_btn.size = Vector2(150, 36)
	layer.add_child(burn_btn)
	remote_pause = UI.label("Paused", 22, UI.ACCENT)
	remote_pause.position = Vector2(430, 120)
	remote_pause.visible = false
	layer.add_child(remote_pause)
	death_box = UI.hbox([], 8)
	death_box.position = Vector2(300, 560)
	death_box.theme = app.theme
	layer.add_child(death_box)
	controls_hint = UI.label("WASD — move · Space — shoot · E — melee · Q — burn · Esc — pause", 14, UI.DIM)
	controls_hint.position = Vector2(16, 690)
	layer.add_child(controls_hint)
	pause_box = UI.vbox([
		UI.label("Pause", 30, UI.ACCENT),
		UI.button("Resume", func(): _menu_pause(), 20),
		UI.button("Settings", func(): app.open_settings(func(): app._show(null)), 20),
		UI.button("Leave", func(): app.leave_room(), 20)], 10)
	pause_box.position = Vector2(390, 250)
	pause_box.theme = app.theme
	pause_box.visible = false
	layer.add_child(pause_box)
	shop = Shop.new()                    # панель магазина — та же, что в роликах (scene_player.gd)
	shop.setup(app.assets, func(kind): send({"type": "buy", "kind": kind}))
	shop.bounds = Rect2(0, HUD_H, 1000, 724 - HUD_H)
	layer.add_child(shop)


func send(msg: Dictionary) -> void:
	app.send(msg)


var assets:
	get:
		return app.assets


var layer: CanvasLayer


# Экран спрятан (вышли в меню или лобби) — прячем и его слой кнопок, иначе пауза-меню висит поверх меню.
func _notification(what: int) -> void:
	if what == NOTIFICATION_VISIBILITY_CHANGED and layer != null:
		layer.visible = is_visible_in_tree()


func reset() -> void:
	state = null
	view_state = null
	buffer = Buffer.new()
	paused_by_menu = false
	play_time = 0.0
	death_key = ""
	if pause_box != null:
		pause_box.visible = false
	if death_box != null:
		death_box.visible = false


func on_static(msg: Dictionary) -> void:
	state = Delta.apply(state, {"static": msg["static"]})


func on_snap(msg: Dictionary) -> void:
	if state == null:
		return
	state = Delta.apply(state, msg)
	buffer.push(state)
	sfx.events(msg.get("events", []))
	field.on_events(msg.get("events", []))   # монеты за добивание
	for ev in msg.get("events", []):
		if ev is Array and ev.size() > 1 and ev[0] == "shot" and ev[1] == seat:
			my_shots += 1


func me() -> Dictionary:
	if view_state == null or seat == null:
		return {}
	for p in view_state.get("players", []):
		if p["id"] == seat:
			return p
	return {}


func _process(dt: float) -> void:
	view_state = buffer.view(dt)
	field.tick(dt)
	field.state = view_state
	field.me = seat
	field.armed_kind = controls.armed[1] if controls.armed != null else null
	field.aim_pos = field.get_local_mouse_position()
	if view_state != null:
		var k: float = float(view_state.get("field", [1000, 640])[0]) / 1000.0
		field.scale = Vector2.ONE / k
		field.position = Vector2(0, HUD_H - HUD_H / k)
		field.margin = app.margin * k            # земли продолжаются в поля окна по бокам
	field.queue_redraw()
	hud.state = view_state
	hud.me = seat
	hud.armed = controls.armed
	hud.names = app.seat_names
	hud.banner = overlay_text()
	hud.queue_redraw()
	sfx.loops(view_state)
	if room.get("phase") in ["play", "scenario"]:
		remote_pause.visible = (room.get("paused") == true) and not paused_by_menu
	if room.get("phase") == "play":
		play_time += dt
	controls_hint.visible = visible and room.get("phase") == "play" and play_time < 10.0
	burn_btn.visible = visible and room.get("phase") == "play" and seat != null
	_update_death_pick()
	var replay: bool = room.get("phase") == "replay"
	var scenario: bool = room.get("phase") == "scenario"
	scenario_back.visible = visible and scenario
	if hint_left > 0:
		hint_left -= dt
		if hint_left <= 0:
			hint_panel.visible = false
	over_box.visible = visible and room.get("phase") == "over" and seat != null
	hud.visible = not replay
	replay_box.visible = visible and replay
	if visible and not replay and not scenario:
		shop.refresh(view_state, me(), room.get("phase", ""))     # сама прячется, когда маг не на магазине
	else:
		shop.visible = false
	queue_redraw()


func _physics_process(_dt: float) -> void:
	if not visible:
		return
	if room.get("phase") in ["play", "scenario"] and seat != null and not paused_by_menu and not (room.get("paused") == true):
		if hotseat:
			for side in ["blue", "red"]:
				var who = player_by(side)
				if who == null:
					continue
				var dev := str(app.hotseat_devices.get(side, "g_"))
				var ctl = controls if (dev == "g_" or (dev.begins_with("pad:") and side == "blue")) else controls2
				if dev == "pad:":
					pass
				ctl.pad = int(dev.substr(4)) if dev.begins_with("pad:") else -1
				var cmd: Dictionary = ctl.command(who, field.get_local_mouse_position(), _nearest_foe_pos(), ctl == controls2 or dev.begins_with("pad:"))
				cmd["seat"] = side
				app.send(cmd)
		else:
			var cmd: Dictionary = controls.command(me(), field.get_local_mouse_position(), _nearest_foe_pos())
			cmd["seat"] = seat
			if app.debug_input and cmd.get("move", [0, 0]) != [0, 0] and Engine.get_process_frames() % 15 == 0:
				print("CMD move=", cmd["move"], " seat=", seat, " phase=", room.get("phase"), " paused=", room.get("paused"), " hotseat=", hotseat)
			app.send(cmd)


func _unhandled_input(event: InputEvent) -> void:
	if visible and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE:
		_menu_pause()
		get_viewport().set_input_as_handled()
		return
	if paused_by_menu:
		return
	if not (visible and room.get("phase") in ["play", "scenario"] and seat != null):
		return
	if hotseat:
		controls2.handle(event, player_by("red") if player_by("red") != null else {})
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if view_state != null and seat != null:
			for sm in view_state.get("summons", []):
				if sm.get("kind") == "hawk" and str(sm.get("owner")) == str(seat):
					var pos := field.get_local_mouse_position()
					app.send({"type": "cmd", "summon_to": [snappedf(pos.x, 0.1), snappedf(pos.y, 0.1)]})
					get_viewport().set_input_as_handled()
					return
		var slot: int = hud.cell_at(event.position, seat)
		if slot >= 0:
			var p := me()
			var sells: Array = p.get("item_sell", [])
			if p.get("in_shop") and p.get("shop") == p.get("team") and slot < sells.size() and sells[slot] != null:
				app.send({"type": "buy", "kind": "sell:%d" % slot})
			else:
				controls._slot_press(slot, p)
			get_viewport().set_input_as_handled()
			return
	controls.handle(event, me())


func _draw() -> void:
	# поверх поля (рисуется после детей — через отдельный слой не нужно: текст крупный, в центре)
	pass


# Ближайший живой противник (для R2 «прицел на соперника»).
func player_by(pid: String):
	if view_state == null:
		return null
	for q in view_state.get("players", []):
		if str(q.get("id")) == pid:
			return q
	return null


func _nearest_foe_pos():
	var p = me()
	if p == null or view_state == null:
		return null
	var mine := str(p.get("team", p.get("id")))
	var best = null
	var bd := INF
	for q in view_state.get("players", []):
		if str(q.get("team", q.get("id"))) == mine or q.get("dead") != null:
			continue
		var d: float = Vector2(q["x"], q["y"]).distance_squared_to(Vector2(p["x"], p["y"]))
		if d < bd:
			bd = d
			best = Vector2(q["x"], q["y"])
	return best


func _update_death_pick() -> void:
	if death_box == null or view_state == null:
		return
	var p = me()
	if p == null or not (p.get("picking") == true):
		death_box.visible = false
		return
	var opts: Array = p.get("pick_options", [])
	var key := str(opts)
	if key == death_key and death_box.get_child_count() > 0:
		death_box.visible = true
		return
	death_key = key
	UI.clear(death_box)
	for h in opts:
		var kind := str(h)
		var b := UI.button(app.assets.text("hero." + kind), func(): app.send({"type": "cmd", "pick": kind}), 18)
		death_box.add_child(b)
	death_box.visible = true


func _menu_pause() -> void:
	paused_by_menu = not paused_by_menu
	pause_box.visible = paused_by_menu
	if room.get("phase") == "replay":
		app.send({"type": "replay_ctl", "pause": paused_by_menu})
	else:
		app.send({"type": "pause", "pause": paused_by_menu})


func _ctl_button(text: String, on_press: Callable) -> Button:
	return UI.button(text, on_press, 16)


# Перемотка повтора: seek — секунда партии (сервер пересчитывает от контрольной точки).
func _seek(by: float) -> void:
	var t: float = float(view_state.get("time", 0)) if view_state != null else 0.0
	app.send({"type": "replay_ctl", "seek": maxf(0.0, t + by)})


func _toggle_replay_pause() -> void:
	replay_paused = not replay_paused
	replay_pause.text = app.assets.text("replays.play" if replay_paused else "replays.pause")
	app.send({"type": "replay_ctl", "pause": replay_paused})


func _cycle_speed() -> void:
	replay_speed = [1.0, 2.0, 4.0, 0.5][([1.0, 2.0, 4.0, 0.5].find(replay_speed) + 1) % 4]
	replay_box.get_child(2).text = ("%g×" % replay_speed)
	app.send({"type": "replay_ctl", "speed": replay_speed})


# Подсказка сценария (hint): ключ текста из пакета, показывается несколько секунд.
func show_hint(key: String, args = null) -> void:
	var txt: String = app.assets.text_args(key, args) if args is Dictionary else app.assets.text(key)
	hint_label.text = txt
	hint_panel.visible = true
	hint_left = 8.0
	hint_panel.reset_size()


func show_goal(_goal: String) -> void:
	if hint_left <= 0:
		hint_label.text = app.assets.text("scenario.goal_done")
		hint_panel.visible = true
		hint_left = 3.0
		hint_panel.reset_size()


func overlay_text() -> String:
	var phase: String = room.get("phase", "")
	if phase == "replay":
		return ""
	if phase == "countdown":
		var c: float = room.get("countdown", 0.0)
		return str(ceili(c)) if c > 0 else app.assets.text("countdown.go")
	if seat == null:
		return app.assets.text("net.watching")
	return ""
