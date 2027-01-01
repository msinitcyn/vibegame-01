# Сессия (scripts/app/session.gd) без сети: подставное соединение и часы.
# Обрыв до соединения — «не удалось подключиться»; обрыв в партии — переподключение раз в секунду и возврат
# на своё место по ключу; хотсит — устройства мест не совпадают; своя партия кончилась — сессия закрыта.
extends "res://tests/test_case.gd"

const Session = preload("res://scripts/app/session.gd")


class FakeConn:
	var state := "connecting"      # connecting | open | closed
	var was_open := false
	var inbox: Array = []
	var sent: Array = []
	func open(_url): return OK
	func is_open() -> bool: return state == "open"
	func ever_open() -> bool: return was_open
	func is_closed() -> bool: return state == "closed"
	func close() -> void: state = "closed"
	func send(m) -> void: sent.append(m)
	func poll() -> Array:
		var out := inbox
		inbox = []
		return out
	func up() -> void:
		state = "open"
		was_open = true


class FakeTexts:                   # пакет: тексты — ключи, конфиг — срок удержания места
	const HOLD := 30.0
	func text(key: String) -> String: return key
	func cfg(key: String): return HOLD if key == "SEAT_HOLD" else null


class Rig:
	var t := 100.0
	var conns: Array = []
	var closed_notes: Array = []
	var session


func _rig() -> Rig:
	var rig := Rig.new()
	var s := Session.new()
	s.clock = func(): return rig.t
	s.local = true                  # места не запоминать в настройках (их проверяет test_held_game)
	s.make_conn = func():
		var c := FakeConn.new()
		rig.conns.append(c)
		return c
	s.closed.connect(func(note): rig.closed_notes.append(note))
	rig.session = s
	return rig


func _step(rig: Rig, dt := 0.1) -> void:
	rig.t += dt
	rig.session._process(dt)


func test_never_connected() -> void:
	var rig := _rig()
	rig.session.open("ws://nowhere/")
	rig.conns[0].state = "closed"
	_step(rig)
	eq(rig.closed_notes.size(), 1, "сессия закрыта")
	check(str(rig.closed_notes[0]).begins_with("Could not connect"), "причина — не подключились: %s" % str(rig.closed_notes))
	rig.session.free()


func test_reconnect_to_seat() -> void:
	var rig := _rig()
	var s = rig.session
	s.texts = FakeTexts.new()
	s.open("ws://game/")
	rig.conns[0].up()
	s.has_pack = true
	s.pack_version = "v1"
	rig.conns[0].inbox = [{"type": "seat", "you": "blue", "room": 7, "token": "seat-key"}]
	_step(rig)
	check(s.entered, "вошли в комнату")
	rig.conns[0].state = "closed"                  # обрыв посреди партии
	_step(rig)
	eq(rig.closed_notes.size(), 0, "не закрылись — пытаемся вернуться")
	eq(rig.conns.size(), 1, "новая попытка — не сразу")
	_step(rig, 1.0)
	eq(rig.conns.size(), 2, "через секунду — новое соединение")
	rig.conns[1].state = "connecting"              # попытка повисла
	_step(rig, 1.0)
	eq(rig.conns.size(), 3, "повисшая попытка заменяется новой")
	rig.conns[2].up()
	rig.conns[2].inbox = [{"type": "hello", "proto": 2, "proto2": preload("res://scripts/net/connection.gd").PROTO2, "content": "v1"}]
	_step(rig)
	var join = null
	for m in rig.conns[2].sent:
		if m.get("type") == "join":
			join = m
	check(join != null and join.get("token") == "seat-key" and join.get("room") == 7, "вернулись на своё место: %s" % str(rig.conns[2].sent))
	eq(rig.closed_notes.size(), 0, "сессия жива")
	s.free()


func test_reconnect_gives_up() -> void:
	var rig := _rig()
	var s = rig.session
	s.texts = FakeTexts.new()
	s.open("ws://game/")
	rig.conns[0].up()
	rig.conns[0].inbox = [{"type": "seat", "you": "red", "room": 1, "token": "k"}]
	_step(rig)
	rig.conns[0].state = "closed"
	for i in 40:
		_step(rig, 1.0)
		if not rig.closed_notes.is_empty():
			break
	eq(rig.closed_notes.size(), 1, "через SEAT_HOLD с — сдались")
	s.free()


func _sent_types(c) -> Array:
	var out := []
	for m in c.sent:
		var t := str(m.get("type"))
		if t == "room_setup":
			t += ":" + str(m.get("mode", "")) + str(m.get("seat", "")) + str(m.get("who", ""))
		out.append(t)
	return out


