# Автоматика ручных проверок (флаги — dev.gd). Появляется, только если игра запущена с флагами; игровой код о ней
# не знает: смотрит на приложение и сессию со стороны, отвечает на их сигналы.
extends Node

const Dev = preload("res://scripts/app/dev.gd")
const Settings = preload("res://scripts/settings.gd")

var app
var _t := 0.0
var _shot_at := -1.0
var _shot_path := ""
var _fire_t := 0.0
var _walk_t := 0.0
var _picked := false              # --pick-preview / --pick-focus уже сделаны
var _readied := {}                # хотсит: каким местам уже сказали «готов»
var _bot_seat_stage := -1         # --bot-seat: до какого этапа уже дошли в bot-комнате
var _ended := false


func start(a) -> void:
	app = a
	for s in [app.home, app.remote]:          # обе связи: свой сервер и внешний (--server)
		if s == null:
			continue
		s.room_changed.connect(func(r): if s == app.session: _on_room(r))
		s.in_lobby.connect(func(): if s == app.session: _on_lobby())
		s.need_entry.connect(func(w): if s == app.session: _on_need_entry(w))
	if Dev.has("--shot"):
		_shot_path = Dev.value("--shot")
		var a2 := OS.get_cmdline_user_args()
		var i := a2.find("--shot")
		_shot_at = float(a2[i + 2]) if i + 2 < a2.size() else 3.0
	_open_first()


# Куда попасть сразу.
func _open_first() -> void:
	if Dev.has("--settings") or Dev.has("--settings-keys"):
		app.open_settings()
		if Dev.has("--settings-keys"):
			app.settings_screen.keys_mode = true
			app.settings_screen.build()
	elif _help_wanted():
		app.open_help()                       # открывается с первой вкладки — место задаём после
		app.help_screen.jump(Dev.value("--help-tab"), Dev.value("--help-land"),
			int(Dev.value("--help-sel", "-1")), Dev.value("--help-kind"))
		app.help_screen.build()
	elif Dev.has("--movie"):
		app.open_movie(Dev.value("--movie"))
	elif Dev.has("--intro"):
		app.open_movie("intro")
	elif Dev.has("--replay"):
		app.open_demo(Dev.value("--replay"))
	elif Dev.has("--adventure"):              # «Adventure»: сразу уровень за героя (--adventure fire)
		app.nav.go_home()
		app.open_adventure_pick()
		app.start_adventure(Dev.value("--adventure", "fire"))
	elif Dev.has("--local-replays"):          # «Повторы» из меню: свой сервер, его список и партии проверок ИИ
		app.open_local_replays()
	elif Dev.has("--online"):                 # экран «Играть онлайн» (игры в сети)
		app.open_online()
	elif Dev.has("--host-lan"):               # «Создать игру для сети»
		app.host_lan()
	elif Dev.has("--server"):
		app.nav.go_home()
		app.connect_to(Dev.value("--server"))
	elif Dev.auto_mode() != "":
		app.nav.go_home()
		app.play_local(Dev.auto_mode())
	else:
		app.nav.go_home()


static func _help_wanted() -> bool:
	for f in ["--help-screen", "--help-tab", "--help-land", "--help-sel", "--help-kind"]:
		if Dev.has(f):
			return true
	return false


func _on_need_entry(_why: String) -> void:
	if Dev.has("--guest"):
		app.session.enter_as_guest(Dev.value("--guest"))


func _on_lobby() -> void:
	if Dev.has("--tutorial"):
		app.open_scenario("shooting")
	elif Dev.has("--replay-room"):
		app.open_replay_room(Dev.value("--replay-room"))
	elif Dev.has("--recent"):
		app.open_recent()
	elif Dev.has("--bot-game"):               # на сервере (--server): партия с ботом, сразу «готов»
		app.send({"type": "bot_game"})


