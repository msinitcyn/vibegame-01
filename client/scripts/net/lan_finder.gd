# Поиск игр в локальной сети (как duel/discovery.py): раз в ASK_EVERY с — широковещательный UDP-вопрос на порт
# DISCOVERY_PORT, серверы для сети отвечают «here» с портом WebSocket. Молчит дольше FRESH — пропадает из списка.
#
#   var f := LanFinder.new(); add_child(f); f.changed.connect(...)
#   f.games   # [{name, url, players, rooms, version}] — по имени
extends Node

const DISCOVERY_PORT := 5556
const ASK_EVERY := 0.5
const FRESH := 10.0
const GAME := "duel"

signal changed

var games: Array = []
var _udp := PacketPeerUDP.new()
var _seen := {}                      # имя:порт -> {..., "at": время ответа}; свой компьютер отвечает дважды
                                     # (127.0.0.1 и адрес в сети) — одна строка
var _asked := -100.0


func _ready() -> void:
	_udp.set_broadcast_enabled(true)
	if _udp.bind(0) != OK:
		set_process(false)


func _exit_tree() -> void:
	_udp.close()


func _process(_dt: float) -> void:
	var t := Time.get_ticks_msec() / 1000.0
	if t - _asked > ASK_EVERY:
		_asked = t
		var q := JSON.stringify({"type": "who", "game": GAME}).to_utf8_buffer()
		for host in ["255.255.255.255", "127.0.0.1"]:     # свой компьютер — и напрямую (широковещание не везде)
			_udp.set_dest_address(host, DISCOVERY_PORT)
			_udp.put_packet(q)
	var dirty := false
	while _udp.get_available_packet_count() > 0:
		var data := _udp.get_packet()
		var ip := _udp.get_packet_ip()
		var msg = JSON.parse_string(data.get_string_from_utf8()) if data.size() <= 1024 else null
		var game := parse_answer(msg, ip)
		if not game.is_empty():
			game["at"] = t
			var key := "%s:%s" % [game["name"], game["url"].get_slice(":", 2)]
			if _seen.has(key) and str(_seen[key]["url"]).contains("127.0.0.1"):
				game["url"] = _seen[key]["url"]           # свой компьютер — по 127.0.0.1 (без сетевого экрана)
			dirty = dirty or not _seen.has(key)
			_seen[key] = game
	for key in _seen.keys():
		if t - float(_seen[key]["at"]) > FRESH:
			_seen.erase(key)
			dirty = true
	if dirty:
		games = _seen.values()
		games.sort_custom(func(a, b): return str(a["name"]) < str(b["name"]))
		changed.emit()


# Ответ сервера -> игра в списке ({} — чужой пакет или сервер без WebSocket: этот клиент к нему не подключится).
static func parse_answer(msg, ip: String) -> Dictionary:
	if not (msg is Dictionary) or msg.get("game") != GAME or msg.get("type") != "here":
		return {}
	var ws = msg.get("ws_port")
	if not (ws is float or ws is int) or int(ws) <= 0 or int(ws) >= 65536 or ip == "":
		return {}
	return {"name": str(msg.get("name", "?")).left(40), "url": "ws://%s:%d/" % [ip, int(ws)],
		"players": int(msg.get("players", 0)) if (msg.get("players") is float or msg.get("players") is int) else 0,
		"version": str(msg.get("version", ""))}
