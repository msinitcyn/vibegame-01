# Экран партии: поле, панель сверху (HUD), звук, управление, кнопки поверх поля. Обычный экран, как остальные.
#
# Данные — от приложения (main.gd): on_static(msg) / on_snap(msg) — снимки; room — состояние комнаты (room_state);
# своё место и хотсит — из сессии (app.session). Что видно поверх поля, решает фаза комнаты (_sync_widgets):
#   countdown — отсчёт;  play — партия (магазин, «Жжение», подсказка клавиш);  over — итог: «Реванш» / «В лобби»;
#   replay — повтор с сервера: перемотка, скорость, пауза;  scenario — обучение: подсказки, «Назад».
# Esc — меню паузы (продолжить, настройки, выйти).
extends Control

const Delta = preload("res://scripts/state/delta.gd")
const Buffer = preload("res://scripts/state/buffer.gd")
const Perf = preload("res://scripts/app/perf.gd")
const FieldView = preload("res://scripts/render/field_view.gd")
const Controls = preload("res://scripts/input/controls.gd")
const Hud = preload("res://scripts/ui/hud.gd")
const Sfx = preload("res://scripts/audio/sfx.gd")
const UI = preload("res://scripts/ui/ui.gd")
const Shop = preload("res://scripts/ui/shop.gd")
const Settings = preload("res://scripts/settings.gd")

const Crosshair = preload("res://scripts/ui/crosshair.gd")
const HUD_H := 42                         # полоса сверху (hud.gd); поле — сразу под ней
const WORLD_TOP := 84                     # у сервера поле начинается с y = 84 (под старой панелью)
const FIELD_H := 640.0                    # высота поля 1×1 у сервера; поле 2×2 — во столько раз выше, во сколько крупнее
const SPEEDS := [1.0, 2.0, 4.0, 0.5]       # повтор: скорости по кругу
const KEYS_HINT_FOR := 10.0               # подсказка клавиш в начале партии, с

# Полоса и поле внутри view: ширина — ширина поля в масштабе поля 1×1 (сервер шлёт размер поля в снимке:
# 1×1 — 1200×640, 2×2 — в полтора раза больше и рисуется в полтора раза мельче), высота — полоса + 640.
var content := Vector2(1200, HUD_H + FIELD_H)
const MAP_FIT := 0.86                     # карта уровня (M) — с полями: кнопки по краям не закрывают её
const CAM_W := 1200.0                     # приключение: ширина участка поля под камерой (как поле 1×1)
var cam_clip: Control                     # приключение: поле больше экрана — видно участок вокруг мага, края обрезаны
var level_box: Control                    # приключение: итог уровня — «ещё раз» / «в меню»
var level_title: Label
var map_open := false                     # приключение: M — весь уровень на экране (открытое — по маске тумана)
var map_hint: Label

var app
var room := {}                            # room_state
var state: Variant = null                 # собранное из снимков состояние (последнее)
var view_state: Variant = null            # что рисуем в этом кадре (сглажено буфером)
const HUD_EVERY := 1.0 / 15.0             # сек между перерисовками полосы сверху
var _hud_left := 0.0
var buffer = Buffer.new()
var my_shots := 0                         # сколько раз выстрелил свой маг (проверки)

var view: Node2D                          # полоса, поле и магазин — одним куском, крупнее сцены (_fit)
var field: FieldView
var hud: Hud
var sfx: Sfx
var shop_open := false                     # своя панель магазина открыта клавишей (E); отошёл — закрывается
var controls := {}                        # место -> Controls: своё управление (за одним компьютером — у каждого)

# кнопки и надписи поверх поля
var over_box: Control                     # итог: «Реванш», «В лобби/меню»
var replay_box: Control
var replay_pause_btn: Button
var replay_speed_btn: Button
var hint_panel: PanelContainer
var hint_label: Label
var scenario_back: Button
var shop: Shop
var pause_box: Control
var pause_title: Label            # «Pause» — только когда сервер правда поставил паузу; иначе — что игра идёт
var keys_hint: Label
var death_box: Control                    # выбор героя после гибели
var remote_pause: Label                   # партию поставил на паузу другой игрок

