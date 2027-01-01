# Приложение: связывает части и переключает экраны. Само почти ничего не решает:
#   session.gd  — связь с сервером: соединение, вход, лобби, комната, переподключение. Связей две (openspec
#                 server-roles): home — свой сервер на компьютере, всю игру (своя партия, повторы, сценки, пакет);
#                 remote — сервер для сети или официальный. session — та, с которой сейчас работают экраны
#   local_server.gd — запуск своего сервера и сервера для сети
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
const Nav = preload("res://scripts/app/nav.gd")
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
const FieldBg = preload("res://scripts/render/field_bg.gd")
const LoadingScreen = preload("res://scripts/screens/loading_screen.gd")
const ConnectingScreen = preload("res://scripts/screens/connecting_screen.gd")
const StartScreen = preload("res://scripts/screens/start_screen.gd")
const MenuScreen = preload("res://scripts/screens/menu_screen.gd")
const SettingsScreen = preload("res://scripts/screens/settings_screen.gd")
const HelpScreen = preload("res://scripts/screens/help_screen.gd")
const RecentScreen = preload("res://scripts/screens/recent_screen.gd")
const AdventureScreen = preload("res://scripts/screens/adventure_screen.gd")
const Console = preload("res://scripts/ui/console.gd")
const NetStats = preload("res://scripts/ui/net_stats.gd")

const STAGE := Vector2(1000, 724)
const LocalServer = preload("res://scripts/net/local_server.gd")
const PACK_WAIT := 8.0                    # с: ролик при запуске ждёт свежий пакет своего сервера, потом — кеш
const ERRORS := {                         # отказы сервера (replay_error, scenario_error) -> строка игроку
	"version": "This replay was recorded with other game rules (an older version) and can't be shown",
	"noreplay": "The replay was not found",
	"noscenario": "The scene was not found",
	"bad": "The file is damaged",
	"full": "The server is busy, try again later",
}

var session: Session              # связь, с которой сейчас работают экраны: home или remote
var nav: Nav                      # какой экран показать (правила — client/config/navigation.json)
var home: Session                 # свой сервер (на компьютере — всю игру; в браузере — null)
var remote: Session               # сервер для сети или официальный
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
var connecting_screen             # «Подключаюсь…» (в браузере — дом, пока идёт подключение)
var connect_screen
var settings_screen
var help_screen
var entry_screen
var lobby_screen
var room_screen
var play_screen
var recent_screen
var adventure_screen               # «Adventure»: выбор героя для уровня-лабиринта (только компьютер)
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

	nav = Nav.new()
	nav.setup(self)
	music = Music.new()
	add_child(music)
	pack = Pack.new()
	add_child(pack)
	pack.progress.connect(func(done, total):
		if session != null and not session.quiet and not _booting:
			status.text = "content %d / %d" % [done, total])
	pack.core_ready.connect(_on_pack_ready)
	pack.failed.connect(_on_pack_failed)
	remote = _make_link(false)
	if not OS.has_feature("web"):          # в браузере своего сервера нет
		home = _make_link(true)
	session = home if home != null else remote

	_use_assets(_cached_assets())
	if assets != null:
		_assets_version = _cached_version     # тот же пакет придёт от сервера — листы уже построены, не строить заново
	menu_screen = _keep(MenuScreen.new())
	connecting_screen = _keep(ConnectingScreen.new())
	connect_screen = _keep(ConnectScreen.new())
	settings_screen = _keep(SettingsScreen.new())
	help_screen = _keep(HelpScreen.new())
	recent_screen = _keep(RecentScreen.new())   # не пересоздаётся с пакетом: свой сервер шлёт пакет, пока он открыт
	adventure_screen = _keep(AdventureScreen.new())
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
	updater.changed.connect(func(): menu_screen.show_update())
	updater.check()
	_start_home()                             # свой сервер — сразу: свежий пакет для справки, ролика, обучения
	if bool(Settings.get_value("ui", "intro_on_start", true)) and home != null and home.conn != null:
		status.text = "Loading…"              # ролик — со свежего пакета своего сервера (не дольше PACK_WAIT)
		var until := Time.get_ticks_msec() + int(PACK_WAIT * 1000)
		while not home.has_pack and home.conn != null and Time.get_ticks_msec() < until:
			await get_tree().process_frame
		status.text = ""
	if _intro_ready():
		open_movie("intro", _start)
	else:
		_start()


