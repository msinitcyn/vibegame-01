# Приложение: экраны и разбор сообщений сервера (протокол v2, docs/protocol.md).
#   godot --path client [-- --server ws://host:5560/] [--bot | --mode 2v2] [--hero ИМЯ] [--quit-on-end]
#                       [--shot файл.png секунд]
# Порядок: адрес → подключение (hello v1: имя и номер сервера; hello v2: пакет) → пакет содержимого →
# вход (ключ аккаунта / гость / экран «Как войти?») → лобби → комната (выбор героев) → партия.
# Обрыв в комнате — переподключение раз в секунду до 30 с и возврат на своё место по ключу места.
extends Node

const Connection = preload("res://scripts/net/connection.gd")
const Pack = preload("res://scripts/content/pack.gd")
const Assets = preload("res://scripts/content/assets.gd")
const Settings = preload("res://scripts/settings.gd")
const ScenePlayer = preload("res://scripts/scene/scene_player.gd")
const UI = preload("res://scripts/ui/ui.gd")
const ConnectScreen = preload("res://scripts/screens/connect_screen.gd")
const EntryScreen = preload("res://scripts/screens/entry_screen.gd")
const LobbyScreen = preload("res://scripts/screens/lobby_screen.gd")
const RoomScreen = preload("res://scripts/screens/room_screen.gd")
const PlayScreen = preload("res://scripts/screens/play_screen.gd")
const MenuScreen = preload("res://scripts/screens/menu_screen.gd")
const SettingsScreen = preload("res://scripts/screens/settings_screen.gd")
const HelpScreen = preload("res://scripts/screens/help_screen.gd")
const RecentScreen = preload("res://scripts/screens/recent_screen.gd")
const LocalServer = preload("res://scripts/net/local_server.gd")

const RECONNECT_FOR := 30.0
const SILENCE := 3.0

var url := ""
var conn
var pack
var assets
var theme: Theme
var server_id := ""
var server_name := ""
var seat = null                   # своё место в комнате (null — зритель или не в комнате)
var room_id = null
var seat_token := ""
var in_room := false
var seat_names := {}
var auto := ""                    # --bot / --mode 2v2: сразу партия с ботами (проверки)
var quit_on_end := false
var autofire := false
var autowalk := false             # --autowalk: держать D через ввод Godot и печатать x своего мага (проверка ходьбы)
var _walk_at := 0
var _fire_at := 0
var no_ready := false             # --no-ready: с --bot/--mode остаться на выборе героев (проверки)
var replay_name := ""             # --replay ИМЯ: проиграть запись records/demos/<имя>.rec.gz (проверки)
var movie_name := ""              # --movie ИМЯ: проиграть ролик records/movies/<имя>.rec.gz (проверки)
var recent_test := false          # --recent: открыть «Последние игры» (проверки)
var replay_room := ""             # --replay-room ИМЯ: открыть повтор сервера (проверки)
var hotseat := false
var debug_input := false
var hotseat_devices := {"blue": "g_", "red": "g2_"}   # раскладки мест за одним компьютером                 # за одним компьютером (два места на одном соединении)
var _hotseat_ready := {}             # какие места уже отправлены «готов» (по одному за такт)
var tutorial_test := false         # --tutorial: сразу открыть обучение стрельбе (проверки)
var settings_test := ""           # --settings / --settings-keys: открыть настройки (проверки)
var hero := ""                    # --hero ИМЯ: герой при автоматическом выборе (проверки)

var screens: Control              # слой экранов-интерфейсов
var status: Label                 # строка «подключаюсь…», «пакет 12/400», ошибки
var connect_screen
var menu_screen
var settings_screen
var help_screen
var local := false               # игра на своём сервере (из меню): после партии — в меню, а не в лобби
var _connect_until := 0.0        # свой сервер ещё поднимается — пробуем подключиться до этого времени
var entry_screen
var lobby_screen
var room_screen
var play_screen
var recent_screen
var music: AudioStreamPlayer
var _ping_at := 0
var _heard_at := 0
var _lost_at := -1.0              # время обрыва (с) — пока пытаемся вернуться
var _retry_at := 0.0
var _bots_seated := false