var paused_by_menu := false
var replay_paused := false
var replay_speed := 1.0
var hint_left := 0.0
var play_time := 0.0
var _death_key := ""
# Выбранные свои призванные: группы "hawk" | "zombies" | "sentries" — щелчком ЛКМ по своему или рамкой (Ctrl+ЛКМ —
# настройка [mouse] select, тянуть). Выбор держится: каждый щелчок ЛКМ по полю — приказ всем выбранным разом (summon_to — список: ястреб
# летит в точку; зомби и стражи — на цель под щелчком, мимо — сами), а маг стреляет туда же. Esc, щелчок рамки
# без рамки — сброс. Удар посохом — ПКМ или F; «Автоудар» (настройка, по умолчанию выключен).
var _sel: Array = []
var _box_from = null                      # Vector2 — откуда тянут рамку (Ctrl+ЛКМ), иначе null
const BOX_MIN := 6.0                      # рамка меньше стольких пикс — это щелчок: сброс выбора
var sel_marks: Node2D


func setup(a) -> void:
	app = a
	size = Vector2(1000, 724)
	mouse_filter = Control.MOUSE_FILTER_IGNORE      # щелчки по полю — в _unhandled_input (стрельба)
	Controls.setup("g_", Controls.load_bindings())
	view = Node2D.new()
	add_child(view)
	field = FieldView.new()
	field.assets = app.assets
	view.add_child(field)
	sel_marks = Node2D.new()                 # обводка выбранных щелчком: ястреб, зомби, стражи (поверх поля)
	sel_marks.draw.connect(_draw_selection)
	field.add_child(sel_marks)
	hud = Hud.new()
	hud.assets = app.assets
	view.add_child(hud)
	sfx = Sfx.new()
	add_child(sfx)
	sfx.setup(app.assets)
	sfx.level = Settings.sfx_level()
	_build_widgets()


func _build_widgets() -> void:
	var t = app.assets
	over_box = _put(UI.hbox([
		UI.button(t.text("net.rematch"), func(): send({"type": "ready", "ready": true}), 20),
		UI.button(t.text("net.to_menu" if app.session.local else "net.to_lobby"), func(): app.leave_room(), 20)], 16),
		Vector2(370, 460))
	replay_speed_btn = UI.button("1×", _cycle_speed, 16)
	replay_pause_btn = UI.button(t.text("replays.pause"), _toggle_replay_pause, 16)
	replay_box = _put(UI.hbox([
		UI.button(t.text("replays.seek_back"), func(): _seek(-10.0), 16),
		UI.button(t.text("replays.seek_fwd"), func(): _seek(10.0), 16),
		replay_speed_btn, replay_pause_btn,
		UI.button(t.text("replays.leave"), func(): app.leave_room(), 16)], 8), Vector2(330, 660))
	hint_label = UI.label("", 20, UI.ACCENT)
	hint_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	hint_label.custom_minimum_size = Vector2(600, 0)
	hint_panel = _put(UI.panel(hint_label), Vector2(200, 120))
	hint_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	scenario_back = _put(UI.button(t.text("replays.leave"), func(): app.leave_room(), 18), Vector2(20, 660))
	map_hint = _put(UI.label("M — map", 16, UI.DIM), Vector2(900, 50))
	level_title = UI.label("", 34, UI.ACCENT)
	level_box = _put(UI.panel(UI.vbox([level_title,
		UI.button(t.text("adventure.again"), func(): send({"type": "adventure_again"}), 20),
		UI.button(t.text("adventure.menu"), func(): app.leave_room(), 20)], 10)), Vector2(400, 300))
	remote_pause = _put(UI.label("Paused", 22, UI.ACCENT), Vector2(430, 120))
	death_box = _put(UI.hbox([], 8), Vector2(300, 560))
	keys_hint = _put(UI.label("WASD — move · Space — shoot · F — melee · Q — burn · E — shop · Esc — pause", 14, UI.DIM),
		Vector2(16, 690))
	pause_title = UI.label("Pause", 30, UI.ACCENT)
	pause_box = _put(UI.panel(UI.vbox([
		pause_title,
		UI.button("Resume", _toggle_menu_pause, 20),
		UI.button("Settings", func(): app.open_settings(), 20),
		UI.button("Leave", func(): app.leave_room(), 20)], 10)), Vector2(390, 230))
	shop = Shop.new()                          # панель магазина — та же, что в роликах (scene_player.gd)
	shop.setup(app.assets, func(kind): send({"type": "buy", "kind": kind}))
	shop.bounds = Rect2(0, hud.bar_h(), content.x, FIELD_H)
	view.add_child(shop)
	for w in [over_box, replay_box, hint_panel, scenario_back, level_box, map_hint, remote_pause, death_box, keys_hint, pause_box, shop]:
		w.visible = false