# После заставки и ролика: действие запуска (navigation.json start: в браузере — сразу на сервер), потом домой —
# дом уже по новому состоянию (подключаемся — «Connecting…», меню не мелькает).
func _start() -> void:
	var act := nav.start_action()
	if act != "" and assets != null:
		actions()[act].call()
	nav.go_home()


# Связь с сервером; события — экранам, только если это связь, с которой они сейчас работают (свой сервер в фоне
# живёт своей жизнью: его лобби и пакет экранам не мешают).
func _make_link(is_home: bool) -> Session:
	var s := Session.new()
	s.local = is_home
	s.quiet = is_home
	add_child(s)
	s.status.connect(func(t): if s == session: status.text = t)
	s.need_pack.connect(func(base, ver): if s == session: pack.start(base, ver))
	s.need_entry.connect(func(why): if s == session: _on_need_entry(why))
	s.in_lobby.connect(func(): if s == session: _on_in_lobby(s))
	s.in_room.connect(func(): if s == session: _on_in_room())
	s.room_changed.connect(func(r): if s == session: _on_room_changed(r))
	s.left_room.connect(func(n): if s == session: _on_left_room(n))
	s.closed.connect(func(n): if s == session: _on_session_closed(n))
	s.message.connect(func(m): if s == session: _on_message(m))
	s.held_game.connect(func(rid): if s == session: _ask_continue(rid))
	return s


# Свой сервер: запустить и подключить домашнюю связь (тихо). false — запустить нечем.
func _start_home() -> bool:
	if home == null:
		return false
	if home.conn != null:
		return true
	var u := LocalServer.start_own()
	if u == "":
		return false
	home.quiet = true                         # тихо: своя партия (open_local) снимет
	home.open(u, Session.LOCAL_WAIT)
	return true


# Экраны работают с этой связью. Пакет у неё свой — вернуть его (сменился, пока работали с другой).
func _use_link(s: Session) -> void:
	session = s
	if s != null and s.has_pack and s.pack_base != "" and s.pack_version != _assets_version:
		pack.start(s.pack_base, s.pack_version)


# Уйти с внешнего сервера молча (связь закрыта нами — экраны не трогать) и вернуться к своему.
func _drop_remote() -> void:
	if remote.conn != null:
		var was := session
		session = null                        # close() шлёт closed — экранам он ни к чему
		remote.close()
		session = was
	if home != null:
		_use_link(home)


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


var _boot_warming := false


func _boot_done() -> void:
	if _boot_warming:                         # уже готовим (пакет пришёл ещё раз) — допишет та же загрузка
		return
	_boot_warming = true
	# пока виден экран загрузки — построить всё для боя (листы, тайлы, значки, звуки): кусками до WARM_BUDGET мс
	# за кадр, чтобы экран жил; в браузере это секунды, но потом в бою ничего не строится (иначе рывки до 0,1 с)
	var t0 := Time.get_ticks_msec()
	while _warm_step(WARM_BUDGET):
		await get_tree().process_frame
	if Dev.has("--fps"):
		print("boot warm: %d ms" % (Time.get_ticks_msec() - t0))
	_boot_warming = false
	_booting = false
	status.text = ""
	if not _intro_ready():
		_start()
		return
	var start := StartScreen.new()            # без щелчка браузер не даст ролику звук
	start.setup(self, func(): open_movie("intro", _start))
	show_screen(start)


func _on_pack_failed(why: String) -> void:
	status.text = "content error: " + why
	if not _booting and session != null and session.conn != null and not session.has_pack and not session.quiet:
		session.close("Could not load the game content from the server (%s) — try again a bit later" % why)
		return
	if _booting:
		_boot_done()
		if assets == null:                    # прежний пакет есть — играем с ним и не пугаем
			status.text = "Could not load the game content: " + why


# Сайт игры: тот, с которого открыта страница ("https://хост") — там и сервер (wss://хост/), и пакет (/content/).
# Страница на чужом сайте (itch.io: игра в iframe с их хостинга) — официальный сервер HOME_SITE.
const HOME_SITE := "https://spellgunners.duckdns.org"
const FOREIGN_HOSTS := ["itch.zone", "itch.io", "hwcdn.net"]


func _site() -> String:
	var host := str(JavaScriptBridge.eval("location.hostname"))
	for h in FOREIGN_HOSTS:
		if host == h or host.ends_with("." + h):
			return HOME_SITE
	return str(JavaScriptBridge.eval("location.origin"))