# Окно шире 1000×724 (aspect "expand"): всё стоит по центру, по бокам — фон, в партии — продолжение земель.
const STAGE := Vector2(1000, 724)
var margin := 0.0                          # ширина поля сбоку от сцены, пикс сцены
var ui_layer: CanvasLayer


func _layout() -> void:
	var vis := get_viewport().get_visible_rect().size
	margin = maxf(0.0, floorf((vis.x - STAGE.x) / 2.0))
	get_viewport().canvas_transform = Transform2D(0, Vector2(margin, 0))     # партия (поле, HUD)
	if ui_layer != null:
		ui_layer.offset = Vector2(margin, 0)
	if play_screen != null and play_screen.layer != null:
		play_screen.layer.offset = Vector2(margin, 0)


func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	var bg := ColorRect.new()
	bg.color = UI.BG
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE         # иначе фон съедает щелчки — выстрел мышью не доходит
	var under := CanvasLayer.new()
	under.layer = -1
	under.add_child(bg)
	add_child(under)
	var layer := CanvasLayer.new()
	layer.layer = 1
	add_child(layer)
	ui_layer = layer
	screens = Control.new()
	screens.size = STAGE                   # экраны рисуются на сцене 1000×724, сцена — по центру окна (_layout)
	screens.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(screens)
	get_viewport().size_changed.connect(_layout)
	_layout.call_deferred()
	status = UI.label("", 18, UI.DIM)
	status.position = Vector2(20, 690)
	layer.add_child(status)
	pack = Pack.new()
	add_child(pack)
	pack.progress.connect(func(done, total): status.text = "content %d / %d" % [done, total])
	pack.core_ready.connect(_on_pack_ready)
	pack.failed.connect(func(why): status.text = "content error: " + why)
	quit_on_end = "--quit-on-end" in args
	no_ready = "--no-ready" in args
	autofire = "--autofire" in args
	autowalk = "--autowalk" in args
	if "--bot" in args:
		auto = "1v1"
	var m := args.find("--mode")
	if m >= 0 and m + 1 < args.size():
		auto = args[m + 1]
	var h := args.find("--hero")                # --hero ИМЯ: герой при автоматическом выборе (проверки)
	if h >= 0 and h + 1 < args.size():
		hero = args[h + 1]
	var show_help := "--help-screen" in args   # --help-screen: сразу открыть справку (проверки)
	var rp := args.find("--replay")             # --replay ИМЯ: проиграть запись (проверки)
	if rp >= 0 and rp + 1 < args.size():
		replay_name = args[rp + 1]
	var mv := args.find("--movie")              # --movie ИМЯ: проиграть ролик (проверки)
	if mv >= 0 and mv + 1 < args.size():
		movie_name = args[mv + 1]
	recent_test = "--recent" in args
	tutorial_test = "--tutorial" in args
	debug_input = "--debug-input" in args
	if "--settings" in args:
		settings_test = "settings"
	if "--settings-keys" in args:
		settings_test = "keys"
	var rr := args.find("--replay-room")        # --replay-room ИМЯ: открыть повтор сервера (проверки)
	if rr >= 0 and rr + 1 < args.size():
		replay_room = args[rr + 1]
	var shot := args.find("--shot")             # --shot файл.png секунд: снимок экрана и выход (проверки)
	if shot >= 0 and shot + 2 < args.size():
		var path: String = args[shot + 1]
		get_tree().create_timer(float(args[shot + 2])).timeout.connect(func():
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png(path)
			quit())
	_load_cached_assets()
	connect_screen = ConnectScreen.new()
	connect_screen.setup(self)
	menu_screen = MenuScreen.new()
	menu_screen.setup(self)
	settings_screen = SettingsScreen.new()
	settings_screen.setup(self)
	help_screen = HelpScreen.new()
	help_screen.setup(self)
	apply_settings()
	hotseat = auto == "hotseat"
	open_menu()
	if settings_test != "":
		open_settings()
		if settings_test == "keys":
			settings_screen.keys_mode = true
			settings_screen.build()
		return
	if show_help:
		open_help()
		return
	if movie_name != "":
		open_movie(movie_name)
		return
	if replay_name != "":
		_open_replay()
		return
	if _startup_intro():
		open_movie("intro", func(): open_menu())
		return
	var i := args.find("--server")
	if i >= 0 and i + 1 < args.size():
		connect_to(args[i + 1])
	elif auto != "":
		play_local(auto)