func _put(w: Control, at: Vector2) -> Control:
	w.position = at
	add_child(w)
	return w


func send(msg: Dictionary) -> void:
	app.send(msg)


# Новая комната / вышли из неё: всё от прошлой партии — прочь.
func reset() -> void:
	state = null
	view_state = null
	buffer = Buffer.new()
	paused_by_menu = false
	replay_paused = false
	replay_speed = 1.0
	play_time = 0.0
	hint_left = 0.0
	_death_key = ""
	room = {}
	controls.clear()
	if field != null:
		field.coins.clear()
		sfx.loops(null)


func on_static(msg: Dictionary) -> void:
	state = Delta.apply(state, {"static": msg["static"]})


var snaps_n := 0                          # замер --fps: снимков и сколько мкс заняла их сборка
var snaps_us := 0


func on_snap(msg: Dictionary) -> void:
	if state == null:
		return
	var t0 := Time.get_ticks_usec()
	state = Delta.apply(state, msg)
	buffer.push(state)
	snaps_n += 1
	snaps_us += Time.get_ticks_usec() - t0
	Perf.add("snap", Time.get_ticks_usec() - t0)
	Perf.snap_arrived()
	var evs: Array = msg.get("events", [])
	if is_inside_tree():                      # снимки идут и во время выбора героев — звук только на экране партии
		var t1 := Time.get_ticks_usec()
		var mine := me()
		sfx.ear = Vector2(float(mine["x"]), float(mine["y"])) if mine.has("x") else null
		sfx.events(evs)
		var t2 := Time.get_ticks_usec()
		field.on_events(evs)                  # монеты за добивание
		Perf.add("sfx", t2 - t1)
		Perf.add("fx", Time.get_ticks_usec() - t2)
	for ev in evs:
		if ev is Array and ev.size() > 1 and ev[0] == "shot" and ev[1] == app.session.seat:
			my_shots += 1


func phase() -> String:
	return str(room.get("phase", ""))


func seat():
	return app.session.seat


func player_by(pid) -> Dictionary:
	if view_state == null or pid == null:
		return {}
	for q in view_state.get("players", []):
		if str(q.get("id")) == str(pid):
			return q
	return {}


func me() -> Dictionary:
	return player_by(seat())


# ------------------------------------------------------------------ кадр

func _process(dt: float) -> void:
	var extra := _fit()
	var t0 := Time.get_ticks_usec()
	view_state = buffer.view(dt)
	Perf.add("mix", Time.get_ticks_usec() - t0)
	if not buffer.snaps.is_empty():
		var ahead: float = buffer.snaps[-1]["t"] - buffer.clock
		Perf.buffer(ahead * 1000.0, buffer.snaps.size(), ahead <= 0.0)
		Perf.smooth_ms = buffer.delay * 1000.0
		Perf.clock_rate = buffer.rate
	if app.session.conn != null:
		Perf.wire(app.session.conn.bytes_in)
	var t1 := Time.get_ticks_usec()
	field.tick(dt)
	Perf.add("fx", Time.get_ticks_usec() - t1)
	field.state = view_state
	field.me = seat()
	field.level = room.get("adventure") if room.get("adventure") is Dictionary else {}
	var my_ctl = controls.get(str(seat()))
	field.armed_kind = my_ctl.armed[1] if my_ctl != null and my_ctl.armed != null else null
	field.hover_kind = hud.hover_kind
	field.aim_pos = field.get_local_mouse_position()
	_update_crosshair()
	if view_state != null and room.get("adventure") is Dictionary:
		_follow(view_state.get("field", [CAM_W, FIELD_H]))
	elif view_state != null:
		_unfollow()
		var fs: Array = view_state.get("field", [1200, 640])
		var k: float = float(fs[1]) / FIELD_H                  # 2×2: поле крупнее — рисуем мельче
		content.x = float(fs[0]) / k
		content.y = hud.bar_h() + FIELD_H         # 2×2: полоса в две строки — поле ниже, по бокам — земли
		field.scale = Vector2.ONE / k
		field.position = Vector2(0, hud.bar_h() - WORLD_TOP / k)
		field.margin = extra * k               # земли продолжаются в поля окна по бокам
	field.queue_redraw()
	sel_marks.queue_redraw()
	hud.state = view_state
	hud.me = seat()
	hud.armed = my_ctl.armed if my_ctl != null else null
	hud.names = app.session.seat_names
	hud.banner = _banner()
	hud.visible = true                      # и в повторе: деньги, вещи, касты обоих видны
	_hud_left -= dt
	if _hud_left <= 0:                       # цифры полосы меняются редко — каждый кадр рисовать их незачем
		_hud_left = HUD_EVERY
		hud.queue_redraw()
	t1 = Time.get_ticks_usec()
	sfx.loops(view_state)
	Perf.add("sfx", Time.get_ticks_usec() - t1)
	if phase() == "play":
		play_time += dt
	if hint_left > 0:
		hint_left -= dt
	t1 = Time.get_ticks_usec()
	_sync_widgets()
	Perf.add("ui", Time.get_ticks_usec() - t1)


