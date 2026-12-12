# Проба соединения без окна: партия с ботом, как tools/proto2_client.py.
#   godot --headless --path client --script res://tools/probe.gd -- ws://127.0.0.1:5560/ [секунд] [nozip]
extends SceneTree

const Connection = preload("res://scripts/net/connection.gd")
const Delta = preload("res://scripts/state/delta.gd")

var conn
var state = null
var counts := {}
var seat = null
var phase := ""
var t := 0.0
var seconds := 15.0


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var url: String = args[0] if args.size() > 0 else "ws://127.0.0.1:5560/"
	if args.size() > 1:
		seconds = float(args[1])
	conn = Connection.new()
	conn.use_compression = not ("nozip" in args)
	print("connect ", url, " ", conn.open(url))


func _process(delta: float) -> bool:
	t += delta
	for msg in conn.poll():
		var typ: String = msg.get("type", "?")
		counts[typ] = counts.get(typ, 0) + 1
		match typ:
			"hello":
				if msg.get("proto") == 2:
					print("hello v2: content=", msg.get("content"), " port=", msg.get("content_port"))
					conn.send({"type": "lobby", "name": "godot-probe"})
					conn.send({"type": "bot_game", "level": "normal"})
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
	if phase == "play" and seat != null:
		conn.send({"type": "cmd", "move": [1, 0], "fire": true, "aim": 0.0})
	if conn.is_closed() or t > seconds or (state != null and state.get("winner") != null):
		print("t=%.1f phase=%s seat=%s counts=%s bytes_in=%d zip=%s error=%s" % [t, phase, seat, counts,
			conn.bytes_in, conn.gz != null, conn.error])
		if state != null:
			print("time=", state.get("time"), " players=", state.get("players", []).size(), " obstacles=", state.get("obstacles", []).size()); for o in state.get("obstacles", []): print(o)
		quit(0 if state != null else 1)
	return false
