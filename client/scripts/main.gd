# Приложение: связывает части и переключает экраны. Само почти ничего не решает:
#   session.gd  — сервер: соединение, вход, лобби, комната, переподключение, своя партия (приватный сервер)
#   pack.gd     — пакет содержимого сервера (тексты, картинки, звуки, записи)
#   music.gd    — музыка меню
#   dev.gd, dev_driver.gd — флаги и автоматика ручных проверок (в игровом коде их нет)
#   screens/*   — экраны; читают session, действуют через app.send / session / методы open_* ниже
#
# Экран всегда ровно один (show_screen). Все экраны — Control размера сцены STAGE (1000×724) в одном слое;
# окно шире — сцена стоит по центру (_layout), по бокам — фон, в партии — продолжение земель.
# Постоянные экраны живут всю игру (меню, лобби…); временные (ролик, сценка) освобождаются, когда их сменили.
extends Node

const Dev = preload("res://scripts/app/dev.gd")
const DevDriver = preload("res://scripts/app/dev_driver.gd")
const Session = preload("res://scripts/app/session.gd")
const Updater = preload("res://scripts/app/updater.gd")
const Pack = preload("res://scripts/content/pack.gd")
const Assets = preload("res://scripts/content/assets.gd")
const Settings = preload("res://scripts/settings.gd")
const Music = preload("res://scripts/audio/music.gd")
const ScenePlayer = preload("res://scripts/scene/scene_player.gd")
const UI = preload("res://scripts/ui/ui.gd")
const ConnectScreen = preload("res://scripts/screens/connect_screen.gd")
const EntryScreen = preload("res://scripts/screens/entry_screen.gd")
const LobbyScreen = preload("res://scripts/screens/lobby_screen.gd")
const RoomScreen = preload("res://scripts/screens/room_screen.gd")
const PlayScreen = preload("res://scripts/screens/play_screen.gd")
const Sheets = preload("res://scripts/render/sheets.gd")
const LoadingScreen = preload("res://scripts/screens/loading_screen.gd")
const StartScreen = preload("res://scripts/screens/start_screen.gd")
const MenuScreen = preload("res://scripts/screens/menu_screen.gd")
const SettingsScreen = preload("res://scripts/screens/settings_screen.gd")
const HelpScreen = preload("res://scripts/screens/help_screen.gd")
const RecentScreen = preload("res://scripts/screens/recent_screen.gd")
const Console = preload("res://scripts/ui/console.gd")
const NetStats = preload("res://scripts/ui/net_stats.gd")

const STAGE := Vector2(1000, 724)

var session: Session
var updater: Updater              # обновление собранной игры с GitHub Releases (app/updater.gd)
var pack: Pack
var assets                        # Assets — тексты, картинки, звуки пакета (null — пакета ещё нет)
var theme: Theme
var music: Music
var margin := 0.0                 # окно шире сцены: столько пикселей сцены слева и справа (партия рисует там землю)

var screens: Control              # слой экранов: ровно один ребёнок — текущий экран
var status: Label                 # строка внизу: «подключаюсь…», «пакет 12/400», ошибки
var _layer: CanvasLayer

# постоянные экраны: меню есть всегда; остальные — когда есть пакет
var menu_screen
var connect_screen
var settings_screen
var help_screen
var entry_screen
var lobby_screen
var room_screen
var play_screen
var recent_screen
var net_stats                     # панель замеров (/net): кадры и связь (ui/net_stats.gd)
var console                       # консоль (~) — в партии и на выборе героев (ui/console.gd); создаётся при первом ~