# Приключение: поле в масштабе 1×1, участок CAM_W × FIELD_H вокруг мага; у края поля камера упирается.
func _follow(fs: Array) -> void:
	if cam_clip == null:
		cam_clip = Control.new()
		cam_clip.clip_contents = true
		cam_clip.mouse_filter = Control.MOUSE_FILTER_IGNORE
		view.add_child(cam_clip)
		view.move_child(cam_clip, field.get_index())
	if field.get_parent() != cam_clip:
		field.reparent(cam_clip, false)
	content.x = CAM_W
	content.y = hud.bar_h() + FIELD_H
	cam_clip.position = Vector2(0, hud.bar_h())
	cam_clip.size = Vector2(CAM_W, FIELD_H)
	field.margin = 0.0
	if map_open:                              # карта: уровень целиком, по центру
		var s := minf(CAM_W / float(fs[0]), FIELD_H / float(fs[1])) * MAP_FIT
		field.scale = Vector2(s, s)
		field.position = Vector2((CAM_W - float(fs[0]) * s) / 2.0, (FIELD_H - float(fs[1]) * s) / 2.0 - WORLD_TOP * s)
		return
	field.scale = Vector2.ONE
	var p := me()
	var px: float = float(p.get("x", CAM_W / 2.0))
	var py: float = float(p.get("y", WORLD_TOP + FIELD_H / 2.0)) - WORLD_TOP
	var cx := clampf(px - CAM_W / 2.0, 0.0, maxf(0.0, float(fs[0]) - CAM_W))
	var cy := clampf(py - FIELD_H / 2.0, 0.0, maxf(0.0, float(fs[1]) - FIELD_H))
	field.position = Vector2(-cx, -WORLD_TOP - cy)


# Из приключения — обычная партия: поле снова прямо в view (под полосой, как было).
func _unfollow() -> void:
	if cam_clip != null and field.get_parent() == cam_clip:
		field.reparent(view, false)
		view.move_child(field, cam_clip.get_index())


