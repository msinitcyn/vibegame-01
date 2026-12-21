# Соединение с сервером по WebSocket (протокол v2, docs/protocol.md).
#
#   var c = Connection.new()
#   c.open("ws://127.0.0.1:5560/")
#   каждый кадр: for msg in c.poll(): ...      c.send({"type": "cmd", ...})
#
# В кадрах WebSocket — поток байт: JSON-строки через "\n". После {"type": "compress"} сервер шлёт маркер
# {"type": "z"}, и дальше поток сжат zlib (один контекст, Z_SYNC_FLUSH после каждого сообщения) —
# распаковывает StreamPeerGZIP. use_compression = false — без сжатия (маркер не придёт).
extends RefCounted

const PROTO := 2
const PROTO2 := 2                       # основная версия v2 — как duel/protocol2/schema.py: PROTO2

var ws := WebSocketPeer.new()
var use_compression := true
var buf := PackedByteArray()
var gz: StreamPeerGZIP = null
var bytes_in := 0                       # байт по проводу (сжатых) — для статистики
var error := ""                          # почему закрыто (пусто — работает или не открывалось)
var _was_open := false


func open(url: String) -> int:
	ws.inbound_buffer_size = 1 << 22
	ws.outbound_buffer_size = 1 << 20
	buf = PackedByteArray()
	gz = null
	_was_open = false
	return ws.connect_to_url(url)


func is_open() -> bool:
	return ws.get_ready_state() == WebSocketPeer.STATE_OPEN


func ever_open() -> bool:
	return _was_open


func is_closed() -> bool:
	return ws.get_ready_state() == WebSocketPeer.STATE_CLOSED


func close() -> void:
	ws.close()


func send(msg: Dictionary) -> void:
	if is_open():
		ws.send((JSON.stringify(msg) + "\n").to_utf8_buffer())


# Принять пришедшее; вернуть список сообщений (словари). Первым делом после открытия — приветствие v2.
func poll() -> Array:
	ws.poll()
	var out := []
	var st := ws.get_ready_state()
	if st == WebSocketPeer.STATE_OPEN and not _was_open:
		_was_open = true
		send({"type": "hello", "proto": PROTO, "proto2": PROTO2, "client": "godot"})
		if use_compression:
			send({"type": "compress"})
	if st == WebSocketPeer.STATE_CLOSED:
		if error == "":
			error = "closed %d %s" % [ws.get_close_code(), ws.get_close_reason()]
		return out
	while ws.get_available_packet_count() > 0:
		var p := ws.get_packet()
		bytes_in += p.size()
		if gz != null:
			_inflate(p)
		else:
			buf.append_array(p)
		_take_lines(out)
	return out


func _inflate(data: PackedByteArray) -> void:
	gz.put_data(data)
	while true:
		var n := gz.get_available_bytes()
		if n <= 0:
			break
		var got: Array = gz.get_partial_data(n)
		if got[0] != OK:
			error = "compressed stream is corrupted"
			ws.close()
			return
		buf.append_array(got[1])


func _take_lines(out: Array) -> void:
	while true:
		var i := buf.find(10)
		if i < 0:
			return
		var line := buf.slice(0, i).get_string_from_utf8()
		buf = buf.slice(i + 1)
		if line.strip_edges() == "":
			continue
		var msg = JSON.parse_string(line)
		if typeof(msg) != TYPE_DICTIONARY:
			continue
		if msg.get("type") == "z" and use_compression and gz == null:
			gz = StreamPeerGZIP.new()
			gz.start_decompression(true)          # deflate с заголовком zlib — как zlib.compressobj на сервере
			var rest := buf
			buf = PackedByteArray()
			if rest.size() > 0:
				_inflate(rest)
			continue
		out.append(msg)
