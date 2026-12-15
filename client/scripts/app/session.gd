# Сессия на сервере: соединение, приветствие, вход, место в комнате, переподключение (протокол v2, docs/protocol.md).
# Хранит всё «где я на сервере»; экраны это только читают, а действуют через send() и методы ниже.
# Что делать с экранами, решает приложение (main.gd) по сигналам.
#
#   session.open(url)                 # подключиться (сервер ещё поднимается — wait_for секунд пробуем снова)
#   session.close()                   # уйти с сервера (и остановить свой сервер партии, если он наш)
#   session.send({...})
#   session.leave_room()              # выйти из комнаты (своя партия: в меню, комната на сервере остаётся)
#   session.open_local("hotseat"|"2v2")   # своя партия: сервер на этом компьютере (один на всю игру) и своя комната
#
# Порядок: открыто → hello (v1: имя и номер сервера; v2: версия пакета) → need_pack → приложение качает пакет →
# pack_ready() → вход (ключ аккаунта / гость / экран «Как войти?») → лобби → комната → партия.
# Обрыв в комнате — переподключение раз в секунду до RECONNECT_FOR с и возврат на своё место по ключу места.
extends Node

const Connection = preload("res://scripts/net/connection.gd")
const LocalServer = preload("res://scripts/net/local_server.gd")
const Settings = preload("res://scripts/settings.gd")
const Perf = preload("res://scripts/app/perf.gd")

const RECONNECT_FOR := 30.0       # сколько пытаться вернуться в комнату после обрыва, с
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

var conn = null
var url := ""
var server_id := ""               # номер сервера (hello v1) — аккаунты хранятся по нему
var server_name := ""
var pack_version := ""
var server_features: Array = []  # что умеет сервер (hello v2 features): "room_setup" — своя комната
var has_pack := false             # пакет этого сервера на месте (переподключение — не качаем заново)

var seat = null                   # своё место (null — зритель или не в комнате)
var room_id = null
var seat_token := ""              # ключ места: вернуться на него после обрыва
var room := {}                    # последний room_state
var seat_names := {}              # место -> имя («bot» — бот)
var entered := false              # в комнате

var my_seats: Array = []          # все места этого соединения (сообщение seats): за одним компьютером — несколько
var hotseat: bool:                # за одним компьютером: у соединения больше одного места
	get:
		return my_seats.size() > 1

# Своя партия на этом компьютере (сервер на этом компьютере, local_server.gd): запускается один раз и живёт до
# выхода из игры или подключения к другому серверу; комната на нём — своя комната игрока (room_setup).
var local := false
var quiet := false               # свой сервер поднят при запуске (warm_local): ни надписей, ни «не удалось подключиться»
var local_mode := ""              # "1v1" | "2v2" | "hotseat" — заготовка своей комнаты, когда войдём в лобби
var away := false                 # своя партия: игрок ушёл в меню, а комната на сервере осталась
var devices := {"blue": "g_", "red": "g2_"}   # чем играет каждое своё место — g_ (левая раскладка + мышь),
                                              # g2_ (правая раскладка), pad:N (геймпад N)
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


# Своя партия. Сервер своей партии уже работает и мы в его лобби — сразу своя комната (заготовка mode); иначе —
# запустить сервер, подключиться, а заготовку применить, войдя в лобби. Подключены к другому серверу — уйти с него.
func open_local(mode: String) -> bool:
	quiet = false
	if local and conn != null and has_pack and _lost_at < 0:
		open_own_room(mode)
		return true
	if local and conn != null and _lost_at < 0 and not conn.is_closed():   # ещё подключаемся (warm_local)
		local_mode = mode                        # enter_lobby откроет комнату
		return true
	if conn != null:
		close()
	var u := LocalServer.start()
	if u == "":
		return false
	local = true
	local_mode = mode
	open(u, LOCAL_WAIT)
	return true


# Запуск игры на компьютере: свой сервер — сразу, тихо (лобби не показываем, комнату не открываем). Заодно
# свежий пакет содержимого: справка, ролик и обучение берут его, а не старый из кеша. Нет сервера — молча.
func warm_local() -> void:
	if conn != null or OS.has_feature("web"):   # в браузере своего сервера нет
		return
	var u := LocalServer.start()
	if u == "":
		return
	local = true
	quiet = true
	local_mode = ""
	open(u, LOCAL_WAIT)


