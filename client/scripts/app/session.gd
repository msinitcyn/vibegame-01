# Связь с одним сервером: соединение, приветствие, вход, место в комнате, переподключение (протокол v2,
# docs/protocol.md). Хранит всё «где я на этом сервере»; экраны это только читают, а действуют через send() и методы ниже.
# Что делать с экранами, решает приложение (main.gd) по сигналам. Сервер связь не запускает (net/local_server.gd).
#
# У приложения две связи (openspec server-roles): домашняя (local = true) — со своим сервером на этом компьютере,
# всё время, пока идёт игра: своя партия, повторы, сценки, пакет содержимого; внешняя — с сервером для сети
# или официальным. Домашняя входит гостем без вопросов, а выход из комнаты ведёт в меню (комната на сервере остаётся).
#
#   session.open(url)                 # подключиться (сервер ещё поднимается — wait_for секунд пробуем снова)
#   session.close()                   # уйти с сервера
#   session.send({...})
#   session.leave_room()              # выйти из комнаты (домашняя: в меню, своя комната на сервере остаётся)
#   session.open_local("1v1"|"2v2")   # домашняя: своя комната с заготовкой режима
#
# Порядок: открыто → hello (v1: имя и номер сервера; v2: версия пакета) → need_pack → приложение качает пакет →
# pack_ready() → вход (ключ аккаунта / гость / экран «Как войти?») → лобби → комната → партия.
# Обрыв в комнате — переподключение раз в секунду до RECONNECT_FOR с и возврат на своё место по ключу места.
extends Node

const Connection = preload("res://scripts/net/connection.gd")
const Settings = preload("res://scripts/settings.gd")
const Perf = preload("res://scripts/app/perf.gd")
const Dev = preload("res://scripts/app/dev.gd")

const SILENCE := 3.0              # без сообщений столько секунд — связь оборвалась
const PING_EVERY := 1.0
const LOCAL_WAIT := 20.0          # свой сервер партии поднимается — столько ждём подключения

signal status(text: String)                       # строка внизу экрана («подключаюсь…»); "" — убрать
signal need_pack(base: String, version: String)   # серверу нужен пакет этой версии — скачать и позвать pack_ready
signal need_entry(why: String)                    # первый раз на сервере — экран «Как войти?» (why — ошибка входа)
signal in_lobby                                   # вошли в лобби сервера
signal in_room                                    # вошли в комнату (игроком или зрителем)
signal room_changed(room: Dictionary)             # новое состояние комнаты (room_state)
signal left_room(notice: String)                  # больше не в комнате, снова в лобби
signal closed(note: String)                       # сессия кончилась (сами ушли, обрыв, сервер выгнал)
signal message(msg: Dictionary)                   # остальное: лобби, снимки, подсказки, повторы…
signal held_game(room_id: int)                    # новый вход: на сервере ждёт незаконченная партия — спросить

var pending_login := {}            # имя и пароль, с которыми только что входили (entry_screen.gd)
var conn = null
var url := ""
var server_id := ""               # номер сервера (hello v1) — аккаунты хранятся по нему
var server_name := ""
var pack_version := ""
var pack_base := ""               # откуда качать пакет этого сервера (снова — когда связь опять стала основной)
var server_features: Array = []  # что умеет сервер (hello v2 features): "room_setup" — своя комната
var has_pack := false             # пакет этого сервера на месте (переподключение — не качаем заново)

var seat = null                   # своё место (null — зритель или не в комнате)
var room_id = null
var seat_token := ""              # ключ места: вернуться на него после обрыва
var rejoined := false             # вход в комнату — возврат на своё место после обрыва (main.gd сохраняет паузу)
var lost := false                 # сессия кончилась обрывом после входа (браузер подключается снова)
var room := {}                    # последний room_state
var seat_names := {}              # место -> имя («bot» — бот)
var entered := false              # в комнате
var joined := false               # вошли в лобби сервера (до закрытия связи; app/nav.gd: состояние server)

var my_seats: Array = []          # все места этого соединения (сообщение seats): за одним компьютером — несколько

