# Проигрыватель записей .rec.gz (задача 5.1): gzip → строки JSON, первый кадр сцены — static, дальше разности.
# Сборка состояния — тем же Delta.apply, отрисовка — FieldView. Запись идёт по кругу.
extends Control

const Delta = preload("res://scripts/state/delta.gd")
const FieldView = preload("res://scripts/render/field_view.gd")
const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")

var app
var field: Node2D
var header := {}
var frames := []
var state = null
var stage = -1
var index := 0
var acc := 0.0
var speed := 1.0
var paused := false
var label: Label
var record_name := ""
var on_back := Callable()
var movie := false
var camera_mode := false
var frame_w := 1000.0
var frame_h := 562.0
var frame_box: Control
var movie_ui: Control
var movie_pick: Control
var movie_pick_state := ""
var subs: Array = []
var music: AudioStreamPlayer
var total_before: Array = []      # время начала каждой сцены в ролике


func setup(a, rec: String, back := Callable(), as_movie := false, camera := false, vw := 1000, vh := 562) -> void:
	app = a
	record_name = rec
	on_back = back
	movie = as_movie
	camera_mode = camera
	frame_w = float(vw)
	frame_h = float(vh)


func _ready() -> void:
	field = FieldView.new()
	field.assets = app.assets
	field.pack = app.pack
	field.me = null
	if movie:
		frame_box = Control.new()
		frame_box.position = Vector2(0, 81)
		frame_box.size = Vector2(1000, 562)
		frame_box.clip_contents = true
		add_child(frame_box)
		frame_box.add_child(field)
	else:
		add_child(field)
	var layer := CanvasLayer.new()
	add_child(layer)
	label = UI.label("", 18, UI.ACCENT)
	label.position = Vector2(20, 668)
	label.size = Vector2(960, 0)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	layer.add_child(label)
	_load()
	if movie:
		_movie_setup()
		movie_pick = Control.new()
		movie_pick.position = Vector2(0, 81)
		movie_pick.size = Vector2(1000, 562)
		movie_pick.visible = false
		add_child(movie_pick)
		movie_ui = Control.new()
		movie_ui.size = Vector2(1000, 562)
		movie_ui.position = Vector2(0, 81)
		movie_ui.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(movie_ui)


func _load() -> void:
	var dir := "records/movies/" if movie else "records/demos/"
	var full: String = app.pack.files_dir() + dir + record_name + ".rec.gz"
	var text := _gunzip(full)
	if text == "":
		label.text = "record not found: " + full
		return
	var lines := text.split("\n")
	if lines.size() < 2:
		label.text = "empty record"
		return
	header = JSON.parse_string(lines[0])
	if not header is Dictionary:
		label.text = "bad record header"
		return
	frames.clear()
	if movie:
		total_before.clear()
		var acc_len := 0.0
		for st in header.get("stages", []):
			total_before.append(acc_len)
			acc_len += float(st.get("length", 0))
	for i in range(1, lines.size()):
		if lines[i].strip_edges() == "":
			continue
		var fr = JSON.parse_string(lines[i])
		if fr is Dictionary:
			frames.append(fr)
	_rewind()
	_update_label()


# Распаковать .rec.gz: StreamPeerGZIP, как сжатие содержимого в connection.gd.
func _gunzip(path: String) -> String:
	if not FileAccess.file_exists(path):
		return ""
	var raw := FileAccess.get_file_as_bytes(path)
	if raw.is_empty():
		return ""
	var gz := StreamPeerGZIP.new()
	gz.start_decompression(false, 1 << 20)
	var out := PackedByteArray()
	var off := 0
	while off < raw.size():                  # кормим кусками: запись ролика больше буфера распаковки
		var chunk := raw.slice(off, mini(off + 65536, raw.size()))
		off += chunk.size()
		var err := gz.put_data(chunk)
		if err != OK:
			break
		while gz.get_available_bytes() > 0:
			var part = gz.get_data(gz.get_available_bytes())
			if part[0] != OK:
				break
			out.append_array(part[1])
	while gz.get_available_bytes() > 0:
		var part = gz.get_data(gz.get_available_bytes())
		if part[0] != OK:
			break
		out.append_array(part[1])
	return out.get_string_from_utf8()


func _rewind() -> void:
	index = 0
	acc = 0.0
	state = null
	stage = -1