# Пакет, скачанный раньше (любым сервером), — тексты и шрифт для меню до подключения.
func _load_cached_assets() -> void:
	var c = JSON.parse_string(FileAccess.get_file_as_string(pack.files_dir() + "content.json")) \
		if FileAccess.file_exists(pack.files_dir() + "content.json") else null
	if c is Dictionary:
		assets = Assets.new(pack.files_dir(), c)
		assets.lang = str(Settings.get_value("lang", "code", "en"))
		theme = UI.theme(assets)
		_start_music()


func open_menu() -> void:
	menu_screen.build()
	_show(menu_screen)


func open_online() -> void:
	if OS.get_name() == "Web":                    # браузер — сразу сервер сайта, с которого открыта страница
		var host = JavaScriptBridge.eval("location.host")
		var secure = JavaScriptBridge.eval("location.protocol") == "https:"
		connect_to(("wss://%s/" if secure else "ws://%s/") % host)
		return
	connect_screen.build()
	_show(connect_screen)


func _open_replay() -> void:
	open_replay(replay_name)


# Вступительный ролик при запуске (как в pygame): не в сети и не в отладочных режимах.
func _startup_intro() -> bool:
	if not bool(Settings.get_value("ui", "intro_on_start", true)):
		return false
	if "--intro" in OS.get_cmdline_user_args():   # отладочный показ ролика вместе с --shot
		return true
	for flag in ["--shot", "--bot", "--mode", "--server", "--replay", "--movie", "--help-screen", "--help-tab", "--help-land", "--help-sel", "--help-kind",
			"--settings", "--settings-keys", "--tutorial", "--recent", "--replay-room"]:
		if flag in OS.get_cmdline_user_args():
			return false
	if assets == null or pack == null:
		return false
	return FileAccess.file_exists(pack.files_dir() + "records/movies/intro.rec.gz")


func _start_music() -> void:
	if music != null:
		if not music.playing:
			music.play()
		return
	if assets == null:
		return
	var path := "music/background-normal-01.mp3"
	var files: Dictionary = pack.manifest.get("files", {})
	if not FileAccess.file_exists(pack.files_dir() + path):
		path = ""
		for p in files:
			if str(p).begins_with("music/background-"):
				path = str(p)
				break
	if path == "":
		return
	var stream = assets.sound(path)
	if stream == null:
		return
	if "loop" in stream:
		stream.loop = true
	music = AudioStreamPlayer.new()
	music.stream = stream
	add_child(music)
	var ml := float(Settings.get_value("audio", "music", 5))
	music.volume_db = -80.0 if ml <= 0 else linear_to_db(ml / 10.0) - 6.0
	music.play()


func open_movie(name: String, back := Callable()) -> void:
	if assets == null:
		status.text = "нет пакета содержимого для ролика"
		return
	if music != null:
		music.stop()
	var resume := func():
		_start_music()
		if back.is_valid():
			back.call()
	var ms := ScenePlayer.new()             # кадры — запись настоящей игры по сценарию ролика
	ms.setup(self, name, resume)
	_show(ms)


# Повтор «Последних игр»: сервер пересчитывает партию и шлёт поток снимков.
func open_replay_room(rec: String) -> void:
	if rec == "":
		return
	in_room = true
	seat = null
	seat_token = ""
	play_screen.reset()
	play_screen.seat = null
	play_screen.room = {}
	_show(null)
	send({"type": "replay_open", "name": rec})


# Обучение (5.5): комната-сценарий, маг слушает обычные команды.
func open_scenario(name: String) -> void:
	in_room = true
	seat = null
	play_screen.reset()
	play_screen.seat = null
	play_screen.room = {}
	_show(null)
	send({"type": "scenario_open", "name": name})


func open_lobby() -> void:
	_back_to_lobby("")


func open_replay(rec: String, back := Callable()) -> void:
	if assets == null:
		status.text = "нет пакета содержимого для записи"
		return
	var rs := ScenePlayer.new()             # сценка артефакта во весь экран (--replay <артефакт>): по кругу, Esc — назад
	rs.setup(self, rec, back)
	rs.folder = "demos"
	rs.loop = true
	_show(rs)


