# Сборка состояния партии из сообщений протокола v2 — то же, что duel/protocol2/delta.py: apply.
#
#   state = Delta.apply(state, msg)   # msg — static ({"static": {...}}), опорный ({"key": true, "state": {...}})
#                                     # или разность ({"key": false, "top", "untop", "lists", "whole"})
# Прежнее состояние не меняется (буфер сглаживания держит прошлые снимки): меняемые словари копируются.
# Числа из JSON в Godot — float, ключи объектов сравниваются строкой (key_str).
extends RefCounted

const KEY_FIELDS := {
	"fountains": ["team"],
	"stumps": ["x", "y"],
	"supply": ["kind", "team", "x", "y"],
}
const STATIC := ["field", "obstacles", "shops", "fountains", "stumps"]


static func key_fields(kind: String) -> Array:
	return KEY_FIELDS.get(kind, ["id"])


# Ключ объекта строкой: одно поле — его значение, несколько — JSON списка значений.
static func key_str(kind: String, obj: Dictionary) -> String:
	var fields := key_fields(kind)
	if fields.size() == 1:
		return _num_str(obj.get(fields[0]))
	var vals := []
	for f in fields:
		vals.append(obj.get(f))
	return JSON.stringify(vals)


# Числа в ключах: JSON делает из 34 число 34.0, а сервер шлёт 34 — один и тот же ключ.
static func _num_str(v) -> String:
	if (v is float or v is int) and float(v) == floorf(float(v)):
		return str(int(v))
	return str(v)


# Ключ из сообщения (del, order): значение или список значений.
static func raw_key_str(kind: String, k) -> String:
	if key_fields(kind).size() == 1:
		return _num_str(k)
	return JSON.stringify(k)


static func apply(state, msg: Dictionary) -> Dictionary:
	if msg.has("static"):
		var out: Dictionary = {} if state == null else state.duplicate()
		var st: Dictionary = msg["static"]
		for k in st:
			out[k] = st[k]
		return out
	if msg.get("key", false):
		var out := {}
		if state != null:
			for k in STATIC:
				if state.has(k):
					out[k] = state[k]
		var live: Dictionary = msg["state"]
		for k in live:
			out[k] = live[k]
		return out
	var out: Dictionary = {} if state == null else state.duplicate()
	var top: Dictionary = msg.get("top", {})
	for name in top:
		out[name] = top[name]
	for name in msg.get("untop", []):
		out.erase(name)
	var whole: Dictionary = msg.get("whole", {})
	for name in whole:
		out[name] = whole[name]
	var lists: Dictionary = msg.get("lists", {})
	for kind in lists:
		out[kind] = _apply_list(kind, out.get(kind, []) if out.get(kind) != null else [], lists[kind])
	return out


static func _apply_list(kind: String, objs: Array, part: Dictionary) -> Array:
	var gone := {}
	for k in part.get("del", []):
		gone[raw_key_str(kind, k)] = true
	var by_key := {}
	var order := []
	for o in objs:
		var k := key_str(kind, o)
		if gone.has(k):
			continue
		by_key[k] = o
		order.append(k)
	for entry in part.get("set", []):
		var k := key_str(kind, entry)
		var o: Dictionary = by_key[k].duplicate()
		for f in entry:
			if f != "~":
				o[f] = entry[f]
		for f in entry.get("~", []):
			o.erase(f)
		by_key[k] = o
	for o in part.get("add", []):
		var k := key_str(kind, o)
		by_key[k] = o
		order.append(k)
	if part.has("order"):
		order = []
		for k in part["order"]:
			order.append(raw_key_str(kind, k))
	var out := []
	for k in order:
		out.append(by_key[k])
	return out