func _process(delta: float) -> void:
	if frames.is_empty() or paused:
		return
	var fps := float(header.get("fps", 30))
	var step := 1.0 / maxf(1.0, fps)
	acc += delta * speed
	var guard := 0
	while acc >= step and guard < 120:
		acc -= step
		_advance()
		guard += 1
	field.state = state
	field.queue_redraw()
	if movie:
		_update_subs()


func _advance() -> void:
	if index >= frames.size():
		if movie:                         # ролик кончился — назад
			_finish()
			return
		_rewind()
		_advance()
		return
	var fr: Dictionary = frames[index]
	index += 1
	if int(fr.get("s", 0)) != stage:      # новая сцена — состояние с нуля
		stage = int(fr.get("s", 0))
		state = null
		if movie:
			_movie_scene(stage)
	if fr.has("static"):
		state = Delta.apply(null, {"static": fr["static"]})
	if fr.has("snap"):
		state = Delta.apply(state, fr["snap"])
	if (movie or camera_mode) and fr.has("cam"):
		_cam(fr["cam"])
	_update_label()


func _update_label() -> void:
	var title := str(header.get("name", record_name))
	if movie:
		label.text = "[Esc] skip"
	else:
		label.text = "%s   %d/%d   %s   [Space] pause   [Esc] menu" % [title, index, frames.size(),
			"paused" if paused else "%.1fx" % speed]


# Ролик: камера кадра — участок 1000×562, вписанный в кадр 16:9; поле сдвигается и масштабируется.
func _cam(cam) -> void:
	if not cam is Array or cam.size() < 4:
		return
	var x := float(cam[0])
	var y := float(cam[1])
	var w := maxf(1.0, float(cam[2]))
	var h := maxf(1.0, float(cam[3]))
	var s := minf(frame_w / w, frame_h / h)
	field.scale = Vector2(s, s)
	field.position = Vector2(frame_w / 2.0 - (x + w / 2.0) * s, frame_h / 2.0 - (y + h / 2.0) * s)


func _movie_time() -> float:
	if frames.is_empty() or index == 0:
		return 0.0
	var fr: Dictionary = frames[mini(index - 1, frames.size() - 1)]
	var si := clampi(int(fr.get("s", 0)), 0, maxi(0, total_before.size() - 1))
	return float(total_before[si]) + float(fr.get("t", 0))


func _movie_setup() -> void:
	label.visible = true
	var srt := _read_text("movies/%s/subs.%s.srt" % [record_name, app.assets.lang])
	if srt == "":
		srt = _read_text("movies/%s/subs.en.srt" % record_name)
	subs = _parse_srt(srt)
	var music_path := ""
	var manifest: Dictionary = app.pack.manifest.get("files", {})
	for path in manifest:
		if str(path).begins_with("music/background-"):
			music_path = str(path)
			break
	if music_path != "":
		var stream = app.assets.sound(music_path)
		if stream != null:
			if "loop" in stream:
				stream.loop = true
			music = AudioStreamPlayer.new()
			music.stream = stream
			var level := float(Settings.get_value("audio", "music", 5))
			music.volume_db = -80.0 if level <= 0 else linear_to_db(level / 10.0) - 6.0
			add_child(music)
			music.play()


func _read_text(path: String) -> String:
	var raw: PackedByteArray = app.assets.bytes(path)
	return raw.get_string_from_utf8() if raw.size() > 0 else ""


func _parse_srt(text: String) -> Array:
	var out := []
	if text == "":
		return out
	for block in text.replace("\r\n", "\n").split("\n\n"):
		var lines := block.split("\n")
		for i in lines.size():
			if "-->" in lines[i]:
				var parts := lines[i].split("-->")
				var a := _srt_time(parts[0])
				var b := _srt_time(parts[1])
				var txt := ""
				for j in range(i + 1, lines.size()):
					if txt != "":
						txt += "\n"
					txt += lines[j]
				if a >= 0 and b > a:
					out.append([a, b, txt.strip_edges()])
				break
	return out


func _srt_time(t: String) -> float:
	var s := t.strip_edges().replace(",", ".")
	var parts := s.split(":")
	if parts.size() < 3:
		return -1.0
	return float(parts[0]) * 3600.0 + float(parts[1]) * 60.0 + float(parts[2])


