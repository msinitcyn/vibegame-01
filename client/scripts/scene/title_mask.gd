# Надпись ролика (сцена с "title" в movie.json): слово, буквы которого — дырки, а за ними идёт настоящий бой
# (поле FieldView под этим узлом). Повторяет duel/movie_title.py:
#   zoom  — надпись летит из глубины, камера влетает в левую ножку буквы «U» и проходит сквозь неё;
#   slide — надпись въезжает слева, стоит и трясётся, уезжает вправо.
# Вокруг букв — чёрное, бой внутри букв чуть подсвечен (LIGHT), вокруг букв золотой ободок.
#
# Как: слово рисуется один раз в две SubViewport-текстуры (буквы и ободок), шейдер кадра по масштабу и сдвигу
# решает для каждой точки кадра — буква (прозрачно), ободок (золото) или вокруг (чёрное).
#
#   title.setup(app, frame_size); title.start(stage_data, stage_length); title.update_at(t)   # каждый кадр
extends Control

const FAR := 0.05             # надпись вдали: такая доля ширины кадра
const NEAR := 0.82            # «вплотную», ещё целиком (дальше — пролёт сквозь букву)
const THROUGH := 1.35         # в конце пролёта ножка буквы шире кадра во столько раз
const TARGET_LETTER := "U"    # камера летит в левую ножку этой буквы
const SLIDE_SIZE := 0.95      # надпись концовки: доля ширины кадра
const FONT_SIZE := 160        # надпись рисуется этим кеглем и масштабируется
const RIM := 4                # ободок вокруг букв, пикс (при кегле FONT_SIZE)
const RIM_COLOR := Color8(255, 214, 120)
const LIGHT := Color8(46, 40, 30)   # подсветка боя внутри букв (поле тёмное — слово читалось бы плохо)

const SHADER := """
shader_type canvas_item;
uniform sampler2D letters;
uniform sampler2D rim;
uniform vec2 frame_size;
uniform vec2 mask_size;
uniform vec2 anchor;        // точка надписи (в пикселях надписи), стоящая в центре кадра + offset
uniform vec2 offset;
uniform float scale;
uniform float rim_alpha;
uniform vec4 rim_color : source_color;
void fragment() {
	vec2 p = UV * frame_size;
	vec2 m = anchor + (p - frame_size * 0.5 - offset) / scale;
	vec2 uv = m / mask_size;
	float a = 0.0;
	float r = 0.0;
	if (uv.x >= 0.0 && uv.y >= 0.0 && uv.x <= 1.0 && uv.y <= 1.0) {
		a = texture(letters, uv).a;
		r = texture(rim, uv).a * (1.0 - a) * rim_alpha;
	}
	vec4 black = vec4(0.0, 0.0, 0.0, 1.0 - a);
	COLOR = mix(black, vec4(rim_color.rgb, 1.0), r);
}
"""

var app
var frame_size := Vector2(1000, 562)
var mode := "zoom"
var length := 5.0
var zoom_time := 4.0
var slide := [1.1, 1.6, 1.0]
var shake_power := 7.0
var target := TARGET_LETTER
var text := ""

var _light: ColorRect          # подсветка боя (складывается с полем)
var _cover: ColorRect          # чёрное вокруг букв + ободок (шейдер)
var _vp_letters: SubViewport
var _vp_rim: SubViewport
var _label: Label
var _mask_size := Vector2.ONE
var _anchor := Vector3.ZERO    # x, y, ширина ножки — ищется по картинке букв, когда она отрисуется
var _ready_mask := false


func setup(a, size_: Vector2) -> void:
	app = a
	frame_size = size_
	size = size_
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _ready() -> void:
	_light = ColorRect.new()
	_light.size = frame_size
	_light.color = LIGHT
	_light.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var add := CanvasItemMaterial.new()
	add.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	_light.material = add
	add_child(_light)
	_cover = ColorRect.new()
	_cover.size = frame_size
	_cover.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sh := Shader.new()
	sh.code = SHADER
	var mat := ShaderMaterial.new()
	mat.shader = sh
	_cover.material = mat
	add_child(_cover)