func open_settings(back := Callable()) -> void:
	settings_screen.back_to = back
	settings_screen.build()
	_show(settings_screen)


func open_help() -> void:
	help_screen.build()
	_show(help_screen)


# Выход: остановить свой сервер и закрыть игру. Экраны не освобождать вручную — кнопка «Выход», которая
# сюда звонит, сама на экране (освобождение во время её сигнала — ошибка); дерево освободит всё само.
func quit() -> void:
	LocalServer.stop()
	if music != null:
		music.stop()
	_free_kept.call_deferred()
	get_tree().quit.call_deferred()


# Экраны вне дерева сами не освобождаются: на выходе — освободить, иначе Godot пишет сотни «leaked at exit».
func _free_kept() -> void:
	for sc in _kept():
		if sc != null and is_instance_valid(sc) and not sc.is_inside_tree():
			sc.free()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST or what == NOTIFICATION_PREDELETE:
		LocalServer.stop()
		if what == NOTIFICATION_WM_CLOSE_REQUEST:
			_free_kept()


func apply_settings() -> void:
	var full: bool = Settings.get_value("video", "fullscreen", false)
	if OS.get_name() != "Web" and DisplayServer.get_name() != "headless":
		# только если режим и правда меняется: повторный «полный экран» (apply_settings зовётся и при старте
		# партии) на части оконных менеджеров Linux сворачивал окно
		var want := DisplayServer.WINDOW_MODE_FULLSCREEN if full else DisplayServer.WINDOW_MODE_WINDOWED
		var now := DisplayServer.window_get_mode()
		var now_full := now in [DisplayServer.WINDOW_MODE_FULLSCREEN, DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN]
		if now_full != full:
			DisplayServer.window_set_mode(want)
	if assets != null:
		assets.lang = str(Settings.get_value("lang", "code", "en"))
	if play_screen != null:
		play_screen.sfx.level = float(Settings.get_value("audio", "sfx", 5))
	if music != null:
		var ml := float(Settings.get_value("audio", "music", 5))
		music.volume_db = -80.0 if ml <= 0 else linear_to_db(ml / 10.0) - 6.0


# «Играть с ботом» / «2 на 2»: свой сервер на этом компьютере, сразу комната с ботами, выбор героя — свой.
func play_local(mode: String) -> void:
	hotseat = mode == "hotseat"
	var u := LocalServer.start()
	if u == "":
		menu_screen.show_note("Cannot start a local server (no spellgunners-server next to the game)")
		return
	local = true
	auto = mode
	no_ready = no_ready or not quit_on_end     # проверки (--quit-on-end) — без выбора героя
	connect_to(u)
	_connect_until = Time.get_ticks_msec() / 1000.0 + 20.0


# Постоянные экраны: живут всю игру, между показами лежат вне дерева. Временные (ролик, сценка) — освобождаются.
func _kept() -> Array:
	return [connect_screen, menu_screen, settings_screen, help_screen, lobby_screen, recent_screen, room_screen,
		entry_screen]


func _show(screen: Control) -> void:
	var kept := _kept()
	for c in screens.get_children():
		screens.remove_child(c)
		if c != screen and not c in kept:
			c.queue_free()
	if screen != null:
		screens.add_child(screen)
		if theme != null:
			screen.theme = theme
	if play_screen != null:
		play_screen.visible = screen == null


# ------------------------------------------------------------------ связь

func connect_to(address: String) -> void:
	url = address
	conn = Connection.new()
	conn.open(url)
	_heard_at = Time.get_ticks_msec()
	status.text = "Connecting to %s…" % url


func send(msg: Dictionary) -> void:
	if conn != null:
		conn.send(msg)


func disconnect_to_menu() -> void:
	if conn != null:
		conn.close()
	conn = null
	in_room = false
	seat = null
	_lost_at = -1.0
	_connect_until = 0.0
	local = false
	status.text = ""
	open_menu()


func player_name() -> String:
	return Settings.get_value("player", "name", "")