func _ready() -> void:
	if _restart_clean():
		return
	updater = Updater.new()
	add_child(updater)
	if updater.selftest:
		_update_selftest()
		return
	var bg := ColorRect.new()
	bg.color = UI.BG
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var under := CanvasLayer.new()
	under.layer = -1
	under.add_child(bg)
	add_child(under)
	_layer = CanvasLayer.new()
	add_child(_layer)
	screens = Control.new()
	screens.size = STAGE
	screens.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_layer.add_child(screens)
	status = UI.label("", 18, UI.DIM)
	status.position = Vector2(20, 690)
	status.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_layer.add_child(status)
	net_stats = NetStats.new()
	net_stats.setup(self)
	_layer.add_child(net_stats)
	get_viewport().size_changed.connect(_layout)
	_layout()

	music = Music.new()
	add_child(music)
	pack = Pack.new()
	add_child(pack)
	pack.progress.connect(func(done, total):
		if not session.quiet and not _booting:
			status.text = "content %d / %d" % [done, total])
	pack.core_ready.connect(_on_pack_ready)
	pack.failed.connect(_on_pack_failed)
	session = Session.new()
	add_child(session)
	session.status.connect(func(t): status.text = t)
	session.need_pack.connect(func(base, ver): pack.start(base, ver))
	session.need_entry.connect(_on_need_entry)
	session.in_lobby.connect(func():
		if not session.local:                 # своя партия: лобби приватного сервера не показываем
			show_screen(lobby_screen))
	session.in_room.connect(_on_in_room)
	session.room_changed.connect(_on_room_changed)
	session.left_room.connect(_on_left_room)
	session.closed.connect(_on_session_closed)
	session.message.connect(_on_message)

	_use_assets(_cached_assets())
	menu_screen = _keep(MenuScreen.new())
	connect_screen = _keep(ConnectScreen.new())
	settings_screen = _keep(SettingsScreen.new())
	help_screen = _keep(HelpScreen.new())
	apply_settings()
	if OS.has_feature("web"):                # пакет — сразу, с сайта; потом щелчок и ролик
		_boot_site(_site() + "/content/")
		return
	if Dev.has("--site"):                    # та же загрузка на компьютере (проверка): --site http://хост/content/
		_boot_site(Dev.value("--site"))
		return
	if Dev.jumps() or Dev.has("--intro"):
		var driver := DevDriver.new()
		add_child(driver)
		driver.start(self)
		return
	if _intro_ready():
		open_movie("intro", open_menu)
	else:
		open_menu()
	updater.changed.connect(func(): menu_screen.show_update())
	updater.check()
	session.warm_local()                      # свой сервер — сразу: свежий пакет для справки, ролика, обучения


# ------------------------------------------------------------------ браузер: загрузка при открытии страницы

var _assets_version := ""                 # версия пакета, из которого assets ("" — из кеша до подключения)
var _booting := false                     # качаем пакет с сайта, ещё до подключения к серверу


# Пакет того же сайта, с которого открыта страница: скачан раньше — докачается только новое. Не вышло — меню:
# при подключении к серверу пакет попробуем ещё раз.
func _boot_site(base: String) -> void:
	_booting = true
	var sc := LoadingScreen.new()
	sc.setup(self)
	show_screen(sc)
	pack.start_latest(base)


func _boot_done() -> void:
	_booting = false
	status.text = ""
	if not _intro_ready():
		open_menu()
		return
	var start := StartScreen.new()            # без щелчка браузер не даст ролику звук
	start.setup(self, func(): open_movie("intro", open_menu))
	show_screen(start)


func _on_pack_failed(why: String) -> void:
	status.text = "content error: " + why
	if _booting:
		_boot_done()
		if assets == null:                    # прежний пакет есть — играем с ним и не пугаем
			status.text = "Could not load the game content: " + why


# Сайт, с которого открыта страница: "https://хост".
func _site() -> String:
	return str(JavaScriptBridge.eval("location.origin"))


# «Update to X» в меню: скачать (первое нажатие), поставить (когда скачано) — и выйти: новая версия
# уже запущена (Linux) или ставится установщиком (Windows), он запустит её сам.
func run_update() -> void:
	if updater.state in ["available", "error"]:
		updater.start()
		while updater.state in ["downloading", "verifying"]:
			await updater.changed
	if updater.state == "ready" and updater.install():
		session.shutdown()
		get_tree().quit()


