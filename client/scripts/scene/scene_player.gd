# Проигрыватель сцен: ролики (records/movies/<имя>.rec.gz). Кадры — настоящая игра: сценарий ролика
# (assets/movies/<имя>/movie.json) прогоняет движок (duel/scene.py, tools/record_scene.py), клиент только
# показывает. Здесь — всё, что сцена добавляет поверх поля, по данным сцены из заголовка записи:
#   "title": zoom | slide  — надпись, сквозь буквы которой идёт бой (title_mask.gd)
#   "pick"                 — экран выбора героя, по которому листаются герои (настоящий room_screen.gd)
#   "shop"                 — панель магазина партии (ui/shop.gd), наведение ведёт сценарий
#   "press"                — «нажатие» кнопки жжения земли посреди кадра
# и общее: камера кадра, тряска, монеты за добивание (как в партии — field_view по событиям bounty), звуки по событиям и циклы, музыка (у надписи —
# нарастает), переходы между сценами (fade, dissolve, flash, wipe, cut), субтитры, «[Esc] skip».
# Пробел — пауза, Esc — пропустить. Ролик идёт один раз и уходит в on_back.
extends Control

const FieldView = preload("res://scripts/render/field_view.gd")
const Sfx = preload("res://scripts/audio/sfx.gd")
const TitleMask = preload("res://scripts/scene/title_mask.gd")
const RoomScreen = preload("res://scripts/screens/room_screen.gd")
const Delta = preload("res://scripts/state/delta.gd")
const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const Fx = preload("res://scripts/render/fx.gd")
const Shop = preload("res://scripts/ui/shop.gd")
const Hud = preload("res://scripts/ui/hud.gd")
const Controls = preload("res://scripts/input/controls.gd")

const MOVIE_FRAME := Rect2(0, 81, 1000, 562)   # ролик: кадр 16:9 (на окне шире сцены — больше: _movie_frame)
const TRANSITION := 0.5                  # переход между сценами, с
const MUSIC_FROM := 0.12                 # надпись «zoom»: громкость музыки в начале полёта
const PICK_CROP := Vector2(0, 666)       # экран выбора по высоте: с переключателями сверху, без подсказок снизу
const HUD_H := 42                        # бой надписи — как экран партии (play_screen.gd): полоса сверху и всё поле
const WORLD_TOP := 84                    # поле у сервера начинается с y = 84
const FIELD_SIZE := Vector2(1200, 640)

var app
var record_name := ""
var on_back := Callable()
var frame := MOVIE_FRAME                 # где кадр на экране проигрывателя
var embedded := false                    # сценка в окошке (справка): без полос, субтитров, подсказок и клавиш
var loop := false                        # сценка: кончилась — с начала
var folder := "movies"                   # records/<folder>/<имя>.rec.gz: movies — ролики, demos — сценки

var header := {}
var frames := []
var index := 0
var acc := 0.0
var paused := false
var state = null
var stage := -1
var stage_t := 0.0                       # время внутри сцены (из кадра)
var _done := false

var frame_box: Control                   # кадр: поле, надпись, выбор, наложения
var field: FieldView
var title: TitleMask
var hud: Hud                             # полоса партии над полем — в бою надписи (сцена с "battle")
var pick_box: Control
var pick: Control
var over: Control                        # наложения кадра: нажатие
var shop: Shop                           # панель магазина — как в партии
var prev_box: Control                    # прошлая сцена — для dissolve и wipe (обрезка при wipe)
var prev_tex: TextureRect
var veil: ColorRect                      # затемнение (fade) и вспышка (flash)
var subs_label: Label
var subs_bar: ColorRect                  # чёрная полоса под субтитрами внизу экрана
var hint: Label
var back: ColorRect
var sfx: Sfx
var music: AudioStreamPlayer
var subs := []


func setup(a, rec: String, back := Callable()) -> void:
	app = a
	record_name = rec
	on_back = back


# Сценка артефакта в окошке size (справка): по кругу, звуки — да, музыка и клавиши — нет.
func setup_demo(a, kind: String, size_: Vector2) -> void:
	app = a
	record_name = kind
	folder = "demos"
	embedded = true
	loop = true
	frame = Rect2(Vector2.ZERO, size_)


