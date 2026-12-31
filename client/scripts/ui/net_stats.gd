# Панель замеров (/net в консоли) слева сверху: кадры, из чего складывается кадр, связь — своя и соперника.
# Узел живёт всегда: он же отмечает границы кадра для Perf (scripts/app/perf.gd); видна панель — по /net.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Perf = preload("res://scripts/app/perf.gd")

var app
var label: Label
var back: ColorRect
var _shown := {}                      # какой итог секунды сейчас в тексте
var on := false                       # включена /net; видна — только на экране партии (в лобби и меню мешает)


func setup(a) -> void:
	app = a
	visible = false
	z_index = 50
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	back = ColorRect.new()
	back.color = Color(0.06, 0.05, 0.08, 0.8)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(back)
	label = UI.label("", 13, Color(0.9, 0.9, 0.95))
	label.position = Vector2(8, 4)
	label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(label)


func _enter_tree() -> void:
	get_tree().process_frame.connect(Perf.begin)
	RenderingServer.frame_pre_draw.connect(Perf.pre_draw)
	RenderingServer.frame_post_draw.connect(Perf.post_draw)


func _exit_tree() -> void:
	get_tree().process_frame.disconnect(Perf.begin)
	RenderingServer.frame_pre_draw.disconnect(Perf.pre_draw)
	RenderingServer.frame_post_draw.disconnect(Perf.post_draw)


func _process(_dt: float) -> void:
	visible = on and app.play_screen != null and app.current_screen() == app.play_screen
	if not visible:
		return
	position = Vector2(-app.margin + 90, 48)      # правее магазина, под полосой сверху
	if is_same(_shown, Perf.last):
		return
	_shown = Perf.last
	label.text = "\n".join(lines())
	label.reset_size()
	back.size = label.get_combined_minimum_size() + Vector2(16, 8)


func lines() -> PackedStringArray:
	var s: Dictionary = Perf.last
	var out := PackedStringArray()
	if s.is_empty():
		out.append("measuring…")
		return out
	var mean: Dictionary = s["parts"].duplicate()
	mean["code"] = s["code"]
	mean["render"] = s["render"]
	mean["rest"] = maxf(0.0, 1000.0 / s["fps"] - s["code"] - s["render"])
	out.append("FPS %.0f · worst frame %.0f ms · hitches %d" % [s["fps"], s["worst"], s["hitches"]])
	out.append("frame, ms: " + Perf.split(mean))
	out.append("worst, ms: " + Perf.split(s["worst_of"]))
	out.append("ping %.0f ms · snapshots %.0f/s · jitter %.0f ms · gap %.0f ms · burst %d · %.1f KB/s" % [
		maxf(0.0, s["ping"]), s["rate"], s["jitter"], s["gap"], s["burst"], s["kbps"]])
	out.append("behind %.0f ms · starved %.0f%% · draw calls %d · primitives %d" % [
		s["ahead"], s["starved"] * 100.0, s["calls"], s["prims"]])
	var all = app.session.room.get("stats")
	if all is Dictionary:
		for pid in all:                            # соперник: то, что прислал его клиент
			if app.session.my_seats.has(pid) or not all[pid] is Dictionary:
				continue
			var st: Dictionary = all[pid]
			out.append("%s: ping %.0f ms · snapshots %.0f/s · jitter %.0f ms · FPS %.0f · worst frame %.0f ms" % [
				str(app.session.seat_names.get(pid, pid)), float(st.get("ping", 0)), float(st.get("rate", 0)),
				float(st.get("jitter", 0)), float(st.get("fps", 0)), float(st.get("worst", 0))])
	return out