# «Update to X» в меню: скачать (первое нажатие), поставить (когда скачано) — и выйти: новая версия
# уже запущена (Linux) или ставится установщиком (Windows), он запустит её сам.
func run_update() -> void:
	if updater.state in ["available", "error"]:
		updater.start()
		while updater.state in ["downloading", "verifying"]:
			await updater.changed
	if updater.state == "ready" and updater.install():
		_shutdown_links()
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
	if not c is Dictionary:
		return null
	var m = JSON.parse_string(FileAccess.get_file_as_string(pack.ROOT + "/manifest.json")) \
		if FileAccess.file_exists(pack.ROOT + "/manifest.json") else null
	_cached_version = str(m.get("version", "")) if m is Dictionary else ""
	return Assets.new(pack.files_dir(), c)


func _use_assets(a) -> void:
	if a == null:
		return
	assets = a
	assets.lang = str(Settings.get_value("lang", "code", "en"))
	theme = UI.theme(assets)
	for s in [home, remote]:
		if s != null:
			s.texts = assets
	music.play_menu(assets, pack.files_dir())


# Спрайты и звуки боя — заранее, понемногу (лист раз в WARM_EVERY кадров), пока игрок в меню, лобби или выбирает
# героя: построенные по ходу боя, они давали рывки до 0,2 с. В бою, ролике и справке со сценками — не трогаем.
const WARM_EVERY := 3
const WARM_BUDGET := 25                    # мс за кадр на экране загрузки
var _warm_frame := 0
var _warm_for = null                       # ресурсы, для которых готовим
var _warm_sounds: Array = []
var _warm_icons: Array = []
var _cached_version := ""                  # версия пакета, оставшегося с прошлого раза
var _warm_rush := false                    # готовить на любом экране, не ждать меню


func _process(_dt: float) -> void:
	if _warm_rush and current_screen() != play_screen:   # новый пакет при подключении: готовим сразу, кусками по
		_warm_rush = _warm_step(WARM_BUDGET)              # WARM_BUDGET; в бою — нет (листы всех магов по 0,2 с —
		return                                            # рывки; нужное бою строится по месту)
	if assets == null or current_screen() not in [menu_screen, connect_screen, entry_screen, lobby_screen, room_screen]:
		return
	_warm_frame += 1
	if _warm_frame % WARM_EVERY != 0:
		return
	_warm_step(0)


# Построить заранее ещё что-нибудь для боя: одну вещь (budget_ms = 0) или сколько влезет в budget_ms;
# false — всё готово.
func _warm_step(budget_ms: int) -> bool:
	if assets == null:
		return false
	var t0 := Time.get_ticks_msec()
	while true:
		if not _warm_one():
			return false
		if Time.get_ticks_msec() - t0 >= budget_ms:
			return true
	return true


func _warm_one() -> bool:
	if not is_same(_warm_for, assets):
		_warm_for = assets
		_warm_sounds = Array(DirAccess.get_files_at(pack.files_dir() + "sounds")).filter(
			func(f): return f.get_extension() == "mp3")
		_warm_icons = Array(DirAccess.get_files_at(pack.files_dir() + "icons")).filter(
			func(f): return f.get_extension() == "png")
	# заранее, по штуке за раз: листы спрайтов, тайлы земель, значки, звуки — иначе первая сборка в бою даёт рывок
	if Sheets.of(assets).warm() or FieldBg.warm(assets):
		return true
	if not _warm_icons.is_empty():
		assets.texture("icons/" + _warm_icons.pop_back())
		return true
	if not _warm_sounds.is_empty():
		assets.sound("sounds/" + _warm_sounds.pop_back())
		return true
	return false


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
	return [menu_screen, connecting_screen, connect_screen, settings_screen, help_screen, entry_screen, lobby_screen,
		room_screen, play_screen, recent_screen]


func _is_kept(screen) -> bool:
	return screen in _kept()


# Действия кнопок и клавиш (client/config/navigation.json: buttons, keys, start). Нет действия сейчас — Callable().
func actions() -> Dictionary:
	var feedback := str(assets.content.get("config", {}).get("FEEDBACK_URL", "")) if assets != null else ""
	return {
		"local_1v1": func(): play_local("1v1"),
		"local_2v2": func(): play_local("2v2"),
		"local_replays": func(): open_local_replays(),
		"local_adventure": func(): open_adventure_pick(),
		"online": func(): open_online(),
		"help": func(): open_help(),
		"settings": func(): open_settings(),
		"feedback": (func(): OS.shell_open(feedback)) if feedback != "" else Callable(),
		"replays": func(): open_recent(),
		"tutorial": func(): open_scenario("shooting"),
		"disconnect": func(): disconnect_server(),
	}