# Что поверх поля — по фазе комнаты.
func _sync_widgets() -> void:
	var ph := phase()
	var playing := ph in ["play", "scenario"]
	var mine := seat() != null
	over_box.visible = ph == "over" and mine
	if over_box.visible:                     # под плашкой итога (hud.gd: y 372..428 в координатах поля) — по центру
		var bw := over_box.get_combined_minimum_size().x
		over_box.position = Vector2(500.0 - bw / 2.0, view.position.y + 440.0 * view.scale.y)
	replay_box.visible = ph == "replay"
	var adv = room.get("adventure")
	var result = adv.get("result") if adv is Dictionary else null
	scenario_back.visible = ph == "scenario" and result == null
	map_hint.visible = adv is Dictionary and result == null
	map_hint.text = "M — back" if map_open else "M — map"
	level_box.visible = result != null
	if result != null:
		level_title.text = app.assets.text("adventure.won" if result == "won" else "adventure.lost")
		var lw := level_box.get_combined_minimum_size().x
		level_box.position = Vector2(500.0 - lw / 2.0, 300.0)
	keys_hint.visible = ph == "play" and play_time < KEYS_HINT_FOR
	remote_pause.visible = playing and room.get("paused") == true and not paused_by_menu
	hint_panel.visible = hint_left > 0
	pause_box.visible = paused_by_menu
	if paused_by_menu:                       # сервер мог паузу не принять (кончились, сразу после прошлой) — не врать
		var held: bool = room.get("hold") != null or ph not in ["play", "countdown"]
		pause_title.text = "Pause" if held else "Game is running"
	_sync_death_pick()
	if ph in ["play", "countdown"] or room.get("adventure") is Dictionary:     # приключение: магазины уровня
		var c = controls.get(str(seat()))
		if c != null and c.shop_toggle:
			c.shop_toggle = false
			shop_open = not shop_open and bool(me().get("in_shop"))
		if not me().get("in_shop"):
			shop_open = false
		shop.refresh(view_state, me(), "play" if room.get("adventure") is Dictionary else ph, shop_open)    # закрыт или маг отошёл — панели нет
		field.shop_key = _shop_key()
		field.shop_open = shop_open
		hud.selling = false                      # продают в панели магазина (раздел «Sell»), не из ячеек
	else:
		shop.visible = false


# Полоса с полем занимают сцену по высоте (724 вместо 682) — крупнее; шире сцены они заходят в поля окна,
# но не дальше, чем окно позволяет. Вернёт, сколько ещё видно по бокам за краем поля (в единицах view).
func _fit() -> float:
	var s := minf(724.0 / content.y, (1000.0 + 2.0 * app.margin) / content.x)
	view.scale = Vector2(s, s)
	view.position = Vector2(500.0 - content.x / 2.0 * s, (724.0 - content.y * s) / 2.0)
	hud.W = content.x
	shop.bounds = Rect2(0, hud.bar_h(), content.x, FIELD_H)
	hud.extend = maxf(0.0, (app.margin + view.position.x) / s)
	return hud.extend


func _banner() -> String:
	match phase():
		"countdown":
			var c: float = float(room.get("countdown", 0.0))
			return str(ceili(c)) if c > 0 else app.assets.text("countdown.go")
		"replay":
			return ""
	return app.assets.text("net.watching") if seat() == null else ""


# Погиб — выбрать героя следующей фракции (кнопки по pick_options своего мага).
func _sync_death_pick() -> void:
	var p := me()
	if p.get("picking") != true:
		death_box.visible = false
		return
	var opts: Array = p.get("pick_options", [])
	var key := str(opts)
	if key != _death_key:
		_death_key = key
		UI.clear(death_box)
		for h in opts:
			var kind := str(h)
			death_box.add_child(UI.button(app.assets.text("hero." + kind), func(): send({"type": "cmd", "pick": kind}), 18))
	death_box.visible = true


# ------------------------------------------------------------------ управление

# Управление своего места: раскладка с мышью.
func _controls_for(side: String) -> Controls:
	var c: Controls = controls.get(side)
	if c == null:
		c = Controls.new()
		c.items_info = app.assets.content.get("items", {})
		controls[side] = c
	c.prefix = "g_"
	return c


func _my_sides() -> Array:
	if seat() == null:
		return []
	return [str(seat())]


# Курсор-прицел: играю мышью и мышь над полем (над полосой сверху и в паузе — обычная стрелка).
func _update_crosshair() -> void:
	var mouse := get_local_mouse_position()
	var mouse_aim := true                 # прицел «по движению» был для двоих за одним компьютером — убран
	# по ширине не ограничиваем: в широком окне поле продолжается в боковые поля
	Crosshair.show(is_visible_in_tree() and mouse_aim and _can_act() and mouse.y > hud.bar_h() and mouse.y < size.y
		and not shop.visible)


func _notification(what: int) -> void:
	if what == NOTIFICATION_EXIT_TREE:
		Crosshair.show(false)
	elif what == NOTIFICATION_APPLICATION_FOCUS_OUT:   # вкладка в фоне / окно без фокуса — «Автопауза» (настройки)
		if bool(Settings.get_value("game", "auto_pause", false)) and phase() in ["play", "countdown"] \
				and seat() != null and not paused_by_menu:
			_toggle_menu_pause()