# Кадр сменил размер (окно развернулось): слои и шейдер — под новый.
func resize(size_: Vector2) -> void:
	frame_size = size_
	size = size_
	if _light != null:
		_light.size = size_
		_cover.size = size_
		(_cover.material as ShaderMaterial).set_shader_parameter("frame_size", size_)


# Новая сцена-надпись: параметры из данных сцены, слово — заново (язык мог смениться).
func start(data: Dictionary, stage_length: float) -> void:
	mode = str(data.get("title", "zoom"))
	length = stage_length
	zoom_time = float(data.get("zoom_time", length * 0.8))
	var sl = data.get("slide", [1.1, 1.6, 1.0])
	slide = [float(sl[0]), float(sl[1]), float(sl[2])] if sl is Array and sl.size() >= 3 else [1.1, 1.6, 1.0]
	shake_power = float(data.get("shake", 7))
	target = str(data.get("target", TARGET_LETTER))
	var word := str(data.get("text", "")) if data.get("text") != null else ""
	if word == "":
		word = app.assets.text("title").to_upper()
	if word != text or _vp_letters == null:
		text = word
		_build_mask()


func _build_mask() -> void:
	for vp in [_vp_letters, _vp_rim]:
		if vp != null:
			vp.queue_free()
	_ready_mask = false
	var font: Font = app.assets.font("fonts/DejaVuSansCondensed-Bold.ttf")
	if font == null:
		font = ThemeDB.fallback_font
	var pad := RIM + 2
	var ts := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE)
	var h := font.get_height(FONT_SIZE)
	_mask_size = Vector2(ceil(ts.x) + 2 * pad, ceil(h) + 2 * pad)
	_vp_letters = _make_vp(font, pad, Color.WHITE, 0, Color.TRANSPARENT)
	_vp_rim = _make_vp(font, pad, RIM_COLOR, RIM * 2, RIM_COLOR)
	_label = _vp_letters.get_child(0)
	var mat := _cover.material as ShaderMaterial
	mat.set_shader_parameter("letters", _vp_letters.get_texture())
	mat.set_shader_parameter("rim", _vp_rim.get_texture())
	mat.set_shader_parameter("mask_size", _mask_size)
	mat.set_shader_parameter("frame_size", frame_size)
	mat.set_shader_parameter("rim_color", RIM_COLOR)
	mat.set_shader_parameter("scale", 0.0001)    # пока ножка не найдена — надпись «вдали», кадр чёрный


func _make_vp(font: Font, pad: int, color: Color, outline: int, outline_color: Color) -> SubViewport:
	var vp := SubViewport.new()
	vp.size = Vector2i(_mask_size)
	vp.transparent_bg = true
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS   # маленькая; «один раз» бывает до раскладки — пусто
	var l := Label.new()
	l.text = text
	l.position = Vector2(pad, pad)
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", FONT_SIZE)
	l.add_theme_color_override("font_color", color)
	l.add_theme_constant_override("outline_size", outline)
	l.add_theme_color_override("font_outline_color", outline_color)
	vp.add_child(l)
	add_child(vp)
	return vp