# Кадр ролика — всё окно (окно шире сцены — проигрыватель раздвигается на app.margin с каждой стороны), без
# полос при любых пропорциях окна. Ничего не растягивается: камера вписывает свой участок поля с сохранением
# пропорций (_cam), а по лишней оси видно больше поля; выбор героя раздвигает свои половины (room_screen.gd).
func _movie_frame() -> Rect2:
	return Rect2(0, 0, 1000.0 + 2.0 * app.margin, 724.0)


# Окно сменило размер (вступительный ролик начинается, пока окно ещё не развернулось во весь экран) —
# кадр и всё, что от него зависит, заново (main.gd зовёт relayout у показанного экрана).
func relayout() -> void:
	if embedded or frame_box == null:
		return
	var f := _movie_frame()
	if f == frame:
		return
	frame = f
	position = Vector2(-app.margin, 0)
	size = Vector2(1000 + 2 * app.margin, 724)
	back.size = size
	frame_box.position = frame.position
	frame_box.size = frame.size
	title.resize(frame.size)
	if hud.visible:
		_fit_battle()
	for c in [pick_box, over, prev_box, prev_tex, veil]:
		c.size = frame.size
	shop.bounds = Rect2(4, 4, frame.size.x - 8, frame.size.y - 8)
	_place_subs()
	hint.position = Vector2(size.x - 300, 8)
	if pick != null:
		_fit_pick()


const SUBS_BAR_H := 64.0

# Субтитры — белым по чёрной полосе внизу экрана (полоса поверх нижнего края кадра, во всю ширину).
func _place_subs() -> void:
	if subs_bar == null:
		return
	subs_bar.position = Vector2(0, size.y - SUBS_BAR_H)
	subs_bar.size = Vector2(size.x, SUBS_BAR_H)
	subs_label.position = Vector2(20, size.y - SUBS_BAR_H)
	subs_label.size = Vector2(size.x - 40, SUBS_BAR_H)


func _fit_pick() -> void:
	var k := minf(frame.size.x / 1000.0, frame.size.y / (PICK_CROP.y - PICK_CROP.x))
	pick.scale = Vector2(k, k)
	pick.position = Vector2((frame.size.x - 1000.0 * k) / 2.0, -PICK_CROP.x * k)
	pick.side_extra = maxf(0.0, (frame.size.x / k - 1000.0) / 2.0)   # половины — до краёв кадра