func open_online() -> void:
	if OS.get_name() == "Web":                    # браузер — сразу сервер сайта, с которого открыта страница
		var site := _site()                       # https://хост → wss://хост/ (сервер за тем же адресом)
		connect_to(site.replace("https://", "wss://").replace("http://", "ws://") + "/")
		return
	connect_screen.build()
	nav.open_over(connect_screen)


func open_settings() -> void:
	settings_screen.build()
	nav.open_over(settings_screen)


func open_help() -> void:
	help_screen.tab = "about"                 # «Как играть» всегда открывается с первой вкладки
	help_screen.land = ""
	help_screen.sel = 0
	help_screen.build()
	nav.open_over(help_screen)


# Ролик (records/movies/<имя>.rec.gz): музыка меню молчит, у ролика своя; кончился — then (нет — туда, откуда
# открыт).
func open_movie(name: String, then := Callable()) -> void:
	if assets == null:
		status.text = "No content pack yet — connect to a server once"
		return
	var player := ScenePlayer.new()
	music.hush_while(player)                  # ролик ушёл с экрана — как угодно — музыка снова играет
	player.setup(self, name, then if then.is_valid() else nav.back)
	nav.open_over(player)


# Сценка артефакта во весь экран (records/demos/<имя>.rec.gz), по кругу; Esc — туда, откуда открыта.
func open_demo(name: String) -> void:
	if assets == null:
		return
	var player := ScenePlayer.new()
	player.setup(self, name, nav.back)
	player.folder = "demos"
	player.loop = true
	nav.open_over(player)


# Партия: экран поля (play_screen) — сам решает, что показывать по фазе комнаты.
func show_play() -> void:
	nav.show_flow(play_screen)


# Выход из игры: сессию — заглушить (больше ни одного сообщения экранам), свой сервер — остановить.
func quit() -> void:
	_shutdown_links()
	music.stop()
	for i in 3:                           # звук (свой поток) успевает отпустить остановленную дорожку
		await get_tree().process_frame
	get_tree().quit()


# Дерево разбирается (выход, закрытие окна): экраны вне дерева сами не освобождаются — освободить
# (иначе «leaked at exit»).
func _exit_tree() -> void:
	if remote == null:                    # перезапуск с чистым окружением или проверка обновления — экранов нет
		return
	_shutdown_links()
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

# Выход из игры: связи — заглушить (больше ни одного сообщения экранам), свои серверы — остановить.
func _shutdown_links() -> void:
	for s in [home, remote]:
		if s != null:
			s.shutdown()
	LocalServer.stop_all()


# Внешний сервер (сервер для сети или официальный). Свой сервер при этом работает дальше.
func connect_to(url: String) -> void:
	_hosting_lan = false
	_drop_remote()
	session = remote
	remote.open(url)


# «Создать игру для сети»: сервер для сети на этом компьютере (уже работает — тот же) и вход в его лобби.
func host_lan() -> bool:
	var u := LocalServer.start_lan()
	if u == "":
		return false
	_drop_remote()
	_hosting_lan = true
	session = remote
	remote.open(u, Session.LOCAL_WAIT)
	return true


# Мы в лобби сервера для сети на этом компьютере.
func hosting_lan() -> bool:
	return _hosting_lan and session == remote and remote.conn != null


var _hosting_lan := false             # вошли через «Create game for network» (а не в чужую игру на этом компьютере)


# Адрес этого компьютера в локальной сети (для друзей): частный IPv4 настоящего сетевого устройства — мосты
# docker и виртуальных машин (docker0, br-…, virbr0…) пропускаем.
const VIRTUAL_IF := ["lo", "docker", "br-", "virbr", "veth", "vmnet", "vbox", "tun", "tap", "zt", "tailscale"]


func lan_address() -> String:
	var found := ""
	for iface in IP.get_local_interfaces():
		var name := str(iface.get("name", "")).to_lower()
		if VIRTUAL_IF.any(func(p): return name.begins_with(p)):
			continue
		for a in iface.get("addresses", []):
			if a.begins_with("192.168.") or a.begins_with("10.") or \
					(a.begins_with("172.") and int(a.get_slice(".", 1)) in range(16, 32)):
				return a
			if found == "" and a.count(".") == 3 and not a.begins_with("127.") and not a.begins_with("169.254."):
				found = a
	return found if found != "" else "127.0.0.1"