# Выбор героев: показать героя / открыть каст (--pick-*), за одним компьютером — бот (--bot-seat),
# «готов» за себя (--bot, --mode без --no-ready).
func _on_room(room: Dictionary) -> void:
	var s = app.session
	if Dev.has("--map") and room.get("adventure") is Dictionary and app.play_screen != null:
		app.play_screen.map_open = true       # приключение: сразу карта уровня (M)
	if room.get("phase") != "lobby" or s.seat == null:
		return
	if not _picked:
		_picked = true
		var pv := Dev.pair("--pick-preview")
		if not pv.is_empty():
			app.send({"type": "draft", "side": pv[0], "action": "preview", "hero": pv[1]})
		var pf := Dev.pair("--pick-focus")
		if not pf.is_empty():
			app.room_screen.set_focus(pf[0], pf[1])
	if Dev.has("--bot-seat"):
		_bot_seat(room)
		return
	# «готов» сам — только для прогона до конца (--quit-on-end); иначе остаёмся на выборе (как было раньше)
	var auto := Dev.has("--bot-game") or (Dev.auto_mode() != "" and Dev.has("--quit-on-end"))
	if not auto or Dev.has("--no-ready"):
		return
	if not _readied.has("me"):
		_readied["me"] = true
		if Dev.has("--hero"):              # свой герой: просмотр и «забил» одним сообщением
			app.send({"type": "draft", "side": "blue" if str(s.seat).begins_with("blue") else "red",
				"action": "advance", "hero": Dev.value("--hero")})
		app.send({"type": "ready", "ready": true})


# --bot-seat: с ботом на месте соперника — «забил» и «готов».
func _bot_seat(room: Dictionary) -> void:
	var s = app.session
	var side := "blue" if str(s.seat).begins_with("blue") else "red"
	var info = room.get("pick", {}).get("sides", {}).get(side, {})
	var stage := int(info.get("stage", 0)) if info is Dictionary else 0
	if stage < 2 and stage > _bot_seat_stage:
		_bot_seat_stage = stage
		app.send({"type": "draft", "side": side, "action": "advance"})


var _fps_t := 0.0
var _fps_frames := 0
var _fps_worst := 0.0
var _fps_draw := 0


func _process(dt: float) -> void:
	_t += dt
	if Dev.has("--fps"):
		_measure(dt)
	if _shot_at >= 0 and _t >= _shot_at:
		_shot_at = -1.0
		_shot.call_deferred()
	var play = app.play_screen
	if play == null or app.current_screen() != play:
		return
	if Dev.has("--autofire"):                  # щелчок ЛКМ через ввод Godot (проверка пути мыши)
		_fire_t += dt
		if _fire_t > 0.5:
			_fire_t = 0.0
			for pressed in [true, false]:
				var ev := InputEventMouseButton.new()
				ev.button_index = MOUSE_BUTTON_LEFT
				ev.pressed = pressed
				ev.position = Vector2(700, 400)
				Input.parse_input_event(ev)
	if Dev.has("--autowalk"):                  # держать D и печатать x своего мага (проверка ходьбы)
		_walk_t += dt
		if _walk_t > 1.0:
			_walk_t = 0.0
			var ev := InputEventKey.new()
			ev.keycode = KEY_D
			ev.physical_keycode = KEY_D
			ev.pressed = true
			Input.parse_input_event(ev)
			var p: Dictionary = play.me()
			if not p.is_empty():
				print("autowalk: phase=%s x=%.0f y=%.0f" % [app.session.phase(), p["x"], p["y"]])
	if Dev.has("--quit-on-end") and not _ended and play.state != null and play.state.get("winner") != null:
		_ended = true
		print("итог: winner=%s time=%.0f my_shots=%d" % [play.state.get("winner"), play.state.get("time", 0.0), play.my_shots])
		app.quit()


# --fps: раз в секунду — кадров, худший кадр, сборка снимков, отрисовка поля (средняя и худшая), время _process.
func _measure(dt: float) -> void:
	_fps_t += dt
	_fps_frames += 1
	_fps_worst = maxf(_fps_worst, dt)
	var play = app.play_screen
	if play != null and play.field != null:
		_fps_draw = maxi(_fps_draw, play.field.draw_us)
	if _fps_t < 1.0:
		return
	var sn := 0
	var su := 0
	if play != null:
		sn = play.snaps_n
		su = play.snaps_us
		play.snaps_n = 0
		play.snaps_us = 0
	print("fps: %d кадров, худший %.1f мс | снимков %d, сборка %.2f мс/снимок | поле худшее %.1f мс | process %.1f мс" % [
		_fps_frames, _fps_worst * 1000, sn, (su / 1000.0 / sn) if sn > 0 else 0.0, _fps_draw / 1000.0,
		Performance.get_monitor(Performance.TIME_PROCESS) * 1000])
	_fps_t = 0.0
	_fps_frames = 0
	_fps_worst = 0.0
	_fps_draw = 0


func _shot() -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(_shot_path)
	if Dev.has("--fps"):                       # и сводка, как /net report
		for row in preload("res://scripts/app/perf.gd").report("dev"):
			print(row)
	app.quit()