# Проверка обновления с подставным выпуском (CI): скачать, проверить, поставить в --update-target, выйти.
func _update_selftest() -> void:
	if not updater.enabled():
		print("update selftest: FAIL (no version: application/config/version is empty)")
		get_tree().quit(1)
		return
	updater.check()
	while updater.state in ["checking", "downloading", "verifying"]:     # проверка (и докачка сервера)
		await updater.changed
	if updater.state == "available":
		updater.start()
		while updater.state in ["downloading", "verifying"]:
			await updater.changed
	var ok := false
	if updater.state == "ready":
		ok = updater.install()
	elif updater.state == "none":                    # нечего ставить — годится, если сервер на месте
		ok = not updater.server_missing()
	print("update selftest: %s (state %s%s)" % ["OK" if ok else "FAIL", updater.state,
		", " + updater.error if updater.error != "" else ""])
	get_tree().quit(0 if ok else 1)


# Старый pygame-клиент, поставив эту игру вместо себя, запускает её из своего процесса — с окружением
# PyInstaller: LD_LIBRARY_PATH указывает на его распакованные библиотеки (свой libX11, libstdc++…).
# Тогда перезапускаемся с чистым окружением. true — перезапустились, этот процесс выходит.
func _restart_clean() -> bool:
	if not OS.has_feature("linux") or not OS.has_feature("template"):
		return false
	var ld := OS.get_environment("LD_LIBRARY_PATH")
	if not OS.has_environment("_MEIPASS2") and not ld.contains("_MEI") \
			and not OS.has_environment("PYINSTALLER_RESET_ENVIRONMENT"):
		return false
	if OS.has_environment("LD_LIBRARY_PATH_ORIG"):
		OS.set_environment("LD_LIBRARY_PATH", OS.get_environment("LD_LIBRARY_PATH_ORIG"))
	else:
		OS.unset_environment("LD_LIBRARY_PATH")
	for v in ["LD_LIBRARY_PATH_ORIG", "_MEIPASS2", "_PYI_APPLICATION_HOME_DIR", "_PYI_ARCHIVE_FILE",
			"_PYI_PARENT_PROCESS_LEVEL", "_PYI_LINUX_PROCESS_NAME", "PYINSTALLER_RESET_ENVIRONMENT"]:
		OS.unset_environment(v)
	OS.create_process(OS.get_executable_path(), OS.get_cmdline_user_args())
	get_tree().quit()
	return true


# Окно шире сцены: сцена по центру.
func _layout() -> void:
	var vis := get_viewport().get_visible_rect().size
	margin = maxf(0.0, floorf((vis.x - STAGE.x) / 2.0))
	_layer.offset = Vector2(margin, 0)
	for sc in screens.get_children():          # экраны во всю ширину окна (меню) раскладываются заново
		if sc.has_method("relayout"):
			sc.relayout()


func _keep(screen: Control) -> Control:
	screen.setup(self)
	return screen


# Пакет, скачанный раньше (любым сервером), — тексты, шрифт и музыка для меню до подключения.
func _cached_assets():
	var path: String = pack.files_dir() + "content.json"
	var c = JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else null
	return Assets.new(pack.files_dir(), c) if c is Dictionary else null


func _use_assets(a) -> void:
	if a == null:
		return
	assets = a
	assets.lang = str(Settings.get_value("lang", "code", "en"))
	theme = UI.theme(assets)
	session.texts = assets
	music.play_menu(assets, pack.files_dir())


# Спрайты и звуки боя — заранее, понемногу (лист раз в WARM_EVERY кадров), пока игрок в меню, лобби или выбирает
# героя: построенные по ходу боя, они давали рывки до 0,2 с. В бою, ролике и справке со сценками — не трогаем.
const WARM_EVERY := 3
var _warm_frame := 0
var _warm_for = null                       # ресурсы, для которых готовим
var _warm_sounds: Array = []


func _process(_dt: float) -> void:
	if assets == null or current_screen() not in [menu_screen, connect_screen, entry_screen, lobby_screen, room_screen]:
		return
	_warm_frame += 1
	if _warm_frame % WARM_EVERY != 0:
		return
	if not is_same(_warm_for, assets):
		_warm_for = assets
		_warm_sounds = Array(DirAccess.get_files_at(pack.files_dir() + "sounds")).filter(
			func(f): return f.get_extension() == "mp3")
	if not Sheets.of(assets).warm() and not _warm_sounds.is_empty():
		assets.sound("sounds/" + _warm_sounds.pop_back())