# Своя комната (openspec one-room-per-player): заготовки меню — play и room_setup, без bot_game/team_game/create;
# в уже настроенной комнате места не трогаются.
func test_own_room_presets() -> void:
	var rig := _rig()
	var s = rig.session
	s.open("ws://local/")
	rig.conns[0].up()
	s.open_own_room("1v1")
	eq(_sent_types(rig.conns[0]), ["play", "room_setup:1v1", "room_setup:redbot"], "1×1: бот на красном")
	rig.conns[0].inbox = [{"type": "seat", "you": "blue", "room": 3, "token": "k"}]
	_step(rig)
	check(s.entered, "вошли")
	rig.conns[0].sent.clear()
	var shown := [0]
	s.in_room.connect(func(): shown[0] += 1)
	s.open_own_room("2v2")
	eq(_sent_types(rig.conns[0]), ["play", "room_setup:2v2", "seat_bot", "seat_bot", "seat_bot"],
		"2×2 в той же комнате: режим и боты на свободные места")
	eq(shown[0], 1, "выбор героев той же комнаты — сразу")
	s.free()


# Своя партия: «в меню» из выбора героев — комната остаётся (leave не уходит), сервер не закрывается.
func test_local_menu_keeps_room() -> void:
	var rig := _rig()
	var s = rig.session
	s.open("ws://local/")
	rig.conns[0].up()
	s.local = true
	rig.conns[0].inbox = [{"type": "seat", "you": "blue", "room": 3, "token": "k"},
		{"type": "room_state", "room": 3, "phase": "lobby"}]
	_step(rig)
	rig.conns[0].sent.clear()
	s.leave_room()
	check(s.away and s.entered, "в меню, комната своя")
	eq(_sent_types(rig.conns[0]), [], "серверу ничего: комната остаётся")
	eq(rig.closed_notes.size(), 0, "сессия жива")
	s.free()


# Пакет содержимого: у сервера за прокси (wss:// — сайт) — с того же сайта, https://домен/content/ (deploy/site.sh);
# у сервера в сети (ws://) — по порту пакета из hello; адрес из hello — главнее.
func test_content_base_for_site_and_lan() -> void:
	var s := Session.new()
	s.url = "wss://spellgunners.example/"
	eq(s._content_base({"content_port": 5561}), "https://spellgunners.example/content/", "сайт")
	s.url = "ws://192.168.1.5:5560/"
	eq(s._content_base({"content_port": 5561}), "http://192.168.1.5:5561/", "сеть")
	eq(s._content_base({"content_url": "https://cdn.example/p/"}), "https://cdn.example/p/", "адрес из hello")
	s.free()


# Сервер другой версии протокола v2 (до своей комнаты — PROTO2 1) — «обновите игру», пакет не качаем.
func test_old_server_asks_to_update() -> void:
	var s := Session.new()
	var said := []
	var wanted := []
	s.status.connect(func(t): said.append(t))
	s.need_pack.connect(func(b, v): wanted.append(v))
	s._on_hello({"type": "hello", "proto": 2, "proto2": 1, "content": "v1", "features": ["chat"]})
	check(not said.is_empty() and str(said[-1]).contains("update"), "просит обновить: %s" % str(said))
	eq(wanted.size(), 0, "пакет не качаем")
	s._on_hello({"type": "hello", "proto": 2, "proto2": preload("res://scripts/net/connection.gd").PROTO2,
		"content": "v1", "features": ["room_setup"]})
	check(s.server_features.has("room_setup"), "новый сервер: своя комната есть")
	s.free()


# Новый запуск: место из настроек — серверу seat_check; «ждёт» — спросить; «Нет» — seat_abandon и забыть.
func test_held_game() -> void:
	var rig := _rig()
	var s = rig.session
	s.local = false
	s.server_id = "test-held"
	s.open("ws://game/")
	rig.conns[0].up()
	rig.conns[0].inbox = [{"type": "seat", "you": "blue", "room": 3, "token": "old-key"}]
	_step(rig)
	eq(s._remembered_token(), "old-key", "место запомнено")
	var asked := []
	s.held_game.connect(func(rid): asked.append(rid))
	s.enter_lobby()
	check(rig.conns[0].sent.any(func(m): return m.get("type") == "seat_check" and m.get("token") == "old-key"),
		"при входе — проверка места: %s" % str(rig.conns[0].sent))
	rig.conns[0].inbox = [{"type": "seat_held", "room": 3}]
	_step(rig)
	eq(asked, [3], "сервер держит место — спросили")
	s.abandon_game()
	check(rig.conns[0].sent.any(func(m): return m.get("type") == "seat_abandon" and m.get("token") == "old-key"),
		"«Нет» — отказ от места")
	eq(s._remembered_token(), "", "место забыто")
	s.free()