# Своя партия на этом компьютере: свой сервер и сразу комната режима.
func play_local(mode: String) -> void:
	_drop_remote()
	if home == null or (not home.open_local(mode) and not (_start_home() and home.open_local(mode))):
		menu_screen.show_note("Cannot start a local server (no spellgunners-server next to the game)")


# Уйти с сервера в сети (кнопка «Disconnect»): связь закроется — домой (меню).
func disconnect_server() -> void:
	if session == remote:
		remote.close()
	else:
		nav.go_home()


func send(msg: Dictionary) -> void:
	session.send(msg)


func leave_room() -> void:
	session.leave_room()


# Повтор с сервера и обучение: комната без выбора героев — сразу поле.
# «Повторы» из меню (компьютер): список своего сервера — его партии и партии проверок обучения ИИ (ai_runs).
# Свой сервер ещё поднимается (запущен при старте игры) — ждём его лобби, потом просим список.
# Экран открывается сразу (крутилка), Esc — уйти, не дожидаясь: тогда ждать сервер и просить список незачем.
func open_local_replays() -> void:
	_drop_remote()
	if home == null:
		return
	if not home.has_pack:
		if not _start_home():
			menu_screen.show_note("Cannot start a local server (no spellgunners-server next to the game)")
			return
		recent_screen.start("Starting the local server…")
		nav.open_over(recent_screen)
		var ok := [false]
		var mark := func(): ok[0] = true
		home.in_lobby.connect(mark, CONNECT_ONE_SHOT)
		var until := Time.get_ticks_msec() + 20000
		while not ok[0] and Time.get_ticks_msec() < until and home.conn != null and current_screen() == recent_screen:
			await get_tree().process_frame
		if home.in_lobby.is_connected(mark):
			home.in_lobby.disconnect(mark)
		if current_screen() != recent_screen:
			return                            # ушли с экрана — список не нужен
		if not ok[0]:
			recent_screen.show_note("The local server did not start — see logs/local/server.log")
			return
	session.drop_room()                       # своя комната ждала в меню — выйти (список «Повторов» — только в лобби)
	open_recent()


# «Повторы»: экран сразу, с крутилкой; строки — частями по сообщениям recent (сервер читает повторы в фоне).
func open_recent() -> void:
	if current_screen() != recent_screen:
		recent_screen.start()
		nav.open_over(recent_screen)
	else:
		recent_screen.start(recent_screen.status)
	send({"type": "recent"})


func open_replay_room(name: String) -> void:
	if name != "":
		session.open_replay(name)
		show_play()


# «Adventure»: выбор героя, потом уровень на своём сервере (duel/server/adventure_room.py).
func open_adventure_pick() -> void:
	adventure_screen.build()
	nav.open_over(adventure_screen)


func start_adventure(hero: String) -> void:
	_drop_remote()
	if home == null:
		return
	if not home.has_pack:                     # свой сервер ещё поднимается (или не запущен) — дождаться лобби
		if not _start_home():
			adventure_screen.show_note("Cannot start a local server (no spellgunners-server next to the game)")
			return
		adventure_screen.show_note("Starting the local server…")
		var ok := [false]
		var mark := func(): ok[0] = true
		home.in_lobby.connect(mark, CONNECT_ONE_SHOT)
		var until := Time.get_ticks_msec() + 20000
		while not ok[0] and Time.get_ticks_msec() < until and home.conn != null \
				and current_screen() == adventure_screen:
			await get_tree().process_frame
		if home.in_lobby.is_connected(mark):
			home.in_lobby.disconnect(mark)
		if current_screen() != adventure_screen:
			return
		if not ok[0]:
			adventure_screen.show_note("The local server did not start — see logs/local/server.log")
			return
	session.drop_room()                       # своя комната ждала в меню — выйти: уровень — отдельная комната
	session.open_adventure(hero)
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
		elif session != null and session.is_open() and not session.has_pack:
			session.pack_ready()
		return
	if assets == null or _assets_version != pack.version:     # тот же пакет — оставить: спрайты уже построены
		_use_assets(Assets.new(pack.files_dir(), pack.content))
		_assets_version = pack.version
		_warm_rush = not _booting              # загрузка готовит сама; иначе — сразу, на любом экране
	for sc in [entry_screen, lobby_screen, room_screen, play_screen]:   # экраны на новом пакете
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
	recent_screen.refresh()                   # тексты нового пакета
	for sc in [menu_screen, connecting_screen, connect_screen, settings_screen, help_screen, recent_screen, adventure_screen]:
		sc.theme = theme
	apply_settings()
	if _booting:
		_boot_done()
	elif session != null and session.is_open() and not session.has_pack:   # связь вернулась к своему пакету — уже вошли
		session.pack_ready()


