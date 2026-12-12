# Самопроверка клиента (задача 7.1): godot --headless --path . -s tests/selftest.gd -- ws://…
# Подключается по протоколу v2, ждёт пакет в приветствии, открывает обучение стрельбе, стреляет по
# ближайшей мишени и ждёт goal_done. Код 0 — всё работает, 1 — с причиной в stderr.
extends SceneTree

const Connection = preload("res://scripts/net/connection.gd")
const Delta = preload("res://scripts/state/delta.gd")

var conn
var state = null
var got_hello := false
var sent_open := false
var fired := 0
var started := 0
var done := false


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var url := "ws://127.0.0.1:5560/"
	for i in args.size():
		if args[i] == "--selftest" and i + 1 < args.size():
			url = args[i + 1]
		elif args[i] == "ws://" or args[i].begins_with("ws://") or args[i].begins_with("wss://"):
			url = args[i]
	conn = Connection.new()
	var err: int = conn.open(url)
	if err != OK:
		_fail("не удалось начать подключение к %s (код %d)" % [url, err])
		return
	started = Time.get_ticks_msec()
	while Time.get_ticks_msec() - started < 20000 and not done:
		_step()
		OS.delay_msec(5)
	if not done:
		_fail("сервер не открыл обучение за 20 с")


func _step() -> void:
	if done:
		return
	for msg in conn.poll():
		var kind: String = str(msg.get("type", ""))
		if kind == "hello":
			if msg.get("content") and not got_hello:
				got_hello = true
				conn.send({"type": "scenario_open", "name": "shooting"})
				sent_open = true
		elif kind == "static":
			state = Delta.apply(null, {"static": msg.get("static", {})})
		elif kind == "snap":
			state = Delta.apply(state, msg)
		elif kind == "goal_done":
			_ok()
			return
		elif kind == "scenario_error":
			_fail("обучение не открылось: " + str(msg.get("why", "")))
			return
	if conn.is_closed():
		_fail("соединение закрыто: " + (conn.error if conn.error != "" else "без причины"))
		return
	if sent_open and state != null and state.get("players"):
		_shoot()


func _shoot() -> void:
	var me = null
	for p in state.get("players", []):
		if str(p.get("id")) == "blue":
			me = p
	var mobs: Array = state.get("mobs", [])
	if me == null or mobs.is_empty():
		return
	var target = null
	var best := INF
	for m in mobs:
		var d: float = Vector2(m["x"], m["y"]).distance_squared_to(Vector2(me["x"], me["y"]))
		if d < best:
			best = d
			target = m
	if target == null:
		return
	conn.send({"type": "cmd", "aim": atan2(target["y"] - me["y"], target["x"] - me["x"]), "fire": true})
	fired += 1


func _ok() -> void:
	done = true
	print("selftest: пакет получен, обучение стрельбе пройдено (выстрелов: %d)" % fired)
	print("selftest: ок")
	quit(0)


func _fail(why: String) -> void:
	done = true
	printerr("selftest: " + why)
	quit(1)