func _can_act() -> bool:
	return phase() in ["play", "scenario"] and seat() != null and not paused_by_menu and room.get("paused") != true \
		and not app.console_open()            # консоль (~) открыта — набираем текст, маг стоит


func _physics_process(_dt: float) -> void:
	if not _can_act():
		return
	for side in _my_sides():
		var who := player_by(side)
		var cmd: Dictionary = _controls_for(side).command(who, field.get_local_mouse_position(), _nearest_foe(who))
		if bool(Settings.get_value("game", "auto_melee", false)) and _melee_target_near(who):
			cmd["melee"] = true                  # «Автоудар»: враг в радиусе меча — удар сам (перезарядку держит сервер)
		cmd["seat"] = side
		send(cmd)


const AUTO_MELEE_SLACK := 4.0              # «Автоудар»: радиус чуть меньше настоящего — на задержку сети, без ударов мимо
const GEAR_REACH := 8.0                    # меч: +пикс к удару за стак (config GEAR_REACH)
const BEAR_REACH := 45.0                   # медведь: удар дальше (config BEAR_REACH)


# В радиусе меча мага p враг: маг-соперник, его двойник или моб, что напал на p. Спокойных мобов не трогаем —
# автоудар сам пачки не злит.
func _melee_target_near(p: Dictionary) -> bool:
	if p.is_empty() or view_state == null or p.get("dead") != null:
		return false
	var me := Vector2(float(p.get("x", 0)), float(p.get("y", 0)))
	var reach := float(p.get("reach", 22)) + GEAR_REACH * (p.get("gear", []) as Array).count("sword") - AUTO_MELEE_SLACK
	if (p.get("effects", {}) as Dictionary).has("bear"):
		reach += BEAR_REACH
	var r0 := float(p.get("r", 0)) + reach
	var team := str(p.get("team", p.get("id")))
	var foes := {}
	for q in view_state.get("players", []):
		if str(q.get("team", q.get("id"))) != team and q.get("dead") == null:
			foes[str(q.get("id"))] = true
			if me.distance_to(Vector2(float(q["x"]), float(q["y"]))) <= r0 + float(q.get("r", 0)):
				return true
	for c in view_state.get("clones", []):
		if foes.has(str(c.get("owner"))) and me.distance_to(Vector2(float(c["x"]), float(c["y"]))) <= r0 + float(c.get("r", 14)):
			return true
	var my_id := str(p.get("id"))
	for mb in view_state.get("mobs", []):
		if str(mb.get("target", "")) == my_id and str(mb.get("zombie", "")) != my_id \
				and me.distance_to(Vector2(float(mb["x"]), float(mb["y"]))) <= r0 + float(mb.get("r", 0)):
			return true
	return false


func _cancel_armed() -> bool:
	var any := false
	for side in controls:
		if controls[side] != null and controls[side].cancel_armed():
			any = true
	return any


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_M \
			and room.get("adventure") is Dictionary:
		map_open = not map_open
		get_viewport().set_input_as_handled()
		return
	if (not _sel.is_empty() or _box_from != null) and event is InputEventKey and event.pressed \
			and event.keycode == KEY_ESCAPE:
		_sel = []                                # сброс выбора призванных — раньше паузы
		_box_from = null
		get_viewport().set_input_as_handled()
		return
	if not _sel.is_empty() and event.is_action_pressed("g_self") and not event.is_echo():
		_sel = []                                # клавиша «выбрать себя» (настройки) — снова управляю только магом
		get_viewport().set_input_as_handled()
		return
	if _box_from != null and event is InputEventMouseButton and not event.pressed \
			and Controls.is_select(event, false):
		var to := field.get_local_mouse_position()
		if _box_from.distance_to(to) < BOX_MIN:
			_sel = []                            # Ctrl+щелчок без рамки — сброс
		else:
			_box_select(_box_from, to)
		_box_from = null
		get_viewport().set_input_as_handled()
		return
	if event is InputEventMouseButton and event.pressed and Controls.is_select(event, true) \
			and _can_act() and _over_field():
		_box_from = field.get_local_mouse_position()     # рамка выбора своих — кнопка из настроек (Ctrl+ЛКМ)
		get_viewport().set_input_as_handled()
		return
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE \
			and _cancel_armed():
		get_viewport().set_input_as_handled()      # Esc сначала снимает выбранный каст, пауза — следующим Esc
		return
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE:
		_toggle_menu_pause()
		get_viewport().set_input_as_handled()
		return
	if not _can_act():
		return
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and not event.pressed \
			and hud.drag_from >= 0:
		_drop_cell()
		get_viewport().set_input_as_handled()
		return
	if event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		if _click_burn() or _summon_click() or _press_cell():
			get_viewport().set_input_as_handled()
			return
	for side in _my_sides():
		var c = _controls_for(side)
		c.summons = state.get("summons", []) if state is Dictionary else []
		c.handle(event, player_by(side))