# Отказ сервера — строкой на экране, где игрок оказался (умеет show_note: меню, лобби, список повторов),
# иначе — внизу экрана.
func show_error(text: String) -> void:
	var at := current_screen()
	if at != null and at.has_method("show_note"):
		status.text = ""
		at.show_note(text)
	else:
		status.text = text


func _on_need_entry(why: String) -> void:
	nav.show_flow(entry_screen)
	if why != "":
		entry_screen.auth_failed(why)


# Вошли в лобби сервера в сети: домой (лобби). Свой сервер (партия на этом компьютере) лобби не показывает.
func _on_in_lobby(s: Session) -> void:
	if not s.local:
		nav.go_home()


func _on_in_room() -> void:
	# возврат после обрыва: пауза игрока остаётся (и ставится снова — нажатая во время обрыва до сервера не дошла)
	var keep_pause: bool = session.rejoined and play_screen.paused_by_menu
	session.rejoined = false
	play_screen.reset()
	if keep_pause:
		play_screen.paused_by_menu = true
		play_screen.send({"type": "pause", "pause": true})
	lobby_screen.entered_room()
	nav.show_flow(room_screen)


func _on_room_changed(room: Dictionary) -> void:
	play_screen.room = room
	if session.away:                        # своя партия: игрок в меню — комната живёт без экрана
		return
	if str(room.get("phase", "")) == "lobby":
		room_screen.show_room(room)
		if current_screen() != room_screen:
			nav.show_flow(room_screen)
	elif current_screen() in [room_screen, lobby_screen, recent_screen]:
		nav.show_flow(play_screen)          # выбор кончился — поле (настройки из паузы не трогаем)


# Вышли из комнаты: домой — лобби сервера или меню (своя партия: сервер и комната остаются).
func _on_left_room(notice: String) -> void:
	_close_continue()
	play_screen.reset()
	nav.go_home(notice)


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
	_close_continue()
	if play_screen != null:
		play_screen.reset()
	var relink: bool = OS.get_name() == "Web" and session == remote and session.lost
	if session == remote and home != null:    # с внешнего сервера ушли — экраны снова со своим
		_use_link(home)
	nav.go_home(note)
	if relink:                                # браузер: меню нет — связь оборвалась, подключаемся снова
		open_online()


# На сервере ждёт незаконченная партия (место держится после обрыва): продолжить или выйти из неё.
var _continue_box: Control


func _ask_continue(_room_id: int) -> void:
	if _continue_box != null:
		return
	var s := session
	_continue_box = UI.panel(UI.vbox([
		UI.label(assets.text("net.held_game"), 20),
		UI.hbox([
			UI.button(assets.text("net.held_continue"), func(): _close_continue(); s.continue_game(), 20),
			UI.button(assets.text("net.held_leave"), func(): _close_continue(); s.abandon_game(), 20)], 16)], 14))
	_layer.add_child(_continue_box)
	_continue_box.reset_size()
	_continue_box.position = (STAGE - _continue_box.size) / 2


func _close_continue() -> void:
	if _continue_box != null:
		_continue_box.queue_free()
		_continue_box = null


func _on_message(msg: Dictionary) -> void:
	match str(msg.get("type", "")):
		"console":
			if console != null:
				console.on_message(msg)
		"lobby", "lobby_chat", "lobby_chat_log", "challenged", "challenge_over", "declined", "full":
			_remember_lobby(msg)
			if lobby_screen != null:
				lobby_screen.on_message(msg)
		"recent":                                       # часть списка — только пока экран открыт (Esc — не ждём)
			if current_screen() == recent_screen:
				recent_screen.add(msg)
		"replay_error", "scenario_error":               # не молча назад: почему не открылось — там, куда вернули
			var why := str(msg.get("error", msg.get("why", "")))
			var text: String = ERRORS.get(why, "Could not open it (%s)" % why)
			session.room_refused()
			show_error(text)
		"hint":
			play_screen.show_hint(str(msg.get("key", "")), msg.get("args"))
		"goal_done":
			play_screen.show_goal(str(msg.get("goal", "")))
		"static":
			play_screen.on_static(msg)
		"snap":
			play_screen.on_snap(msg)