# Своя партия на этом компьютере (сервер на этом компьютере, local_server.gd): запускается один раз и живёт до
# выхода из игры или подключения к другому серверу; комната на нём — своя комната игрока (room_setup).
var local := false               # домашняя связь (свой сервер); задаётся при создании и не меняется
var quiet := false               # домашняя связь в фоне: ни надписей, ни «не удалось подключиться»
var local_mode := ""              # "1v1" | "2v2" — заготовка своей комнаты, когда войдём в лобби
var away := false                 # своя партия: игрок ушёл в меню, а комната на сервере осталась
var _wait_until := 0.0            # сервер ещё поднимается — до этого времени пробуем подключиться снова
var _heard_at := 0.0
var _ping_at := 0.0
var _lost_at := -1.0              # когда оборвалось (пока пытаемся вернуться)
var _retry_at := 0.0


# Часы и соединение подставляются в тестах (tests/test_session.gd).
var clock := func() -> float: return Time.get_ticks_msec() / 1000.0
var make_conn := func(): return Connection.new()


func now() -> float:
	return clock.call()


# ------------------------------------------------------------------ соединение

func open(address: String, wait_for := 0.0) -> void:
	url = address
	if not quiet:
		status.emit("Connecting to %s…" % address)
	_wait_until = now() + wait_for
	_lost_at = -1.0
	_dial()


func _dial() -> void:
	conn = make_conn.call()
	conn.open(url)
	_heard_at = now()


# Своя партия (домашняя связь). Уже в лобби своего сервера — сразу своя комната (заготовка mode); ещё
# подключаемся — заготовку применит вход в лобби. false — связи нет (приложение запустит свой сервер заново).
func open_local(mode: String) -> bool:
	quiet = false
	if conn != null and has_pack and _lost_at < 0:
		open_own_room(mode)
		return true
	if conn != null and _lost_at < 0 and not conn.is_closed():   # ещё подключаемся (сервер поднимается)
		local_mode = mode                        # enter_lobby откроет комнату
		return true
	return false


# Своя комната на сервере (play) с заготовкой: "1v1" — 1×1, бот на красном;
# "2v2" — 2×2, на свободных местах боты; "" — как есть. Заготовка мест — только для новой комнаты: в старой
# остаётся, как игрок её настроил (бот так и стоит на красном). Режим меняется и в старой.
func open_own_room(mode: String) -> void:
	away = false
	var fresh := not entered
	send({"type": "play"})
	if mode == "1v1":
		send({"type": "room_setup", "mode": "1v1"})
		if fresh:                              # бот на красном
			send({"type": "room_setup", "seat": "red", "who": "bot"})
	elif mode == "2v2":
		send({"type": "room_setup", "mode": "2v2"})
		for s in ["blue2", "red", "red2"]:      # seat_bot ставит бота только на свободное место
			send({"type": "seat_bot", "seat": s, "on": true})
	if not fresh:
		if phase() == "over":                  # партия кончилась, пока были в меню, — сразу реванш (выбор героев)
			send({"type": "ready", "ready": true})
		in_room.emit()


func is_open() -> bool:
	return conn != null


func close(note := "", was_lost := false) -> void:
	lost = was_lost
	if conn != null:
		conn.close()
	conn = null
	joined = false
	_forget_room()
	_lost_at = -1.0
	has_pack = false
	local_mode = ""
	away = false
	status.emit("")
	if quiet:                                  # тихая связь (свой сервер в фоне) закрылась — экраны не трогаем
		quiet = false
		return
	closed.emit(note)


# Консоль /disconnect: оборвать связь, как будто пропала сеть, — дальше обычное переподключение на своё место.
func drop_connection() -> void:
	if conn != null:
		conn.close()


# Выход из игры: молча закрыть всё, без сигналов (экранов уже может не быть).
func shutdown() -> void:
	if conn != null:
		conn.close()
	conn = null
	joined = false
	set_process(false)


func send(msg: Dictionary) -> void:
	if conn != null:
		conn.send(msg)