# Своя комната на сервере (play) с заготовкой: "hotseat" — 1×1, второй игрок за этим компьютером на красном;
# "1v1" — 1×1, бот на красном;
# "2v2" — 2×2, на свободных местах боты; "" — как есть. Заготовка мест — только для новой комнаты: в старой
# остаётся, как игрок её настроил (бот так и стоит на красном). Режим меняется и в старой.
func open_own_room(mode: String) -> void:
	away = false
	var fresh := not entered
	send({"type": "play"})
	if mode == "hotseat" or mode == "1v1":
		send({"type": "room_setup", "mode": "1v1"})
		if fresh:                              # 1v1 — бот на красном, hotseat — второй игрок за компьютером
			send({"type": "room_setup", "seat": "red", "who": "bot" if mode == "1v1" else "local"})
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


func close(note := "") -> void:
	if conn != null:
		conn.close()
	conn = null
	_forget_room()
	_lost_at = -1.0
	has_pack = false
	if local:
		LocalServer.stop()
	local = false
	local_mode = ""
	away = false
	status.emit("")
	if quiet:                                  # тихий свой сервер (warm_local) закрылся — экраны не трогаем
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
	if local:
		LocalServer.stop()
	local = false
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
			close(_text("net.lost", "Connection lost"))
			return
		_lost_at = t
		_retry_at = t + 1.0
		conn.close()
	if t - _lost_at > RECONNECT_FOR:
		close(_text("net.lost", "Connection lost"))
		return
	status.emit(_text("net.reconnecting", "Reconnecting… {s} s").replace("{s}", str(int(RECONNECT_FOR - (t - _lost_at)))))
	if t >= _retry_at:                               # раз в секунду — новая попытка (зависшая тоже заменяется)
		_retry_at = t + 1.0
		_dial()


# Тексты пакета (приложение подставляет assets, когда пакет есть).
var texts = null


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
			if not my_seats.has(seat):         # сервер без seats: одно место
				my_seats = [seat]
			if not entered:
				_enter_room()
		"seats":                               # все свои места (своя комната: второй игрок за компьютером)
			var you = msg.get("you")
			if you is Array and not you.is_empty():
				my_seats = you.duplicate()
				seat = my_seats[0]
				room_id = msg.get("room", room_id)
				var tokens = msg.get("tokens")
				if tokens is Dictionary:
					seat_token = str(tokens.get(seat, seat_token))
				for s in my_seats:              # новое своё место — свободной раскладкой
					if not devices.has(s) or (s != seat and str(devices[s]) == str(devices.get(seat, ""))):
						devices[s] = free_device()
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
	has_pack = false                                     # качаем (poll держит связь «wait»)
	need_pack.emit(_content_base(msg), ver)


func _content_base(hello: Dictionary) -> String:
	if hello.get("content_url"):
		return str(hello["content_url"])
	# сервер за прокси (сайт, wss://): пакет лежит на том же сайте в /content/ (deploy/site.sh) — браузер со страницы
	# https не возьмёт http, а порт пакета снаружи закрыт
	if url.begins_with("wss://"):
		return "https://%s/content/" % url.trim_prefix("wss://").get_slice("/", 0)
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
	in_lobby.emit()
	if local_mode != "":                      # своя партия: сразу своя комната
		open_own_room(local_mode)
	local_mode = ""


func bot_game() -> void:
	send({"type": "bot_game", "level": str(Settings.get_value("bot", "level", "normal"))})


# Своё место side играет устройством dev ("g_", "g2_", "pad:N"); у двух своих мест не бывает одного устройства —
# место, у которого оно было, получает прежнее устройство side.
func set_device(side: String, dev: String) -> void:
	var old := str(devices.get(side, "g_"))
	for other in my_seats:
		if other != side and str(devices.get(other, "")) == dev:
			devices[other] = old
	devices[side] = dev


# Свободное устройство для нового своего места: раскладка, которой ещё не играет ни одно своё место.
func free_device() -> String:
	var used := []
	for s in my_seats:
		used.append(str(devices.get(s, "")))
	for d in ["g2_", "g_"]:
		if not used.has(d):
			return d
	return "g2_"


func leave_room() -> void:
	if local:                                  # своя партия: в меню; комната (боты, места, герои) остаётся на сервере
		if phase() in ["play", "countdown"]:   # бросил партию — уйти из комнаты, следующая «Играть» — новая
			send({"type": "leave"})
			_forget_room()
		away = true
		left_room.emit("")
		return
	send({"type": "leave"})
	_back_to_lobby("")


func open_scenario(name: String) -> void:
	_enter_watch_room()
	send({"type": "scenario_open", "name": name})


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