func _ready() -> void:
	if not embedded:
		frame = _movie_frame()
		position = Vector2(-app.margin, 0)
	size = Vector2(1000 + 2 * app.margin, 724) if not embedded else frame.size
	back = ColorRect.new()
	back.color = Color.BLACK
	back.size = size
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(back)
	frame_box = Control.new()
	frame_box.position = frame.position
	frame_box.size = frame.size
	frame_box.clip_contents = true
	frame_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(frame_box)
	field = FieldView.new()
	field.assets = app.assets
	frame_box.add_child(field)
	hud = Hud.new()
	hud.assets = app.assets
	hud.visible = false
	frame_box.add_child(hud)
	title = TitleMask.new()
	title.setup(app, frame.size)
	title.visible = false
	frame_box.add_child(title)
	pick_box = Control.new()
	pick_box.size = frame.size
	pick_box.visible = false
	pick_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frame_box.add_child(pick_box)
	over = Control.new()
	over.size = frame.size
	over.mouse_filter = Control.MOUSE_FILTER_IGNORE
	over.draw.connect(_draw_over)
	frame_box.add_child(over)
	shop = Shop.new()
	shop.setup(app.assets)
	shop.scripted = true
	shop.bounds = Rect2(4, 4, frame.size.x - 8, frame.size.y - 8)
	shop.visible = false
	frame_box.add_child(shop)
	prev_box = Control.new()
	prev_box.size = frame.size
	prev_box.clip_contents = true
	prev_box.visible = false
	prev_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frame_box.add_child(prev_box)
	prev_tex = TextureRect.new()
	prev_tex.size = frame.size
	prev_tex.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	prev_tex.stretch_mode = TextureRect.STRETCH_SCALE
	prev_tex.mouse_filter = Control.MOUSE_FILTER_IGNORE
	prev_box.add_child(prev_tex)
	veil = ColorRect.new()
	veil.size = frame.size
	veil.color = Color(0, 0, 0, 0)
	veil.mouse_filter = Control.MOUSE_FILTER_IGNORE
	frame_box.add_child(veil)
	if embedded:
		set_process_unhandled_input(false)
		sfx = Sfx.new()
		add_child(sfx)
		sfx.setup(app.assets)
		sfx.level = Settings.sfx_level()
		_load()
		return
	subs_bar = ColorRect.new()
	subs_bar.color = Color.BLACK
	subs_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	subs_bar.visible = false                         # до загрузки субтитров
	add_child(subs_bar)
	subs_label = UI.label("", 30, Color.WHITE)
	subs_label.add_theme_color_override("font_outline_color", Color.WHITE)
	subs_label.add_theme_constant_override("outline_size", 3)        # толще букв без жирного шрифта
	subs_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	subs_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	add_child(subs_label)
	_place_subs()
	hint = UI.label("[Esc] skip   [Space] pause", 13, Color8(150, 150, 160))
	hint.position = Vector2(size.x - 300, 8)
	hint.size = Vector2(286, 20)
	hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	add_child(hint)
	hint.visible = not preload("res://scripts/app/dev.gd").has("--clean")     # запись ролика в файл — без подсказки
	create_tween().tween_property(hint, "modulate:a", 0.0, 1.0).set_delay(4.0)   # кадр во всё окно — не мешать
	sfx = Sfx.new()
	add_child(sfx)
	sfx.setup(app.assets)
	sfx.level = Settings.sfx_level()
	_load()
	_start_music()
	var srt := _read_text("movies/%s/subs.%s.srt" % [record_name, app.assets.lang])
	if srt == "":
		srt = _read_text("movies/%s/subs.en.srt" % record_name)
	subs = _parse_srt(srt)


# ------------------------------------------------------------------ запись

func _load() -> void:
	var text := _gunzip(app.pack.files_dir() + "records/%s/%s.rec.gz" % [folder, record_name])
	var lines := text.split("\n")
	var h = JSON.parse_string(lines[0]) if lines.size() > 1 else null
	if not h is Dictionary:
		_finish.call_deferred()
		return
	header = h
	for i in range(1, lines.size()):
		var fr = JSON.parse_string(lines[i]) if lines[i].strip_edges() != "" else null
		if fr is Dictionary:
			frames.append(fr)


static func _gunzip(path: String) -> String:
	if not FileAccess.file_exists(path):
		return ""
	var raw := FileAccess.get_file_as_bytes(path)
	var gz := StreamPeerGZIP.new()
	gz.start_decompression(false, 1 << 20)
	var out := PackedByteArray()
	var off := 0
	while off < raw.size():
		var chunk := raw.slice(off, mini(off + 65536, raw.size()))
		off += chunk.size()
		if gz.put_data(chunk) != OK:
			break
		while gz.get_available_bytes() > 0:
			var part = gz.get_data(gz.get_available_bytes())
			if part[0] != OK:
				break
			out.append_array(part[1])
	return out.get_string_from_utf8()


func _stage_data(si: int) -> Dictionary:
	var stages: Array = header.get("stages", [])
	return stages[si].get("data", {}) if si >= 0 and si < stages.size() else {}


func _stage_len(si: int) -> float:
	var stages: Array = header.get("stages", [])
	return float(stages[si].get("length", 4.0)) if si >= 0 and si < stages.size() else 4.0


func _transition(si: int) -> String:
	var kind := str(_stage_data(si).get("transition", header.get("transition", "fade")))
	return kind if kind in ["fade", "dissolve", "flash", "wipe", "cut"] else "fade"


# ------------------------------------------------------------------ ход

func _process(delta: float) -> void:
	if frames.is_empty() or paused or _done:
		return
	acc += delta
	var step := 1.0 / maxf(1.0, float(header.get("fps", 30)))
	var guard := 0
	while acc >= step and guard < 10:
		acc -= step
		_advance(step)
		guard += 1
	if _done:                            # ролик кончился в этом кадре — экран уже закрыт, не рисовать и не звучать
		return
	_show()


