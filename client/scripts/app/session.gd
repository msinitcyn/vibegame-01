# Сессия на сервере: соединение, приветствие, вход, место в комнате, переподключение (протокол v2, docs/protocol.md).
# Хранит всё «где я на сервере»; экраны это только читают, а действуют через send() и методы ниже.
# Что делать с экранами, решает приложение (main.gd) по сигналам.
#
#   session.open(url)                 # подключиться (сервер ещё поднимается — wait_for секунд пробуем снова)
#   session.close()                   # уйти с сервера (и остановить свой сервер партии, если он наш)
#   session.send({...})
#   session.leave_room()              # выйти из комнаты (в своей партии — и с сервера)
#
# Порядок: открыто → hello (v1: имя и номер сервера; v2: версия пакета) → need_pack → приложение качает пакет →
# pack_ready() → вход (ключ аккаунта / гость / экран «Как войти?») → лобби → комната → партия.
# Обрыв в комнате — переподключение раз в секунду до RECONNECT_FOR с и возврат на своё место по ключу места.
extends Node

const Connection = preload("res://scripts/net/connection.gd")
const LocalServer = preload("res://scripts/net/local_server.gd")
const Settings = preload("res://scripts/settings.gd")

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
var has_pack := false             # пакет этого сервера на месте (переподключение — не качаем заново)

var seat = null                   # своё место (null — зритель или не в комнате)
var room_id = null
var seat_token := ""              # ключ места: вернуться на него после обрыва
var room := {}                    # последний room_state
var seat_names := {}              # место -> имя («bot» — бот)
var entered := false              # в комнате

# Своя партия на этом компьютере (приватный сервер одной партии, local_server.gd)
var local := false
var local_mode := ""              # "1v1" | "2v2" | "hotseat" — какую комнату создать, войдя в лобби
var hotseat := false              # два места на одном соединении (за одним компьютером)
var devices := {"blue": "g_", "red": "g2_"}   # хотсит: чем играет место — g_ (левая раскладка + мышь),
                                              # g2_ (правая раскладка), pad:N (геймпад N)
var _carry := {}                  # хотсит → игра с ботом: герой синего {hero, locked} — выбрать его и в новой комнате
var _fill_bots := false           # своя 2×2: свободные места займут боты, как только придёт комната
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
	_wait_until = now() + wait_for
	_lost_at = -1.0
	_dial()
	status.emit("Connecting to %s…" % url)


func _dial() -> void:
	conn = make_conn.call()
	conn.open(url)
	_heard_at = now()


# Своя партия: запустить приватный сервер и подключиться к нему; комнату режима создадим, войдя в лобби.
func open_local(mode: String) -> bool:
	var u := LocalServer.start()
	if u == "":
		return false
	local = true
	local_mode = mode
	hotseat = mode == "hotseat"
	open(u, LOCAL_WAIT)
	return true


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
	hotseat = false
	_carry = {}
	status.emit("")
	closed.emit(note)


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
	for msg in conn.poll():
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
	if conn.is_open() and t - _ping_at > PING_EVERY:     # без сообщений SILENCE с сервер считает связь оборванной
		_ping_at = t
		send({"type": "ping", "t": t})
	if _lost_at >= 0 and not conn.is_open():         # переподключаемся: отсчёт и попытки, пока не откроется
		_on_lost()
	elif conn.is_closed() or (conn.is_open() and t - _heard_at > SILENCE):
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
			if not entered:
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
	if msg.get("proto2") != Connection.PROTO2:
		status.emit("The server runs another game version — update the game")
		return
	var ver := str(msg.get("content", ""))
	if has_pack and pack_version == ver:
		pack_ready()                                     # переподключение: пакет уже есть
		return
	pack_version = ver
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
	match local_mode:                         # своя партия: сразу её комната
		"hotseat":
			send({"type": "create", "name": name, "seats": ["blue", "red"]})
		"1v1":
			bot_game()
		"2v2":
			send({"type": "team_game"})
			_fill_bots = true
	local_mode = ""


func bot_game() -> void:
	send({"type": "bot_game", "level": str(Settings.get_value("bot", "level", "normal"))})


# Из комнаты за одним компьютером — в 1×1 с ботом: выйти и сразу попросить игру с ботом. Сервер отдаёт лобби
# всё, что пришло после «leave» (duel/server/room.py: unread), поэтому ждать ответа не нужно.
func switch_to_bot_game() -> void:
	var blue = room.get("pick", {}).get("sides", {}).get("blue", {}) if room.get("pick") is Dictionary else {}
	if blue is Dictionary:                     # свой герой не сбрасывается: новая комната получит его же
		var held = blue.get("hero")
		var hero: String = str(held) if held != null and str(held) != "" else str(blue.get("preview", ""))
		_carry = {"hero": hero, "locked": int(blue.get("stage", 0)) > 0} if hero != "" else {}
	hotseat = false
	_forget_room()
	send({"type": "leave"})
	send({"type": "lobby", "name": player_name() if player_name() != "" else "Player"})
	bot_game()


# Хотсит: место side играет устройством dev ("g_", "g2_", "pad:N"); у двух мест не бывает одного устройства.
func set_device(side: String, dev: String) -> void:
	var other := "red" if side == "blue" else "blue"
	if dev.begins_with("pad:"):
		if str(devices.get(other, "")).begins_with("pad:"):
			devices[other] = "g2_" if side == "blue" else "g_"
	elif str(devices.get(other, "")) == dev:
		devices[other] = "g2_" if dev == "g_" else "g_"
	devices[side] = dev


func leave_room() -> void:
	send({"type": "leave"})
	if local:                                  # своя партия кончилась — и сервер её тоже
		close()
		return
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
	if local:                                  # своя партия: её комнаты нет — и сервер её больше не нужен
		close(notice)
		return
	_forget_room()
	send({"type": "lobby", "name": player_name()})
	left_room.emit(notice)


func _forget_room() -> void:
	entered = false
	seat = null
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
	if hotseat:
		seat = "blue"
	room = msg
	if not _carry.is_empty() and seat == "blue" and msg.get("pick") is Dictionary:
		var c := _carry
		_carry = {}
		send({"type": "draft", "side": "blue", "action": "preview", "hero": c["hero"]})
		if c["locked"]:
			send({"type": "draft", "side": "blue", "action": "advance"})
	if _fill_bots and msg.get("mode") == "2v2" and seat != null:
		_fill_bots = false
		for s in ["blue2", "red", "red2"]:
			if s != seat:
				send({"type": "seat_bot", "seat": s, "on": true})
	room_changed.emit(msg)


func phase() -> String:
	return str(room.get("phase", ""))