func _process(_dt: float) -> void:
	if conn == null:
		return
	for msg in conn.poll():
		_heard_at = Time.get_ticks_msec()
		_on_message(msg)
	if conn == null:
		return
	var now := Time.get_ticks_msec()
	if conn.is_open() and now - _ping_at > 1000:          # без сообщений 3 с сервер считает связь оборванной
		_ping_at = now
		send({"type": "ping", "t": now / 1000.0})
	var silent: bool = conn.is_open() and now - _heard_at > SILENCE * 1000
	if conn.is_closed() and not conn.ever_open() and now / 1000.0 < _connect_until:
		if now - _heard_at > 500:                          # свой сервер ещё поднимается — ещё попытка
			conn = Connection.new()
			conn.open(url)
			_heard_at = now
		return
	if conn.is_closed() or silent:
		_on_lost()
	if autofire and play_screen != null and play_screen.visible and now - _fire_at > 500:
		_fire_at = now                                     # --autofire: щелчок ЛКМ через ввод Godot (проверка пути мыши)
		for pressed in [true, false]:
			var ev := InputEventMouseButton.new()
			ev.button_index = MOUSE_BUTTON_LEFT
			ev.pressed = pressed
			ev.position = Vector2(700, 400)
			Input.parse_input_event(ev)
	if autowalk and play_screen != null and play_screen.visible and now - _walk_at > 1000:
		_walk_at = now
		var ev := InputEventKey.new()
		ev.keycode = KEY_D
		ev.physical_keycode = KEY_D
		ev.pressed = true
		Input.parse_input_event(ev)
		var p = play_screen.me() if play_screen.state != null else null
		if p is Dictionary and not p.is_empty():
			print("autowalk: phase=%s x=%.0f y=%.0f" % [play_screen.room.get("phase"), p["x"], p["y"]])
	if quit_on_end and play_screen != null and play_screen.state != null and play_screen.state.get("winner") != null:
		print("итог: winner=%s time=%.0f my_shots=%d" % [play_screen.state.get("winner"), play_screen.state.get("time", 0.0), play_screen.my_shots])
		get_tree().quit()


func _on_lost() -> void:
	var now := Time.get_ticks_msec() / 1000.0
	if not in_room or seat_token == "":                    # не в партии — просто к экрану адреса
		var why: String = conn.error
		disconnect_to_menu()
		menu_screen.show_note(assets.text("net.lost") if assets else "Connection lost: " + why)
		return
	if _lost_at < 0:
		_lost_at = now
		conn.close()
	if now - _lost_at > RECONNECT_FOR:
		disconnect_to_menu()
		menu_screen.show_note(assets.text("net.lost"))
		return
	status.text = assets.text_args("net.reconnecting", {"s": int(RECONNECT_FOR - (now - _lost_at))})
	if now >= _retry_at:
		_retry_at = now + 1.0
		conn = Connection.new()
		conn.open(url)
		_heard_at = Time.get_ticks_msec()


# ------------------------------------------------------------------ сообщения

func _on_message(msg: Dictionary) -> void:
	var kind: String = msg.get("type", "")
	match kind:
		"hello":
			if msg.get("proto") != 2:                      # первое hello (форма v1): имя и номер сервера
				server_id = str(msg.get("id", ""))
				server_name = str(msg.get("server", ""))
				return
			if msg.get("proto2") != Connection.PROTO2:
				status.text = "The server runs another game version — update the game"
				return
			if pack.core_done and pack.version == msg.get("content", ""):
				_after_pack()                              # переподключение: пакет уже есть
			else:
				pack.start(_content_base(msg), msg.get("content", ""))
		"auth":
			if msg.get("ok"):
				if msg.get("token"):
					Settings.set_account(server_id, {"token": msg["token"], "user": msg.get("user", "")})
					Settings.set_value("player", "name", msg.get("user", ""))
				if not in_room:
					enter_lobby()
			else:
				if msg.get("why") == "expired":
					Settings.set_account(server_id, {})
				_open_entry()
				entry_screen.auth_failed(str(msg.get("why", "")))
		"lobby", "lobby_chat", "lobby_chat_log", "challenged", "challenge_over", "declined":
			if _want_bot and msg.get("type") == "lobby":
				_want_bot = false
				send({"type": "bot_game", "level": str(Settings.get_value("bot", "level", "normal"))})
				return
			if lobby_screen != null:
				lobby_screen.on_message(msg)
		"seat":
			seat = msg.get("you")
			room_id = msg.get("room", room_id)
			seat_token = str(msg.get("token", seat_token))
			if not in_room:
				_enter_room()
			play_screen.seat = seat
		"watch":
			seat = null
			room_id = msg.get("room")
			seat_token = ""
			_enter_room()
		"room_state":
			_on_room_state(msg)
		"recent":
			recent_screen.build(msg.get("list", []))
			_show(recent_screen)
		"replay_error":
			status.text = "replay: " + str(msg.get("why", ""))
			open_lobby()
		"hint":
			play_screen.show_hint(str(msg.get("key", "")), msg.get("args"))
		"goal_done":
			play_screen.show_goal(str(msg.get("goal", "")))
		"scenario_error":
			status.text = "scenario: " + str(msg.get("why", ""))
			open_lobby()
		"static":
			play_screen.on_static(msg)
		"snap":
			play_screen.on_snap(msg)
		"room_closed":
			_back_to_lobby(assets.text("lobby.closed." + str(msg.get("why"))))
		"full":
			lobby_screen.notice = assets.text("lobby.full")
		"noroom":
			if in_room:                                    # место не вернуть — в лобби
				_back_to_lobby(assets.text("net.err.noroom"))
		"bye":
			disconnect_to_menu()
			menu_screen.show_note(assets.text("net.err.bye"))