func _advance(step: float) -> void:
	if index >= frames.size():
		if loop:                         # сценка — с начала
			index = 0
			stage = -1
			state = null
		else:
			_finish()
			return
	var fr: Dictionary = frames[index]
	index += 1
	var si := int(fr.get("s", 0))
	if si != stage:
		_enter_stage(si)
	stage_t = float(fr.get("t", 0))
	if fr.has("static"):
		state = Delta.apply(null, {"static": fr["static"]})
	if fr.has("snap"):
		state = Delta.apply(state, fr["snap"])
	var evs: Array = fr.get("events", []) if fr.get("events") is Array else []
	if _audible():
		sfx.events(evs)
	field.on_events(evs)                 # монеты за добивание — как в партии
	field.tick(step)
	if fr.has("cam"):
		_cam(fr["cam"])
	var shake = fr.get("shake")
	field.position += Vector2(shake[0], shake[1]) if shake is Array and shake.size() >= 2 else Vector2.ZERO


func _enter_stage(si: int) -> void:
	if stage >= 0 and _transition(si) in ["dissolve", "wipe"]:   # кадр прошлой сцены — для перехода
		var img := get_viewport().get_texture().get_image()
		var r := Rect2i(get_viewport().get_final_transform() * frame_box.get_global_rect())
		r = r.intersection(Rect2i(Vector2i.ZERO, img.get_size())) if img != null else r
		if img != null and r.has_area():
			prev_tex.texture = ImageTexture.create_from_image(img.get_region(r))
	stage = si
	state = null
	field.coins.clear()
	var data := _stage_data(si)
	title.visible = data.get("title") != null and str(data.get("title")) != ""
	if title.visible:
		title.start(data, _stage_len(si))
	pick_box.visible = data.get("pick") is Dictionary
	field.visible = not pick_box.visible
	hud.visible = _battle()
	hud.names = {}
	field.margin = 0.0
	if hud.visible:                        # бой надписи: весь кадр партии — полоса сверху и всё поле
		_fit_battle()
	elif data.get("view") is Array:        # сценка: участок поля из сценария (в кадрах камеры нет)
		_cam(data["view"])


func _audible() -> bool:
	var data := _stage_data(stage)
	if str(data.get("title", "")) == "zoom":           # пока надпись летит — бой не слышен
		return stage_t >= float(data.get("zoom_time", _stage_len(stage) * 0.8))
	return true


func _battle() -> bool:
	return _stage_data(stage).get("battle") is Dictionary


# Бой надписи — как экран партии (play_screen._fit): полоса и поле под ней вписаны в кадр над полосой
# субтитров (иначе она закрыла бы низ поля), по бокам земли продолжаются в поля кадра.
func _fit_battle() -> void:
	var content := FIELD_SIZE + Vector2(0, HUD_H)
	var room := frame.size
	if not embedded and not subs.is_empty():
		room.y -= SUBS_BAR_H
	var s := minf(room.x / content.x, room.y / content.y)
	var at := (room - content * s) / 2.0
	hud.scale = Vector2(s, s)
	hud.position = at
	hud.W = content.x
	hud.extend = maxf(0.0, at.x / s)
	field.scale = Vector2(s, s)
	field.position = at + Vector2(0, (HUD_H - WORLD_TOP) * s)
	field.margin = at.x / s


# Камера: участок поля [x, y, w, h] вписан в кадр (в бою надписи — весь кадр партии, камера не нужна).
func _cam(cam) -> void:
	if not cam is Array or cam.size() < 4:
		return
	if hud != null and hud.visible:
		_fit_battle()
		return
	var w := maxf(1.0, float(cam[2]))
	var h := maxf(1.0, float(cam[3]))
	var s := minf(frame.size.x / w, frame.size.y / h)
	field.scale = Vector2(s, s)
	field.position = frame.size / 2.0 - (Vector2(cam[0], cam[1]) + Vector2(w, h) / 2.0) * s