func _process(_dt: float) -> void:
	if conn == null:
		return
	var t0 := Time.get_ticks_usec()
	var msgs: Array = conn.poll()
	Perf.add("net", Time.get_ticks_usec() - t0)
	for msg in msgs:
		_heard_at = now()
		_on_message(msg)
		if conn == null:                 # сообщение закрыло сессию (bye)
			return
	var t := now()
	if conn.is_open():
		_wait_until = 0.0                # соединились: ожидание запуска сервера больше ни при чём
	if conn.is_closed() and not conn.ever_open() and t < _wait_until:
		if t - _heard_at > 0.5:          # сервер ещё не слушает — новая попытка
			_dial()
		return
	var loading: bool = conn.is_open() and pack_version != "" and not has_pack
	if conn.is_open() and t - _ping_at > PING_EVERY:     # без сообщений SILENCE с сервер считает связь оборванной
		_ping_at = t
		# качаем пакет (в браузере — долго): сервер вне лобби молчит и через 5 с закрывает того, кто не вошёл;
		# «wait» — «ещё выбираю», а тишину сервера, пока качаем, не считаем обрывом
		send({"type": "wait"} if loading else {"type": "ping", "t": t, "stats": Perf.for_server()})
	if _lost_at >= 0 and not conn.is_open():         # переподключаемся: отсчёт и попытки, пока не откроется
		_on_lost()
	elif conn.is_closed() or (conn.is_open() and t - _heard_at > SILENCE and not loading):
		_on_lost()


func _on_lost() -> void:
	var t := now()
	if _lost_at < 0:                                 # только что оборвалось: возвращаться ли
		if not conn.ever_open():                     # так и не соединились
			close(_text("net.fail", "Could not connect: {err}").replace("{err}",
				_text("net.err.refused", "no game is hosted at this address")))
			return
		if not entered or seat_token == "":          # не на месте в партии — возвращаться некуда
			close(_text("net.lost", "Connection lost"), joined)
			return
		_lost_at = t
		_retry_at = t + 1.0
		conn.close()
	var hold := _seat_hold()
	if t - _lost_at > hold:                          # сервер место больше не держит
		close(_text("net.lost", "Connection lost"), true)
		return
	status.emit(_text("net.reconnecting", "Reconnecting… {s} s").replace("{s}", str(int(hold - (t - _lost_at)))))
	if t >= _retry_at:                               # раз в секунду — новая попытка (зависшая тоже заменяется)
		_retry_at = t + 1.0
		_dial()


# Тексты пакета (приложение подставляет assets, когда пакет есть).
var texts = null


# Сколько сервер держит место после обрыва (SEAT_HOLD из пакета): столько же пытаемся вернуться.
func _seat_hold() -> float:
	return float(texts.cfg("SEAT_HOLD")) if texts != null else 0.0


# Место в партии на внешнем сервере — в настройках (в браузере — хранилище сайта): после перезапуска сервер
# по ключу найдёт партию и спросит, продолжать ли. Своя партия (свой сервер) — нет: сервер перезапускается с игрой.
func _remember_seat() -> void:
	if not local and seat_token != "":
		Settings.set_value("seats", server_id, {"room": room_id, "token": seat_token})


func _remembered_token() -> String:
	var r = Settings.get_value("seats", server_id, {})
	return str(r.get("token", "")) if r is Dictionary else ""


func _forget_seat() -> void:
	if not local and _remembered_token() != "":
		Settings.set_value("seats", server_id, {})


# «Продолжить партию?» — «Да»: на своё место по ключу; «Нет»: место освободить, партия закрывается.
func continue_game() -> void:
	var r = Settings.get_value("seats", server_id, {})
	if r is Dictionary and str(r.get("token", "")) != "":
		send({"type": "join", "room": r.get("room"), "role": "player", "token": str(r["token"]), "name": player_name()})


func abandon_game() -> void:
	var token := _remembered_token()
	if token != "":
		send({"type": "seat_abandon", "token": token})
	_forget_seat()


func _text(key: String, fallback: String) -> String:
	return texts.text(key) if texts != null else fallback


# ------------------------------------------------------------------ сообщения