func _update_subs() -> void:
	var t := _movie_time()
	var txt := ""
	for line in subs:
		if t >= line[0] and t <= line[1]:
			txt = line[2]
	label.text = ("%s\n" % txt if txt != "" else "") + "[Esc] skip"


# Свои кадры ролика: надпись и экран выбора героя (в записи это поле без героев).
func _movie_pick_tick(fr: Dictionary) -> void:
	return
	if movie_pick == null or not header.get("stages") is Array:
		return
	var si := int(fr.get("s", 0))
	if si >= header["stages"].size():
		return
	var data: Dictionary = header["stages"][si].get("data", {})
	if not data.get("pick") is Dictionary:
		movie_pick.visible = false
		return
	var pick: Dictionary = data["pick"]
	var pool := ["fire", "light", "wind", "frost", "dark", "earth"]
	var t := float(fr.get("t", 0))
	var every := float(pick.get("every", 0.32))
	var locks: Array = pick.get("lock", [2.3, 2.6])
	var sides := {}
	for i in 2:
		var side := "blue" if i == 0 else "red"
		var final := str(pick.get(side, pool[0]))
		var fi: int = pool.find(final) if final in pool else 0
		var lock := float(locks[i]) if i < locks.size() else 2.5
		var step := 1 if side == "blue" else -1
		var left := maxi(0, int((lock - t) / every) + (0 if t >= lock else 1))
		var preview: String = pool[(fi - step * left) % pool.size()]
		sides[side] = {"preview": preview, "hero": final if t >= lock else null,
			"stage": 2 if t >= lock else 0, "owners": []}
	var st := JSON.stringify(sides)
	if st != movie_pick_state:
		movie_pick_state = st
		if movie_pick.get_child_count() == 0:
			var vp := SubViewport.new()
			vp.size = Vector2i(1000, 562)
			vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
			var ps := preload("res://scripts/screens/room_screen.gd").new()
			ps.setup(app)
			vp.add_child(ps)
			var vc := SubViewportContainer.new()
			vc.stretch = true
			vc.size = Vector2(1000, 562)
			vc.add_child(vp)
			movie_pick.add_child(vc)
		var ps2 = movie_pick.get_child(0).get_child(0).get_child(0)
		ps2.room = {"mode": "1v1", "pick": {"pool": pool, "stages": ["lock", "ready"], "sides": sides},
			"seats": {}, "captains": {}}
		ps2.show_room(ps2.room)
	field.visible = false
	movie_pick.visible = true


func _movie_scene(si: int) -> void:
	if movie_ui == null or not header.get("stages") is Array or si >= header["stages"].size():
		return
	for c in movie_ui.get_children():
		c.queue_free()
	movie_ui.visible = false
	var data: Dictionary = header["stages"][si].get("data", {})
	if data.get("title"):
		movie_ui.visible = true
		field.visible = true
		var l := UI.label("Spellgunners", 54, Color8(255, 230, 140))
		l.position = Vector2(0, 180)
		l.size = Vector2(1000, 80)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		movie_ui.add_child(l)
	elif data.get("pick") is Dictionary:
		movie_ui.visible = true
		field.visible = false
		var pick: Dictionary = data["pick"]
		for i in 2:
			var side := "blue" if i == 0 else "red"
			var bg := ColorRect.new()
			bg.color = Color8(40, 52, 80) if side == "blue" else Color8(92, 38, 30)
			bg.position = Vector2(i * 500, 0)
			bg.size = Vector2(500, 562)
			movie_ui.add_child(bg)
			var pl := UI.label(app.assets.text("hero." + str(pick.get(side, ""))), 32, Color8(255, 230, 140))
			pl.position = Vector2(i * 500, 220)
			pl.size = Vector2(500, 60)
			pl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			movie_ui.add_child(pl)
	else:
		field.visible = true


func _finish() -> void:
	if music != null:
		music.stop()
	if on_back.is_valid():
		on_back.call()
	else:
		app.open_menu()


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_SPACE:
			paused = not paused
			_update_label()
		elif e.keycode == KEY_ESCAPE:
			if on_back.is_valid():
				on_back.call()
			else:
				app.open_menu()
		elif e.keycode == KEY_RIGHT:
			_advance()
		elif e.keycode == KEY_LEFT:
			_rewind()
