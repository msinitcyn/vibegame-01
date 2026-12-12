# Первая версия клиента: подключиться, скачать пакет содержимого, сыграть с ботом простыми фигурами.
#   godot --path client -- --server ws://127.0.0.1:5560/
# Экран: сверху полоса 84 пикс. (как у pygame-клиента), под ней поле.
extends Node2D

const Connection = preload("res://scripts/net/connection.gd")
const Delta = preload("res://scripts/state/delta.gd")
const Buffer = preload("res://scripts/state/buffer.gd")
const Pack = preload("res://scripts/content/pack.gd")
const Assets = preload("res://scripts/content/assets.gd")
const FieldView = preload("res://scripts/render/field_view.gd")

const HUD_H := 84
const DEFAULT_SERVER := "ws://127.0.0.1:5560/"
const REACH_FAR := 1e6

var url := DEFAULT_SERVER
var conn
var pack
var assets
var state: Variant = null
var buffer = Buffer.new()
var seat = null
var phase := ""
var status := "connecting…"
var field: Node2D
var started := false
var _ping_at := 0
var view_state: Variant = null
var font: Font = ThemeDB.fallback_font


func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	var i := args.find("--server")
	if i >= 0 and i + 1 < args.size():
		url = args[i + 1]
	field = FieldView.new()
	add_child(field)
	pack = Pack.new()
	add_child(pack)
	pack.progress.connect(func(done, total): status = "content %d / %d" % [done, total])
	pack.core_ready.connect(_on_pack_ready)
	pack.failed.connect(func(why): status = "content error: " + why)
	conn = Connection.new()
	conn.open(url)
	var shot := args.find("--shot")             # --shot файл.png секунд: снимок экрана и выход (проверки)
	if shot >= 0 and shot + 2 < args.size():
		var path: String = args[shot + 1]
		get_tree().create_timer(float(args[shot + 2])).timeout.connect(func():
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png(path)
			get_tree().quit())


func _process(dt: float) -> void:
	for msg in conn.poll():
		_on_message(msg)
	if conn.is_closed():
		status = "disconnected: " + conn.error
	view_state = buffer.view(dt)
	field.state = view_state
	field.me = seat
	field.queue_redraw()
	queue_redraw()


func _physics_process(_dt: float) -> void:
	var now := Time.get_ticks_msec()
	if now - _ping_at > 1000:                 # без сообщений 3 с сервер считает связь оборванной
		_ping_at = now
		conn.send({"type": "ping", "t": now / 1000.0})
	if phase == "play" and seat != null:
		conn.send(_command())


func _on_message(msg: Dictionary) -> void:
	match msg.get("type"):
		"hello":
			if msg.get("proto") != 2:
				return
			if msg.get("proto2") != Connection.PROTO2:
				status = "server speaks another protocol version — update the game"
				return
			pack.start(_content_base(msg), msg.get("content", ""))
		"seat":
			seat = msg.get("you")
		"room_state":
			phase = msg.get("phase", "")
			if phase == "lobby" and seat != null:
				conn.send({"type": "ready", "ready": true})
		"static":
			state = Delta.apply(state, {"static": msg["static"]})
		"snap":
			state = Delta.apply(state, msg)
			buffer.push(state)


func _content_base(hello: Dictionary) -> String:
	if hello.get("content_url"):
		return hello["content_url"]
	var host := url.trim_prefix("wss://").trim_prefix("ws://").get_slice("/", 0).get_slice(":", 0)
	return "http://%s:%d/" % [host, int(hello.get("content_port", 5561))]


func _on_pack_ready() -> void:
	assets = Assets.new(pack.files_dir(), pack.content)
	status = ""
	if not started:
		started = true
		conn.send({"type": "lobby", "name": "godot"})
		conn.send({"type": "bot_game", "level": "normal"})


func _me() -> Dictionary:
	if view_state == null:
		return {}
	for p in view_state.get("players", []):
		if p["id"] == seat:
			return p
	return {}


func _command() -> Dictionary:
	var dx := int(Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT)) \
		- int(Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT))
	var dy := int(Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN)) \
		- int(Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP))
	var cmd := {"type": "cmd", "move": [dx, dy],
		"fire": Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT),
		"melee": Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT),
		"burn": Input.is_physical_key_pressed(KEY_Q)}
	for k in 4:
		if Input.is_physical_key_pressed(KEY_1 + k):
			cmd["slot"] = k
	var me := _me()
	if not me.is_empty():
		var to := field.get_local_mouse_position() - Vector2(me["x"], me["y"])
		cmd["aim"] = to.angle()
		cmd["reach"] = to.length()
	return cmd


func _draw() -> void:
	draw_rect(Rect2(0, 0, 1000, HUD_H), Color(0.08, 0.08, 0.1))
	if status != "":
		draw_string(font, Vector2(20, 40), status, HORIZONTAL_ALIGNMENT_LEFT, -1, 20)
		return
	var me := _me()
	if view_state == null or me.is_empty():
		draw_string(font, Vector2(20, 40), "waiting for the match… (%s)" % phase, HORIZONTAL_ALIGNMENT_LEFT, -1, 20)
		return
	var line := "%s   HP %d/%d   mana %d   ammo %d   gold %d   wave %d   %d s" % [
		me.get("hero", ""), me.get("hp", 0), me.get("max_hp", 0), me.get("mana", 0), me.get("ammo", 0),
		me.get("money", me.get("gold", 0)), view_state.get("wave", 0), int(view_state.get("time", 0.0))]
	draw_string(font, Vector2(20, 34), line, HORIZONTAL_ALIGNMENT_LEFT, -1, 18)
	if view_state.get("winner") != null:
		draw_string(font, Vector2(20, 66), "winner: %s" % view_state.get("winner"), HORIZONTAL_ALIGNMENT_LEFT, -1, 18)
