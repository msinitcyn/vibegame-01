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
const Controls = preload("res://scripts/input/controls.gd")
const Hud = preload("res://scripts/ui/hud.gd")
const Sfx = preload("res://scripts/audio/sfx.gd")

const HUD_H := 84
const DEFAULT_SERVER := "ws://127.0.0.1:5560/"
const REACH_FAR := 1e6

var url := DEFAULT_SERVER
var mode := "1v1"                     # --mode 2v2: комната на четверых, на свободные места — боты
var bots_seated := false
var quit_on_end := false                # --quit-on-end: выйти, когда партия кончилась (проверки)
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
var controls = Controls.new()
var hud: Node2D
var sfx
var _ping_at := 0
var view_state: Variant = null
var font: Font = ThemeDB.fallback_font


func _ready() -> void:
	var args := OS.get_cmdline_user_args()
	var i := args.find("--server")
	if i >= 0 and i + 1 < args.size():
		url = args[i + 1]
	quit_on_end = "--quit-on-end" in args
	var m := args.find("--mode")
	if m >= 0 and m + 1 < args.size():
		mode = args[m + 1]
	Controls.setup()
	field = FieldView.new()
	add_child(field)
	hud = Hud.new()
	add_child(hud)
	sfx = Sfx.new()
	add_child(sfx)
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
	if quit_on_end and state != null and state.get("winner") != null:
		print("итог: winner=%s time=%.0f" % [state.get("winner"), state.get("time", 0.0)])
		get_tree().quit()
	field.state = view_state
	if view_state != null:
		var k: float = float(view_state.get("field", [1000, 640])[0]) / 1000.0
		field.scale = Vector2.ONE / k
		field.position = Vector2(0, HUD_H - HUD_H / k)
	field.me = seat
	field.queue_redraw()
	hud.state = view_state
	hud.me = seat
	hud.armed = controls.armed
	hud.visible = status == "" and view_state != null
	hud.queue_redraw()
	if assets != null:
		sfx.loops(view_state)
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
			var seats = msg.get("seats")
			if seats is Dictionary:
				for sid in seats:
					var info = seats[sid]
					if info is Dictionary:
						hud.names[sid] = "bot" if info.get("who") == "bot" else info.get("name", sid)
			if phase == "lobby" and seat != null:
				if mode == "2v2" and not bots_seated:
					bots_seated = true
					for s in ["blue2", "red", "red2"]:
						if s != seat:
							conn.send({"type": "seat_bot", "seat": s, "on": true})
				conn.send({"type": "ready", "ready": true})
		"static":
			state = Delta.apply(state, {"static": msg["static"]})
		"snap":
			state = Delta.apply(state, msg)
			buffer.push(state)
			if assets != null:
				sfx.events(msg.get("events", []))


func _content_base(hello: Dictionary) -> String:
	if hello.get("content_url"):
		return hello["content_url"]
	var host := url.trim_prefix("wss://").trim_prefix("ws://").get_slice("/", 0).get_slice(":", 0)
	return "http://%s:%d/" % [host, int(hello.get("content_port", 5561))]


func _on_pack_ready() -> void:
	assets = Assets.new(pack.files_dir(), pack.content)
	controls.items_info = pack.content.get("items", {})
	hud.assets = assets
	sfx.setup(assets)
	status = ""
	if not started:
		started = true
		conn.send({"type": "lobby", "name": "godot"})
		if mode == "2v2":
			conn.send({"type": "team_game"})
		else:
			conn.send({"type": "bot_game", "level": "normal"})


func _me() -> Dictionary:
	if view_state == null:
		return {}
	for p in view_state.get("players", []):
		if p["id"] == seat:
			return p
	return {}


func _command() -> Dictionary:
	return controls.command(_me(), field.get_local_mouse_position())


func _unhandled_input(event: InputEvent) -> void:
	if phase == "play":
		controls.handle(event, _me())


func _draw() -> void:
	draw_rect(Rect2(0, 0, 1000, HUD_H), Color(0.08, 0.08, 0.1))
	if status != "":
		draw_string(font, Vector2(20, 40), status, HORIZONTAL_ALIGNMENT_LEFT, -1, 20)
		return
	if view_state == null or _me().is_empty():
		draw_string(font, Vector2(20, 40), "waiting for the match… (%s)" % phase, HORIZONTAL_ALIGNMENT_LEFT, -1, 20)
		return