func _intro_ready() -> bool:
	return bool(Settings.get_value("ui", "intro_on_start", true)) and assets != null \
		and FileAccess.file_exists(pack.files_dir() + "records/movies/intro.rec.gz")


# ------------------------------------------------------------------ экраны

func show_screen(screen: Control) -> void:
	for c in screens.get_children():
		if c == screen:
			continue
		screens.remove_child(c)
		if not _is_kept(c):
			c.queue_free()
	if screen != null and screen.get_parent() != screens:
		screens.add_child(screen)
		if theme != null:
			screen.theme = theme
		if screen.has_method("relayout"):       # окно могло поменяться, пока экран был не показан
			screen.relayout()


func current_screen() -> Control:
	return screens.get_child(0) if screens.get_child_count() > 0 else null


func _kept() -> Array:
	return [menu_screen, connect_screen, settings_screen, help_screen, entry_screen, lobby_screen, room_screen,
		play_screen, recent_screen]


func _is_kept(screen) -> bool:
	return screen in _kept()


func open_menu() -> void:
	menu_screen.build()
	show_screen(menu_screen)


func open_online() -> void:
	if OS.get_name() == "Web":                    # браузер — сразу сервер сайта, с которого открыта страница
		var host = JavaScriptBridge.eval("location.host")
		var secure = JavaScriptBridge.eval("location.protocol") == "https:"
		connect_to(("wss://%s/" if secure else "ws://%s/") % host)
		return
	connect_screen.build()
	show_screen(connect_screen)


func open_settings(back := Callable()) -> void:
	settings_screen.back_to = back
	settings_screen.build()
	show_screen(settings_screen)


func open_help() -> void:
	help_screen.build()
	show_screen(help_screen)


# Ролик (records/movies/<имя>.rec.gz): музыка меню молчит, у ролика своя; кончился — back (или меню).
func open_movie(name: String, back := Callable()) -> void:
	if assets == null:
		status.text = "No content pack yet — connect to a server once"
		return
	var player := ScenePlayer.new()
	music.hush_while(player)                  # ролик ушёл с экрана — как угодно — музыка снова играет
	player.setup(self, name, func():
		if back.is_valid():
			back.call()
		else:
			open_menu())
	show_screen(player)


# Сценка артефакта во весь экран (records/demos/<имя>.rec.gz), по кругу; Esc — back (или меню).
func open_demo(name: String, back := Callable()) -> void:
	if assets == null:
		return
	var player := ScenePlayer.new()
	player.setup(self, name, back)
	player.folder = "demos"
	player.loop = true
	show_screen(player)


# Партия: экран поля (play_screen) — сам решает, что показывать по фазе комнаты.
func show_play() -> void:
	show_screen(play_screen)


# Выход из игры: сессию — заглушить (больше ни одного сообщения экранам), свой сервер — остановить.
func quit() -> void:
	session.shutdown()
	music.stop()
	for i in 3:                           # звук (свой поток) успевает отпустить остановленную дорожку
		await get_tree().process_frame
	get_tree().quit()


# Дерево разбирается (выход, закрытие окна): экраны вне дерева сами не освобождаются — освободить
# (иначе «leaked at exit»).
func _exit_tree() -> void:
	if session == null:                   # перезапуск с чистым окружением или проверка обновления — экранов нет
		return
	session.shutdown()
	for sc in _kept():
		if sc != null and is_instance_valid(sc) and not sc.is_inside_tree():
			sc.free()


func apply_settings() -> void:
	if OS.get_name() != "Web" and DisplayServer.get_name() != "headless":
		# только если режим и правда меняется: повторное «полный экран» на части оконных менеджеров сворачивало окно
		var full: bool = Settings.get_value("video", "fullscreen", false) == true
		var now := DisplayServer.window_get_mode()
		var now_full := now in [DisplayServer.WINDOW_MODE_FULLSCREEN, DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN]
		if now_full != full:
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN if full else DisplayServer.WINDOW_MODE_WINDOWED)
	# Чёткая картинка — рисовать в полном разрешении окна; иначе — в базовом (1000×724, по сторонам — сколько
	# влезает) и растягивать: видеокарте в разы меньше работы (слабые видеокарты, браузер), картинка чуть мягче.
	get_window().content_scale_mode = Window.CONTENT_SCALE_MODE_CANVAS_ITEMS if Settings.sharp() \
		else Window.CONTENT_SCALE_MODE_VIEWPORT
	if assets != null:
		assets.lang = str(Settings.get_value("lang", "code", "en"))
	if play_screen != null:
		play_screen.sfx.level = Settings.sfx_level()
	music.apply_volume()