func _on_message(msg: Dictionary) -> void:
	match str(msg.get("type", "")):
		"hello":
			_on_hello(msg)
		"pong":
			if msg.get("t") is float or msg.get("t") is int:
				Perf.pong((now() - float(msg["t"])) * 1000.0)
		"auth":
			if msg.get("ok"):
				if msg.get("token"):
					Settings.set_account(server_id, {"token": msg["token"], "user": msg.get("user", "")})
					Settings.set_value("player", "name", msg.get("user", ""))
					if not pending_login.is_empty():  # вошёл с экрана «Как войти?» — подставить в следующий раз
						Settings.set_value("player", "account", pending_login.get("name", ""))
						Settings.set_value("player", "password", pending_login.get("password", ""))
						pending_login = {}
				if not entered:
					enter_lobby()
			else:
				if msg.get("why") == "expired":
					Settings.set_account(server_id, {})
				_ask_entry(str(msg.get("why", "")))
		"seat":
			seat = msg.get("you")
			room_id = msg.get("room", room_id)
			seat_token = str(msg.get("token", seat_token))
			_remember_seat()
			if not my_seats.has(seat):         # сервер без seats: одно место
				my_seats = [seat]
			if not entered:
				_enter_room()
		"seats":                               # свои места (сервер шлёт списком; у игрока — одно)
			var you = msg.get("you")
			if you is Array and not you.is_empty():
				my_seats = you.duplicate()
				seat = my_seats[0]
				room_id = msg.get("room", room_id)
				var tokens = msg.get("tokens")
				if tokens is Dictionary:
					seat_token = str(tokens.get(seat, seat_token))
				_remember_seat()
				if not entered and not away:
					_enter_room()
		"watch":
			seat = null
			room_id = msg.get("room")
			seat_token = ""
			_enter_room()
		"room_state":
			_on_room_state(msg)
		"room_closed":
			_back_to_lobby(_text("lobby.closed." + str(msg.get("why")), "The game is over"))
		"seat_held":
			held_game.emit(int(msg.get("room", 0)))
		"seat_gone":                                   # партии больше нет; закрыли без нас — сказать почему
			_forget_seat()
			if msg.get("why") != null:
				left_room.emit(_text("lobby.closed." + str(msg.get("why")), "The game is over"))
		"noroom":
			if entered:                                    # место не вернуть — в лобби
				_back_to_lobby(_text("net.err.noroom", "The game is gone"))
		"bye":
			close(_text("net.err.bye", "The server closed the connection"))
		_:
			message.emit(msg)


func _on_hello(msg: Dictionary) -> void:
	if msg.get("proto") != 2:                            # первое hello (форма v1): имя и номер сервера
		server_id = str(msg.get("id", ""))
		server_name = str(msg.get("server", ""))
		return
	server_features = msg.get("features", []) if msg.get("features") is Array else []
	if msg.get("proto2") != Connection.PROTO2:
		status.emit("The server runs another game version — update the game")
		return
	var ver := str(msg.get("content", ""))
	if has_pack and pack_version == ver:
		pack_ready()                                     # переподключение: пакет уже есть
		return
	pack_version = ver
	pack_base = _content_base(msg)
	has_pack = false                                     # качаем (poll держит связь «wait»)
	need_pack.emit(pack_base, ver)


func _content_base(hello: Dictionary) -> String:
	if hello.get("content_url"):
		return str(hello["content_url"])
	# сервер за прокси (сайт, wss://): пакет лежит на том же сайте в /content/ (deploy/site.sh) — браузер со страницы
	# https не возьмёт http, а порт пакета снаружи закрыт
	if url.begins_with("wss://"):
		return "https://%s/content/" % url.trim_prefix("wss://").get_slice("/", 0)
	if OS.has_feature("web"):                            # браузер: сервер — тот же сайт, пакет — с сайта страницы
		return url.replace("ws://", "http://").trim_suffix("/") + "/content/"     # сервер и пакет — один сайт
	var host := url.trim_prefix("ws://").get_slice("/", 0).get_slice(":", 0)
	return "http://%s:%d/" % [host, int(hello.get("content_port", 5561))]


# Пакет на месте: вход. Переподключение в партию — сразу на своё место.
func pack_ready() -> void:
	has_pack = true
	status.emit("")
	var acc := Settings.account(server_id)
	if _lost_at >= 0 and seat_token != "":
		if acc.get("token"):
			send({"type": "resume", "token": acc["token"]})
		send({"type": "join", "room": room_id, "role": "player", "token": seat_token, "name": player_name()})
		rejoined = true
		_lost_at = -1.0
		return
	if acc.get("token"):
		send({"type": "resume", "token": acc["token"]})
		status.emit(_text("entry.entering", "Signing in as {name}…").replace("{name}", str(acc.get("user", ""))))
	elif acc.get("guest") or local:
		enter_lobby()
	else:
		_ask_entry("")