func _show() -> void:
	field.state = state
	field.queue_redraw()
	if hud.visible:
		hud.state = state
		if state is Dictionary and hud.names.is_empty():     # вместо «blue»/«red» — имена героев
			for p in state.get("players", []):
				var h = state.get("heroes", {}).get(str(p["id"]), p.get("hero"))
				if h != null:
					hud.names[str(p["id"])] = app.assets.text("hero." + str(h))
		hud.queue_redraw()
	if _audible():
		sfx.loops(state)
	else:
		sfx.loops(null)
	var data := _stage_data(stage)
	if title.visible:
		title.update_at(stage_t)
	if pick_box.visible:
		_pick_tick(data.get("pick", {}))
	over.queue_redraw()
	_shop_tick()
	if not embedded:
		_transitions()
	if music != null:
		var gain := 1.0
		if str(data.get("title", "")) == "zoom":
			var k := minf(1.0, stage_t / maxf(0.01, float(data.get("zoom_time", 4.3))))
			gain = MUSIC_FROM + (1 - MUSIC_FROM) * pow(k, 1.6)
		music.volume_db = Settings.music_db(gain)
	if embedded:
		return
	var t := _movie_time()
	var txt := ""
	for line in subs:
		if t >= line[0] and t < line[1]:
			txt = line[2]
	subs_label.text = txt
	subs_bar.visible = not subs.is_empty()          # полоса — весь ролик, и между субтитрами тоже


func _movie_time() -> float:
	var t := stage_t
	for i in range(0, maxi(0, stage)):
		t += _stage_len(i)
	return t


# Переходы (duel/movie.py: darkness, render): fade — затемнение в начале и конце, flash — белая вспышка,
# dissolve — прошлая сцена тает, wipe — новая наезжает слева направо.
func _transitions() -> void:
	var local := stage_t
	var left := _stage_len(stage) - local
	var half := TRANSITION / 2.0
	var last: bool = stage == header.get("stages", []).size() - 1
	var enter := "fade" if stage == 0 else _transition(stage)
	var leave := "fade" if last else _transition(stage + 1)
	var dark := 0.0
	var span_in := TRANSITION if stage == 0 else half
	var span_out := TRANSITION if last else half
	if enter == "fade" and local < span_in:
		dark = maxf(dark, 1 - local / span_in)
	if leave == "fade" and left < span_out:
		dark = maxf(dark, 1 - left / span_out)
	veil.color = Color(0, 0, 0, clampf(dark, 0, 1))
	prev_box.visible = false
	var k := local / TRANSITION
	if stage <= 0 or k >= 1:
		return
	match enter:
		"flash":
			if dark <= 0:
				veil.color = Color(1, 1, 1, pow(1 - k, 1.5))
		"dissolve":
			prev_box.visible = prev_tex.texture != null
			prev_box.position = Vector2.ZERO
			prev_box.size = frame.size
			prev_tex.position = Vector2.ZERO
			prev_box.modulate = Color(1, 1, 1, 1 - _ease(k))
		"wipe":
			var edge := frame.size.x * _ease(k)
			prev_box.visible = prev_tex.texture != null
			prev_box.modulate = Color.WHITE
			prev_box.position = Vector2(edge, 0)
			prev_box.size = Vector2(frame.size.x - edge, frame.size.y)
			prev_tex.position = Vector2(-edge, 0)


static func _ease(k: float) -> float:
	return k * k * (3 - 2 * k)


# ------------------------------------------------------------------ экран выбора