# F11 — окно / полный экран; запоминается в настройках.
func _input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo and e.keycode == KEY_QUOTELEFT and _console_here():
		if console == null:
			console = Console.new()
			_layer.add_child(console)
			console.setup(self)
		var h := STAGE.y * 0.45                 # снизу экрана, во всю ширину окна
		console.size = Vector2(STAGE.x + 2 * margin, h)
		console.shown_at = Vector2(-margin, STAGE.y - h)
		console.toggle()                       # закрывает консоль сама (её _input — раньше этого)
		get_viewport().set_input_as_handled()
		return
	if e is InputEventKey and e.pressed and not e.echo and e.keycode == KEY_F11 and OS.get_name() != "Web":
		Settings.set_value("video", "fullscreen", not (Settings.get_value("video", "fullscreen", false) == true))
		apply_settings()
		get_viewport().set_input_as_handled()


# Консоль открывается в партии и на выборе героев (как в старом клиенте — там, где есть сервер и комната).
func _console_here() -> bool:
	return assets != null and session.entered and not session.away \
		and current_screen() in [play_screen, room_screen]


func console_open() -> bool:
	return console != null and console.opened


# ------------------------------------------------------------------ сервер

func connect_to(url: String) -> void:
	if session.conn != null:                  # свой сервер (поднят при запуске) — закрыть молча: идём на другой
		session.quiet = true
		session.close()
	session.open(url)


# Своя партия на этом компьютере: приватный сервер одной партии и сразу комната режима.
func play_local(mode: String) -> void:
	if not session.open_local(mode):
		menu_screen.show_note("Cannot start a local server (no spellgunners-server next to the game)")


func disconnect_to_menu() -> void:
	session.close()


func send(msg: Dictionary) -> void:
	session.send(msg)


func leave_room() -> void:
	session.leave_room()


# «В лобби»: из комнаты (повтор, обучение) — выйти из неё; из «Последних игр» — просто экран лобби
# («leave» в лобби сервер понимает как уход с сервера).
func open_lobby() -> void:
	if session.entered:
		session.leave_room()
	else:
		show_screen(lobby_screen)


# Повтор с сервера и обучение: комната без выбора героев — сразу поле.
# «Повторы» из меню (компьютер): список своего сервера — его партии и партии проверок обучения ИИ (ai_runs).
# Свой сервер ещё поднимается (запущен при старте игры) — ждём его лобби, потом просим список.
func open_local_replays() -> void:
	if not session.local or not session.has_pack:
		if session.conn != null and not session.local:     # (не должно быть: в меню связь с чужим сервером закрыта)
			session.close()
		if session.conn == null:
			session.warm_local()
		if session.conn == null:
			menu_screen.show_note("Cannot start a local server (no spellgunners-server next to the game)")
			return
		menu_screen.show_note("Starting the local server…")
		var ok := [false]
		var mark := func(): ok[0] = true
		session.in_lobby.connect(mark, CONNECT_ONE_SHOT)
		var until := Time.get_ticks_msec() + 20000
		while not ok[0] and Time.get_ticks_msec() < until and session.conn != null:
			await get_tree().process_frame
		if session.in_lobby.is_connected(mark):
			session.in_lobby.disconnect(mark)
		menu_screen.show_note("")
		if not ok[0]:
			menu_screen.show_note("The local server did not start — see logs/local/server.log")
			return
	session.drop_room()                       # своя комната ждала в меню — выйти (список «Повторов» — только в лобби)
	send({"type": "recent"})


func open_replay_room(name: String) -> void:
	if name != "":
		session.open_replay(name)
		show_play()


func open_scenario(name: String) -> void:
	session.open_scenario(name)
	show_play()


func player_name() -> String:
	return session.player_name()