func _ask_entry(why: String) -> void:
	send({"type": "wait"})                    # серверу: человек выбирает, как войти, — не закрывать
	need_entry.emit(why)


# Войти гостем с именем (экран «Как войти?»): запомнить для этого сервера.
func enter_as_guest(name: String) -> void:
	Settings.set_value("player", "name", name)
	Settings.set_account(server_id, {"guest": true})
	enter_lobby()


func player_name() -> String:
	return str(Settings.get_value("player", "name", ""))


func enter_lobby() -> void:
	status.emit("")
	var name := player_name() if player_name() != "" else _text("acc.guest_default", "Guest")
	send({"type": "lobby", "name": name})
	joined = true
	in_lobby.emit()
	if not local and _remembered_token() != "":   # новый вход: ждёт ли на сервере незаконченная партия
		send({"type": "seat_check", "token": _remembered_token()})
	if local_mode != "":                      # своя партия: сразу своя комната
		open_own_room(local_mode)
	local_mode = ""


func bot_game() -> void:
	send({"type": "bot_game", "level": str(Settings.get_value("bot", "level", "normal"))})


func leave_room() -> void:
	if local:                                  # своя партия: в меню; комната (боты, места, герои) остаётся на сервере
		# своя комната (выбор героев, конец партии) остаётся с настройками; бросил партию — следующая «Играть» —
		# новая; повтор и сценка — выйти по-настоящему (иначе сервер считает, что смотрим дальше, и лобби — список
		# повторов — не отвечает)
		if phase() in ["play", "countdown", "replay", "scenario", "solo"]:
			send({"type": "leave"})
			_forget_room()
		away = true
		left_room.emit("")
		return
	send({"type": "leave"})
	_back_to_lobby("")


# Выйти из комнаты на сервере насовсем, без сигналов (своя партия ждала в меню; лобби нужно для «Повторов»).
func drop_room() -> void:
	if entered:
		send({"type": "leave"})
		_forget_room()
	away = false


# Сервер не пустил в комнату (повтор или сценка не открылись): мы и не уходили из лобби. «leave» не шлём —
# в лобби он значит «уйти с сервера»; только забыть ожидаемую комнату и вернуться, откуда пришли.
func room_refused() -> void:
	_forget_room()
	if local:
		away = true
	left_room.emit("")


func open_scenario(name: String) -> void:
	_enter_watch_room()
	send({"type": "scenario_open", "name": name})


func open_adventure(hero: String) -> void:
	_enter_watch_room()
	var msg := {"type": "adventure_open", "hero": hero}
	if Dev.has("--seed"):                    # отладка: тот же уровень (--seed N)
		msg["seed"] = int(Dev.value("--seed", "0"))
	send(msg)


func open_replay(name: String) -> void:
	_enter_watch_room()
	send({"type": "replay_open", "name": name})


func _enter_watch_room() -> void:
	seat = null
	seat_token = ""
	room = {}
	_enter_room()


func _enter_room() -> void:
	entered = true
	in_room.emit()


func _back_to_lobby(notice: String) -> void:
	_forget_seat()                             # из комнаты ушли (сами, закрыли, места нет) — возвращаться некуда
	if local:                                  # своя партия: комнаты нет — в меню; сервер работает дальше
		_forget_room()
		away = true
		left_room.emit(notice)
		return
	_forget_room()
	send({"type": "lobby", "name": player_name()})
	left_room.emit(notice)


func _forget_room() -> void:
	entered = false
	seat = null
	my_seats = []
	seat_token = ""
	room = {}


func _on_room_state(msg: Dictionary) -> void:
	if not entered:
		return
	if msg.get("phase") == "scenario" and msg.get("scenario") is Dictionary:
		seat = msg["scenario"].get("you")
	var seats = msg.get("seats")
	if seats is Dictionary:
		for sid in seats:
			var info = seats[sid]
			if info is Dictionary:
				seat_names[sid] = "bot" if info.get("who") == "bot" else str(info.get("name", ""))
	room = msg
	room_changed.emit(msg)


func phase() -> String:
	return str(room.get("phase", ""))