func _content_base(hello: Dictionary) -> String:
	if hello.get("content_url"):
		return hello["content_url"]
	var host := url.trim_prefix("wss://").trim_prefix("ws://").get_slice("/", 0).get_slice(":", 0)
	return "http://%s:%d/" % [host, int(hello.get("content_port", 5561))]


func _on_pack_ready() -> void:
	assets = Assets.new(pack.files_dir(), pack.content)
	assets.lang = str(Settings.get_value("lang", "code", "en"))
	theme = UI.theme(assets)
	if play_screen != null:
		play_screen.queue_free()
	lobby_screen = LobbyScreen.new()
	lobby_screen.setup(self)
	recent_screen = RecentScreen.new()
	recent_screen.setup(self)
	room_screen = RoomScreen.new()
	room_screen.setup(self)
	entry_screen = EntryScreen.new()
	entry_screen.setup(self)
	play_screen = PlayScreen.new()
	add_child(play_screen)
	_layout.call_deferred()
	play_screen.setup(self)
	play_screen.visible = false
	apply_settings()
	_start_music()
	_after_pack()


# Пакет на месте: вход. Переподключение в партию — сразу на своё место.
func _after_pack() -> void:
	status.text = ""
	var g := OS.get_cmdline_user_args().find("--guest")      # --guest ИМЯ: сразу в лобби гостем (проверки)
	if g >= 0 and g + 1 < OS.get_cmdline_user_args().size() and _lost_at < 0:
		Settings.set_value("player", "name", OS.get_cmdline_user_args()[g + 1])
		Settings.set_account(server_id, {"guest": true})
	var acc := Settings.account(server_id)
	if _lost_at >= 0 and seat_token != "":
		if acc.get("token"):
			send({"type": "resume", "token": acc["token"]})
		send({"type": "join", "room": room_id, "role": "player", "token": seat_token, "name": player_name()})
		_lost_at = -1.0
		return
	if acc.get("token"):
		send({"type": "resume", "token": acc["token"]})
		status.text = assets.text_args("entry.entering", {"name": acc.get("user", "")})
	elif acc.get("guest") or auto != "":
		enter_lobby()
	else:
		_open_entry()


func _open_entry() -> void:
	send({"type": "wait"})                    # серверу: человек выбирает, как войти, — не закрывать
	_show(entry_screen)


func enter_lobby() -> void:
	status.text = ""
	send({"type": "lobby", "name": player_name() if player_name() else assets.text("acc.guest_default")})
	_show(lobby_screen)
	if auto == "hotseat":
		send({"type": "create", "name": player_name() if player_name() else "hotseat", "seats": ["blue", "red"]})
		return
	if tutorial_test:
		open_scenario("shooting")
		return
	if replay_room != "":
		open_replay_room(replay_room)
		return
	if recent_test:
		send({"type": "recent"})
		return
	if auto == "1v1":
		send({"type": "bot_game", "level": "normal"})
	elif auto == "2v2":
		send({"type": "team_game"})