func _on_pack_ready() -> void:
	var same := assets != null and _assets_version == pack.version and lobby_screen != null \
		and is_instance_valid(lobby_screen)
	if same:                                  # тот же пакет, экраны уже есть — не пересоздавать (иначе лобби пустеет)
		if _booting:
			_boot_done()
		elif session.is_open():
			session.pack_ready()
		return
	if assets == null or _assets_version != pack.version:     # тот же пакет — оставить: спрайты уже построены
		_use_assets(Assets.new(pack.files_dir(), pack.content))
		_assets_version = pack.version
	for sc in [entry_screen, lobby_screen, room_screen, play_screen, recent_screen]:   # экраны на новом пакете
		if sc != null and is_instance_valid(sc):
			if sc.get_parent() != null:
				sc.get_parent().remove_child(sc)
			sc.free()
	entry_screen = _keep(EntryScreen.new())
	lobby_screen = _keep(LobbyScreen.new())
	for msg in _lobby_seen:                   # новый экран лобби — сразу с последним известным состоянием
		lobby_screen.on_message(msg)
	room_screen = _keep(RoomScreen.new())
	play_screen = _keep(PlayScreen.new())
	recent_screen = _keep(RecentScreen.new())
	for sc in [menu_screen, connect_screen, settings_screen, help_screen]:
		sc.theme = theme
	apply_settings()
	if _booting:
		_boot_done()
	elif session.is_open():
		session.pack_ready()


func _on_need_entry(why: String) -> void:
	show_screen(entry_screen)
	if why != "":
		entry_screen.auth_failed(why)


func _on_in_room() -> void:
	play_screen.reset()
	lobby_screen.entered_room()
	show_screen(room_screen)


func _on_room_changed(room: Dictionary) -> void:
	play_screen.room = room
	if session.away:                        # своя партия: игрок в меню — комната живёт без экрана
		return
	if str(room.get("phase", "")) == "lobby":
		room_screen.show_room(room)
		if current_screen() != room_screen:
			show_screen(room_screen)
	elif current_screen() in [room_screen, lobby_screen, recent_screen]:
		show_screen(play_screen)            # выбор кончился — поле (настройки из паузы не трогаем)


func _on_left_room(notice: String) -> void:
	play_screen.reset()
	if session.local:                       # своя партия: в меню (сервер и комната остаются)
		open_menu()
		if notice != "":
			menu_screen.show_note(notice)
		return
	lobby_screen.notice = notice
	show_screen(lobby_screen)


var _lobby_seen: Array = []            # последнее состояние лобби и чат с последнего журнала — для нового экрана


func _remember_lobby(msg: Dictionary) -> void:
	match str(msg.get("type", "")):
		"lobby":
			_lobby_seen = _lobby_seen.filter(func(m): return m["type"] != "lobby")
			_lobby_seen.push_front(msg)
		"lobby_chat_log":
			_lobby_seen = _lobby_seen.filter(func(m): return m["type"] == "lobby")
			_lobby_seen.append(msg)
		"lobby_chat":
			_lobby_seen.append(msg)
			if _lobby_seen.size() > 200:
				_lobby_seen.remove_at(1)


func _on_session_closed(note: String) -> void:
	_lobby_seen = []
	if play_screen != null:
		play_screen.reset()
	open_menu()
	if note != "":
		menu_screen.show_note(note)


func _on_message(msg: Dictionary) -> void:
	match str(msg.get("type", "")):
		"console":
			if console != null:
				console.on_message(msg)
		"lobby", "lobby_chat", "lobby_chat_log", "challenged", "challenge_over", "declined", "full":
			_remember_lobby(msg)
			if lobby_screen != null:
				lobby_screen.on_message(msg)
		"recent":
			recent_screen.build(msg.get("list", []))
			show_screen(recent_screen)
		"replay_error", "scenario_error":
			status.text = "%s: %s" % [str(msg["type"]).trim_suffix("_error"), str(msg.get("error", msg.get("why", "")))]
			session.leave_room()
		"hint":
			play_screen.show_hint(str(msg.get("key", "")), msg.get("args"))
		"goal_done":
			play_screen.show_goal(str(msg.get("goal", "")))
		"static":
			play_screen.on_static(msg)
		"snap":
			play_screen.on_snap(msg)
