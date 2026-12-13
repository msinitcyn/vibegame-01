# Ролик — видеофайл пакета video/<имя>.ogv, снятый pygame-клиентом (tools/movie_video.py): кадр и звук как в
# старой игре. Субтитры (movies/<имя>/subs.<язык>.srt) и подсказка «[Esc] skip» — поверх, на языке игрока.
# Пробел — пауза, Esc — пропустить; кончился — on_back (или меню). Ролик не повторяется.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")

var app
var movie_name := ""
var on_back := Callable()
var player: VideoStreamPlayer
var subs := []
var sub_label: Label
var hint: Label
var _done := false


func setup(a, name: String, back := Callable()) -> void:
	app = a
	movie_name = name
	on_back = back


# Есть ли у ролика видеофайл в пакете (иначе — старый показ записью, replay_screen.gd).
static func available(a, name: String) -> bool:
	return a != null and a.pack != null and FileAccess.file_exists(a.pack.files_dir() + "video/%s.ogv" % name)


func _ready() -> void:
	size = Vector2(1000, 724)
	var bg := ColorRect.new()
	bg.color = Color.BLACK
	bg.size = size
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(bg)
	player = VideoStreamPlayer.new()
	var stream := VideoStreamTheora.new()
	stream.file = app.pack.files_dir() + "video/%s.ogv" % movie_name
	player.stream = stream
	player.size = size
	player.expand = true
	var level := float(Settings.get_value("audio", "music", 5))
	player.volume_db = -80.0 if level <= 0 else linear_to_db(level / 5.0)
	player.finished.connect(_finish)
	add_child(player)
	sub_label = UI.label("", 22, Color.WHITE)
	sub_label.position = Vector2(20, 650)
	sub_label.size = Vector2(960, 60)
	sub_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	sub_label.add_theme_color_override("font_outline_color", Color.BLACK)
	sub_label.add_theme_constant_override("outline_size", 6)
	add_child(sub_label)
	hint = UI.label("[Esc] skip   [Space] pause", 13, Color8(150, 150, 160))
	hint.position = Vector2(700, 8)
	hint.size = Vector2(286, 20)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	add_child(hint)
	var srt := _read_text("movies/%s/subs.%s.srt" % [movie_name, app.assets.lang])
	if srt == "":
		srt = _read_text("movies/%s/subs.en.srt" % movie_name)
	subs = _parse_srt(srt)
	player.play()


func _process(_dt: float) -> void:
	if player == null or not player.is_playing():
		return
	var t := player.stream_position
	var txt := ""
	for line in subs:
		if t >= line[0] and t <= line[1]:
			txt = line[2]
	sub_label.text = txt


func _finish() -> void:
	if _done:
		return
	_done = true
	player.stop()
	if on_back.is_valid():
		on_back.call()
	else:
		app.open_menu()


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_SPACE:
			player.paused = not player.paused
			get_viewport().set_input_as_handled()
		elif e.keycode == KEY_ESCAPE:
			get_viewport().set_input_as_handled()
			_finish()


func _read_text(path: String) -> String:
	var raw: PackedByteArray = app.assets.bytes(path)
	return raw.get_string_from_utf8() if raw.size() > 0 else ""


static func _parse_srt(text: String) -> Array:
	var out := []
	for block in text.replace("\r\n", "\n").split("\n\n"):
		var lines := block.split("\n")
		for i in lines.size():
			if "-->" in lines[i]:
				var parts := lines[i].split("-->")
				var txt := "\n".join(lines.slice(i + 1)).strip_edges()
				var a := _srt_time(parts[0])
				var b := _srt_time(parts[1])
				if a >= 0 and b > a:
					out.append([a, b, txt])
				break
	return out


static func _srt_time(t: String) -> float:
	var p := t.strip_edges().replace(",", ".").split(":")
	return float(p[0]) * 3600.0 + float(p[1]) * 60.0 + float(p[2]) if p.size() >= 3 else -1.0