# Куда летит камера: левая ножка буквы target посередине высоты заглавной (нет такой буквы — самая широкая
# ножка поближе к центру). Ищется по пикселям отрисованных букв.
func _find_anchor() -> bool:
	var img := _vp_letters.get_texture().get_image()
	if img == null or img.is_empty() or img.is_invisible():   # ещё не отрисована — подождать кадр
		return false
	var font: Font = _label.get_theme_font("font")
	var pad := RIM + 2
	var w := img.get_width()
	var i := text.find(target)
	if i >= 0:
		var x := int(pad + font.get_string_size(text.substr(0, i), HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE).x)
		var end := int(pad + font.get_string_size(text.substr(0, i + 1), HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE).x)
		var cap := font.get_string_size("H", HORIZONTAL_ALIGNMENT_LEFT, -1, FONT_SIZE).y
		var y := clampi(int(pad + font.get_ascent(FONT_SIZE) - cap * 0.3), 0, img.get_height() - 1)
		while x < mini(end, w) and img.get_pixel(x, y).a < 0.5:
			x += 1
		var x0 := x
		while x < mini(end, w) and img.get_pixel(x, y).a >= 0.5:
			x += 1
		if x > x0:
			_anchor = Vector3((x0 + x) / 2.0, y, x - x0)
			return true
	var best := Vector4(-1e9, w / 2.0, img.get_height() / 2.0, maxf(1, img.get_height() / 6.0))
	for f in [0.45, 0.5, 0.55]:
		var y := int(img.get_height() * f)
		var x := 0
		while x < w:
			if img.get_pixel(x, y).a >= 0.5:
				var x0 := x
				while x < w and img.get_pixel(x, y).a >= 0.5:
					x += 1
				var cx := (x0 + x) / 2.0
				var score := (x - x0) - absf(cx - w / 2.0) * 0.02
				if score > best.x:
					best = Vector4(score, cx, y, x - x0)
			x += 1
	_anchor = Vector3(best.y, best.z, best.w)
	return true


static func _ease(k: float) -> float:
	return k * k * (3 - 2 * k)


# Кадр в момент t сцены: где надпись, какого размера, гаснет ли ободок.
func update_at(t: float) -> void:
	if not _ready_mask:
		_ready_mask = _find_anchor()
		if not _ready_mask:
			return
	if mode == "zoom" and t >= zoom_time:          # пролетели — дальше просто бой
		_light.visible = false
		_cover.visible = false
		return
	_light.visible = true
	_cover.visible = true
	var fit := frame_size.x / _mask_size.x
	var scale_ := 1.0
	var anchor := _mask_size / 2.0
	var off := Vector2.ZERO
	var rim_alpha := 1.0
	if mode == "zoom":
		var k := minf(1.0, t / maxf(0.01, zoom_time))
		var s0 := FAR * fit
		var s1 := THROUGH * frame_size.x / maxf(1.0, _anchor.z)    # ножка шире кадра — прошли сквозь
		scale_ = s0 * pow(s1 / s0, pow(k, 2.4))                   # в логарифме, с разгоном
		var near := NEAR * fit
		var j := 0.0 if scale_ <= near else minf(1.0, log(scale_ / near) / log(s1 / near))
		rim_alpha = maxf(0.0, 1 - j * 3)                          # влетаем в букву — ободок гаснет
		anchor = Vector2(_anchor.x, _anchor.y)
	else:
		scale_ = SLIDE_SIZE * fit
		var a: float = slide[0]
		var hold: float = slide[1]
		var out: float = slide[2]
		var far := frame_size.x / 2 + _mask_size.x * scale_ / 2 + 20   # совсем за левым краем
		var x := 0.0
		if t < a:
			x = -far * (1 - _ease(t / a))
		elif t >= a + hold:
			var k := minf(1.0, (t - a - hold) / maxf(0.01, out))
			x = far * k * k                                        # уезжает вправо с разгоном
		off = Vector2(x, 0)
		if a <= t and t < a + hold:                                # стоит в центре — трясётся
			var p := shake_power * (1 - (t - a) / hold * 0.5)
			off += Vector2(int(p * sin(t * 61.0)), int(p * 0.6 * sin(t * 47.0 + 1.3)))
	var mat := _cover.material as ShaderMaterial
	mat.set_shader_parameter("scale", scale_)
	mat.set_shader_parameter("anchor", anchor)
	mat.set_shader_parameter("offset", off)
	mat.set_shader_parameter("rim_alpha", rim_alpha)