func _pick_tick(p) -> void:
	if not p is Dictionary:
		return
	var pool: Array = header.get("pick_pool", ["fire", "light", "wind", "frost", "dark", "earth"])
	var every := float(p.get("every", 0.32))
	var locks: Array = p.get("lock", [2.3, 2.6])
	var sides := {}
	for i in 2:
		var side := "blue" if i == 0 else "red"
		var step := 1 if side == "blue" else -1
		var final := str(p.get(side, "fire" if side == "blue" else "frost"))
		var fi := maxi(0, pool.find(final))
		var lock := float(locks[i]) if i < locks.size() else 2.5
		var steps_left := maxi(0, int((lock - stage_t) / every) + (0 if stage_t >= lock else 1))
		var locked := stage_t >= lock
		sides[side] = {"preview": pool[posmod(fi - step * steps_left, pool.size())],
			"hero": final if locked else null, "stage": 1 if locked else 0, "bot": false}
	var room := {"mode": "1v1", "phase": "lobby", "pick": {"pool": pool, "stages": ["lock", "ready"], "sides": sides},
		"seats": {"blue": {"who": "human", "name": "Player"}, "red": {"who": "bot", "bot_level": "hard"}},
		"captains": {}, "movie": true}
	if pick == null:
		pick = RoomScreen.new()
		pick.read_only = true                # только показ: ни меню, ни кнопок, ни клавиш
		pick.setup(app)
		pick.mouse_filter = Control.MOUSE_FILTER_IGNORE
		pick_box.add_child(pick)
		_fit_pick()
	pick.show_room(room)                     # меняет только то, что изменилось


# ------------------------------------------------------------------ наложения: магазин, нажатие

func _draw_over() -> void:
	var press = _stage_data(stage).get("press")
	for one in (press if press is Array else [press]):     # одно нажатие или список
		if one is Dictionary and one.has("key"):
			_draw_key(one)
		else:
			_draw_press(one)


# Нажатая клавиша действия ("key": "right", "fire", …) — колпачок с надписью клавиши игрока (его раскладка,
# controls.gd); вдавлена, пока держат ("time"), потом тает. У нижнего края кадра (или "x"/"y").
func _draw_key(press: Dictionary) -> void:
	# "at"/"time" — во времени сцены, как "t" сценария; кадр — во времени показа: замедленная ("speed") — растянуть
	var slow := maxf(0.05, float(_stage_data(stage).get("speed", 1.0)))
	var t := stage_t - float(press.get("at", 0)) / slow
	var hold := float(press.get("time", 0.5)) / slow
	var fade := 0.25
	if t < 0 or t >= hold + fade:
		return
	var a := 1.0 if t < hold else 1.0 - (t - hold) / fade
	var keys: Array = Controls.load_bindings().get(str(press["key"]), [])
	var label := str(press["key"]).to_upper()
	var mouse := keys.filter(func(k): return k is String)    # на мыши — показать кнопку мыши
	if not mouse.is_empty():
		label = {"left": "LMB", "right": "RMB", "middle": "MMB"}.get(mouse[0], label)
	elif not keys.is_empty():
		label = OS.get_keycode_string(int(keys[0]))
	var s := roundf(frame.size.y * float(press.get("size", 0.13)))
	var w := maxf(s, s * 0.32 * label.length() + s * 0.4)
	var center := Vector2(frame.size.x * float(press.get("x", 0.5)), frame.size.y * float(press.get("y", 0.82)))
	var down := t < hold
	var lift := 0.0 if down else s * 0.08
	var rect := Rect2(center - Vector2(w / 2, s / 2) - Vector2(0, lift), Vector2(w, s))
	over.draw_rect(Rect2(rect.position + Vector2(0, s * 0.1 + lift), rect.size), Color(0, 0, 0, 0.5 * a))   # бок колпачка
	over.draw_rect(rect, Color(Color8(70, 75, 95) if down else Color8(38, 40, 52), 0.92 * a))
	over.draw_rect(rect, Color(Color8(255, 220, 120) if down else Color8(150, 160, 190), a), false, maxf(2, s / 16))
	var fs := int(s * (0.55 if label.length() <= 2 else 0.4))
	var f := ThemeDB.fallback_font
	var tw := f.get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var at := Vector2(rect.position.x + (w - tw) / 2, rect.position.y + s / 2 + fs * 0.36)
	over.draw_string_outline(f, at, label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 3, Color(0, 0, 0, a))
	over.draw_string(f, at, label, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(1, 1, 1, a))