# Щелчок по кнопке «Жжения» своего мага в полосе.
func _click_burn() -> bool:
	var who = hud.burn_at(hud.get_local_mouse_position())
	if who == null or not (str(who) in _my_sides()):
		return false
	send({"type": "cmd", "burn": true, "seat": str(who)})
	return true


# Свои призванные под щелчком: ястреб (круг парения), зомби, лесные стражи.
func _mine(kind: String) -> Array:
	if view_state == null:
		return []
	var me_id := str(seat())
	var out := []
	match kind:
		"hawk":
			for sm in view_state.get("summons", []):
				if sm.get("kind") == "hawk" and str(sm.get("owner")) == me_id:
					out.append(sm)
		"zombies":
			for mb in view_state.get("mobs", []):
				if str(mb.get("zombie", "")) == me_id:
					out.append(mb)
		"sentries":
			for st in view_state.get("sentries", []):
				if str(st.get("owner")) == me_id:
					out.append(st)
	return out


const PICK_R := {"hawk": 44.0, "zombies": 22.0, "sentries": 28.0}   # докуда щелчок «попадает» в своего


# Щелчок ЛКМ по полю. Есть выбранные — приказ им всем (щелчок не съедаем: маг стреляет туда же). Нет — щелчок
# по своему ястребу, зомби или стражу выбирает его группу (все зомби / все стражи разом), без выстрела.
func _summon_click() -> bool:
	var pos := field.get_local_mouse_position()
	_sel = _sel.filter(func(k): return not _mine(k).is_empty())      # улетел, кончились — из выбора вон
	if not _sel.is_empty():
		var orders := []
		for kind in _sel:
			var to := [snappedf(pos.x, 0.1), snappedf(pos.y, 0.1)]
			if kind == "zombies":
				to.append(1)
			elif kind == "sentries":
				to.append(2)
			orders.append(to)
		send({"type": "cmd", "summon_to": orders, "seat": seat()})
		return false
	for kind in ["hawk", "zombies", "sentries"]:
		for u in _mine(kind):
			if pos.distance_to(_unit_pos(u)) <= _pick_r(kind, u):
				_sel = [kind]
				return true
	return false


func _unit_pos(u) -> Vector2:
	return Vector2(float(u.get("x", 0)), float(u.get("y", 0)))


func _pick_r(kind: String, u) -> float:
	return PICK_R[kind] + (float(u.get("r", 0)) if kind == "zombies" else 0.0)


func _over_field() -> bool:                 # над полем, а не над полосой сверху (как курсор-прицел)
	var mouse := get_local_mouse_position()
	return mouse.y > hud.bar_h() and mouse.y < size.y and not shop.visible


# Рамка от a до b: выбраны группы, у которых хоть один свой внутри; пустая рамка — выбор сброшен.
func _box_select(a: Vector2, b: Vector2) -> void:
	var rect := Rect2(a, b - a).abs().grow(4.0)
	_sel = []
	for kind in ["hawk", "zombies", "sentries"]:
		for u in _mine(kind):
			if rect.has_point(_unit_pos(u)):
				_sel.append(kind)
				break


