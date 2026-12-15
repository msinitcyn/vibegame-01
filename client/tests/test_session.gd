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


class Rig:
	var t := 100.0
	var conns: Array = []
	var closed_notes: Array = []
	var session


func _rig() -> Rig:
	var rig := Rig.new()
	var s := Session.new()
	s.clock = func(): return rig.t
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
	s.open("ws://game/")
	rig.conns[0].up()
	rig.conns[0].inbox = [{"type": "seat", "you": "red", "room": 1, "token": "k"}]
	_step(rig)
	rig.conns[0].state = "closed"
	for i in 40:
		_step(rig, 1.0)
		if not rig.closed_notes.is_empty():
			break
	eq(rig.closed_notes.size(), 1, "через RECONNECT_FOR с — сдались")
	s.free()


func test_hotseat_devices_never_clash() -> void:
	var s := Session.new()
	s.set_device("red", "g_")
	eq(s.devices, {"blue": "g2_", "red": "g_"}, "левая раскладка ушла красному — синему правая")
	s.set_device("blue", "pad:0")
	s.set_device("red", "pad:1")
	eq(s.devices, {"blue": "g_", "red": "pad:1"}, "геймпад у одного места — другое на клавиатуре")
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