# Магазин сцены — та же панель, что в партии (ui/shop.gd): видна, пока маг стоит на магазине "kind";
# «мышь» ведёт сценарий: "hover": [с какой секунды, артефакт]; "side" — у какого угла кадра панель.
func _shop_tick() -> void:
	var cfg = _stage_data(stage).get("shop")
	if cfg is String:
		cfg = {"kind": cfg}
	if not cfg is Dictionary or state == null:
		shop.visible = false
		return
	var who := {}
	for p in state.get("players", []):
		if p.get("in_shop") and str(p.get("shop")) == str(cfg.get("kind")):
			who = p
	shop.side = str(cfg.get("side", ""))
	var hv = cfg.get("hover")
	shop.scripted_hover = str(hv[1]) if hv is Array and hv.size() >= 2 and stage_t >= float(hv[0]) else ""
	shop.refresh(state, who, "scene")


# «Нажатие» кнопки жжения земли: крупный значок посреди кадра — вдавливается и тает (duel/scene.py draw_press).
func _draw_press(press) -> void:
	if not press is Dictionary:
		return
	var t := stage_t - float(press.get("at", 0))
	var life := float(press.get("time", 1.0))
	if t < 0 or t >= life:
		return
	var k := t / life
	var size := roundf(frame.size.y * float(press.get("size", 0.28)) * (1 - 0.18 * sin(minf(1.0, k * 3) * PI)))
	var hot := k > 0.25
	var a := (170.0 - 170.0 * maxf(0.0, k - 0.5) / 0.5) / 255.0
	var center := Vector2(frame.size.x * float(press.get("x", 0.5)), frame.size.y * float(press.get("y", 0.5)))
	var rect := Rect2(center - Vector2(size, size) / 2, Vector2(size, size))
	var bg := Color8(150, 50, 12) if hot else Color8(22, 24, 34)
	var edge := Color8(255, 220, 120) if hot else Color8(90, 140, 255)
	over.draw_rect(rect, Color(bg, a))
	over.draw_rect(rect, Color(edge, a), false, maxf(2, size / 22))
	var c := rect.position + Vector2(size / 2, size / 2 + size * 0.03)
	var r := size * 0.36
	var flame := [c + Vector2(0, -r - size * 0.06), c + Vector2(r * 0.75, 0), c + Vector2(r * 0.45, r * 0.7),
		c + Vector2(0, r * 0.85), c + Vector2(-r * 0.45, r * 0.7), c + Vector2(-r * 0.75, 0)]
	var inner := []
	for p in flame:
		inner.append(p * 0.55 + Vector2(c.x, c.y + r * 0.4) * 0.45)
	over.draw_colored_polygon(PackedVector2Array(flame), Color(Color8(255, 120, 30), a))
	over.draw_colored_polygon(PackedVector2Array(inner), Color(Color8(255, 220, 90), a))


# ------------------------------------------------------------------ звук, конец, ввод

# Музыка ролика — один трек (movie.json «music»: имя файла в assets/music). Он в core-части пакета
# (duel/content_pack.py core_music), поэтому есть уже при первом запуске. Запись ролика в файл (--clean) — без
# музыки: её кладут потом (tools/promo_mix.py).
func _start_music() -> void:
	var track := str(header.get("music", ""))
	if track == "" or preload("res://scripts/app/dev.gd").has("--clean"):
		return
	var stream = app.assets.sound("music/" + track)
	if stream == null:
		push_warning("movie: no music %s in the pack" % track)
		return
	music = AudioStreamPlayer.new()
	music.stream = stream
	add_child(music)
	music.play()


func _finish() -> void:
	if _done:
		return
	_done = true
	if music != null:
		music.stop()
	sfx.loops(null)
	if on_back.is_valid():
		on_back.call()
	else:
		app.nav.back()


func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		if e.keycode == KEY_SPACE:
			paused = not paused
			if music != null:
				music.stream_paused = paused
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
				var a := _srt_time(parts[0])
				var b := _srt_time(parts[1])
				if a >= 0 and b > a:
					out.append([a, b, "\n".join(lines.slice(i + 1)).strip_edges()])
				break
	return out


static func _srt_time(t: String) -> float:
	var p := t.strip_edges().replace(",", ".").split(":")
	return float(p[0]) * 3600.0 + float(p[1]) * 60.0 + float(p[2]) if p.size() >= 3 else -1.0