func _draw_selection() -> void:
	var c := Color(1, 1, 1, 0.85)
	if _box_from != null:                               # тянут рамку
		var r := Rect2(_box_from, field.get_local_mouse_position() - _box_from).abs()
		sel_marks.draw_rect(r, Color(1, 1, 1, 0.08), true)
		sel_marks.draw_rect(r, Color(1, 1, 1, 0.7), false, 1.5)
	_sel = _sel.filter(func(k): return not _mine(k).is_empty())
	if _sel.is_empty():
		return
	var me := player_by(seat())                         # свой маг — тоже «в отряде»: обводка
	if not me.is_empty():
		sel_marks.draw_arc(_unit_pos(me), 30.0, 0, TAU, 40, c, 2.0)
	var m := field.get_local_mouse_position()           # куда уйдёт приказ
	for kind in _sel:
		var units := _mine(kind)
		for u in units:
			sel_marks.draw_arc(_unit_pos(u), _pick_r(kind, u), 0, TAU, 40, c, 2.0)
		sel_marks.draw_line(_unit_pos(units[0]), m, Color(1, 1, 1, 0.35), 1.5)


# Клавиша магазина для подписи на постройке (своя раскладка; геймпад — Back).
func _shop_key() -> String:
	var c = controls.get(str(seat()))
	if c != null and c.pad >= 0:
		return "Back"
	var ev := InputMap.action_get_events((c.prefix if c != null else "g_") + "shop")
	for e in ev:
		if e is InputEventKey:
			return OS.get_keycode_string(e.physical_keycode if e.physical_keycode else e.keycode)
	return "E"


# Нажатие на свою ячейку: начинаем перетаскивание. Отпустили на другой своей ячейке — переставить артефакты
# (команда swap), на той же — щелчок (_click_cell).
func _press_cell() -> bool:
	var slot: int = hud.cell_at(hud.get_local_mouse_position(), seat())
	if slot < 0:
		return false
	var items: Array = me().get("items", [])
	if slot >= items.size() or items[slot] == null:
		return _click_cell(slot)              # пустая ячейка — нечего тащить
	hud.drag_from = slot
	hud.drag_items = items
	return true


func _drop_cell() -> void:
	var from := hud.drag_from
	hud.drag_from = -1
	hud.queue_redraw()
	var to: int = hud.cell_at(hud.get_local_mouse_position(), seat())
	if to == from:
		_click_cell(from)
	elif to >= 0 and to < 4 and from < 4:          # банки (4, 5) не переставляются
		_controls_for(str(seat())).swap = [from, to]


# Щелчок по своей ячейке в панели — как клавиша ячейки (продают в магазине, раздел «Sell»: случайно не продать).
func _click_cell(slot: int) -> bool:
	_controls_for(str(seat())).press_slot(slot, me())
	return true


# Ближайший живой противник (геймпад: прицел на соперника).
func _nearest_foe(p: Dictionary):
	if p.is_empty() or view_state == null:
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


# ------------------------------------------------------------------ пауза, повтор, подсказки

func _toggle_menu_pause() -> void:
	paused_by_menu = not paused_by_menu
	if phase() == "replay":
		send({"type": "replay_ctl", "pause": paused_by_menu})
	else:
		send({"type": "pause", "pause": paused_by_menu})


# Перемотка повтора: секунда партии (сервер пересчитывает от контрольной точки).
func _seek(by: float) -> void:
	var t: float = float(view_state.get("time", 0)) if view_state != null else 0.0
	send({"type": "replay_ctl", "seek": maxf(0.0, t + by)})


func _toggle_replay_pause() -> void:
	replay_paused = not replay_paused
	replay_pause_btn.text = app.assets.text("replays.play" if replay_paused else "replays.pause")
	send({"type": "replay_ctl", "pause": replay_paused})


func _cycle_speed() -> void:
	replay_speed = SPEEDS[(SPEEDS.find(replay_speed) + 1) % SPEEDS.size()]
	replay_speed_btn.text = String.num(replay_speed) + "×"
	send({"type": "replay_ctl", "speed": replay_speed})


# Подсказка сценария (hint): ключ текста из пакета, несколько секунд.
func show_hint(key: String, args = null) -> void:
	hint_label.text = app.assets.text_args(key, args) if args is Dictionary else app.assets.text(key)
	hint_panel.reset_size()
	hint_left = 8.0


func show_goal(_goal: String) -> void:
	if hint_left <= 0:
		hint_label.text = app.assets.text("scenario.goal_done")
		hint_panel.reset_size()
		hint_left = 3.0