# 1×1 с ботом (бот выбран в списке красного места): выйти из комнаты за одним компьютером и создать bot-комнату
# в той же сессии. Сообщения, посланные из комнаты, комната забирает себе, поэтому «игра с ботом» уходит, только
# когда сервер вернул нас в лобби (ответ на «lobby» — см. _want_bot в _on_message).
var _want_bot := false


func start_bot_room() -> void:
	hotseat = false
	auto = ""
	play_screen.hotseat = false
	_want_bot = true
	send({"type": "leave"})
	in_room = false
	seat = null
	get_tree().create_timer(0.3).timeout.connect(func():
		send({"type": "lobby", "name": player_name() if player_name() else "Tester"}))


func _enter_room() -> void:
	in_room = true
	_bots_seated = false
	play_screen.reset()
	play_screen.seat = seat
	lobby_screen.entered_room()
	_show(room_screen)
	if "--bot-seat" in OS.get_cmdline_user_args():     # проверка: как выбрать бота в списке красного места
		if hotseat:
			start_bot_room.call_deferred()
		else:                                          # в bot-комнате — забить и «готов» за себя
			for i in 2:
				get_tree().create_timer(1.0 + i).timeout.connect(func():
					send({"type": "draft", "side": str(seat), "action": "advance"}))


func leave_room() -> void:
	send({"type": "leave"})
	play_screen.reset()                     # снять паузу-меню и всё от прошлой партии
	if local:
		disconnect_to_menu()
		return
	_back_to_lobby("")


func _back_to_lobby(notice: String) -> void:
	_hotseat_ready.clear()
	in_room = false
	seat = null
	seat_token = ""
	auto = ""
	play_screen.room = {}
	lobby_screen.notice = notice
	send({"type": "lobby", "name": player_name()})
	_show(lobby_screen)


func _on_room_state(msg: Dictionary) -> void:
	if not in_room:
		return
	if msg.get("phase") == "scenario" and msg.get("scenario") is Dictionary:
		seat = msg["scenario"].get("you")
	var seats = msg.get("seats")
	if seats is Dictionary:
		for sid in seats:
			var info = seats[sid]
			if info is Dictionary:
				seat_names[sid] = "bot" if info.get("who") == "bot" else info.get("name", "")
	if hotseat:
		seat = "blue"
		play_screen.hotseat = true
	play_screen.room = msg
	play_screen.seat = seat
	var phase: String = msg.get("phase", "")
	if phase == "lobby":
		if auto != "" and seat != null:
			_auto_pick(msg)
		room_screen.show_room(msg)
		if room_screen.get_parent() != screens:
			_show(room_screen)
	elif not play_screen.visible:
		_show(null)


# Проверки (--bot, --mode 2v2): боты на свободные места и «готов» без экрана выбора.
func _auto_pick(msg: Dictionary) -> void:
	if msg.get("mode") == "2v2" and not _bots_seated:
		_bots_seated = true
		for s in ["blue2", "red", "red2"]:
			if s != seat:
				send({"type": "seat_bot", "seat": s, "on": true})
	if not no_ready and hotseat:
		for s in ["blue", "red"]:
			if not _hotseat_ready.has(s):
				_hotseat_ready[s] = true
				send({"type": "ready", "ready": true, "seat": s})
				break
		return
	if not no_ready:
		if hero != "":                         # свой герой: просмотр и «забил» одним сообщением
			var side := "blue" if str(seat).begins_with("blue") else "red"
			send({"type": "draft", "side": side, "action": "advance", "hero": hero})
		send({"type": "ready", "ready": true})


# F11 — окно / полный экран, как в старом клиенте; запоминается в настройках.
func _input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo and e.keycode == KEY_F11 and OS.get_name() != "Web":
		Settings.set_value("video", "fullscreen", not bool(Settings.get_value("video", "fullscreen", false)))
		apply_settings()
		get_viewport().set_input_as_handled()


# Музыка меню на паузе, пока в справке идёт сценка: слышны только её звуки (как в старом клиенте).
func music_quiet(on: bool) -> void:
	if music != null:
		music.stream_paused = on
