# Что видит маг (снимок с "sight": сервер не шлёт то, что за непрозрачными препятствиями, duel/snapshot.py
# _sight). Две маски поля в 1/K величины:
#   vis  — видно сейчас: белое поле, чёрные тени за каждым препятствием (каждый кадр заново);
#   seen — открыто за уровень ("explore", приключение): vis копится сложением, не стирается.
# Поверх поля — одна картинка с шейдером: видно — прозрачно, открыто раньше — притемнено, не открыто — чёрное.
# Препятствия — с толщиной: тень от дальних граней (как у сервера: стена — капсула ширины 2r).
extends Node2D

const OPAQUE := ["column", "tree", "rock", "maze_wall", "maze_brick", "maze_cracked", "wall_block"]   # непрозрачные (config OBSTACLES "opaque")
const FLASHES := 8                        # вспышек света в шейдере — не больше
const FRAME := 240.0                      # рамка тумана вокруг поля: верх стен у края уровня не торчит из тумана
const K := 2.0                            # маска — в столько раз мельче поля
const FAR := 6000.0                       # тень тянется за край поля
const DIM := 0.6                          # открытое, но не видное сейчас — настолько темнее
const FOG := Color(0.0, 0.0, 0.0)
const ROUND := 12                         # круглое препятствие — многоугольник со столькими сторонами
const SHADER := """
shader_type canvas_item;
uniform sampler2D seen_tex : filter_linear;
uniform float dim = 0.6;
uniform bool explore = true;
uniform vec3 fog = vec3(0.0);
// Темнота подземелья (снимок "dark"): на виду, но не освещено — почти чёрное. Свет: сетка сервера (факелы, лава;
// те же клетки, что у правил), свой маг (self_r), вспышки выстрелов.
uniform bool dark = false;
uniform float ambient = 0.82;
uniform float lit_min = 0.45;
uniform float flicker = 0.0;
uniform sampler2D light_tex : filter_linear;
uniform vec4 light_rect = vec4(0.0, 0.0, 1.0, 1.0);   // левый верх и размер сетки света, пикс поля
uniform vec4 field_rect = vec4(0.0, 0.0, 1.0, 1.0);   // левый верх и размер маски, пикс поля
uniform vec3 eye = vec3(0.0, 0.0, 0.0);               // свой маг: x, y, радиус света (0 — нет)
uniform vec4 flashes[8];                              // x, y, радиус, яркость 0..1
uniform int flash_n = 0;
float glow(vec2 p, vec3 l) {
	if (l.z <= 0.0) return 0.0;
	float d = distance(p, l.xy);
	return d > l.z ? 0.0 : mix(lit_min, 1.0, 1.0 - d / l.z);
}
void fragment() {
	float v = texture(TEXTURE, UV).r;
	float s = explore ? texture(seen_tex, UV).r : 1.0;
	float fog_a = mix(1.0, dim, clamp(s, 0.0, 1.0));
	float near_a = 0.0;
	if (dark) {
		vec2 p = field_rect.xy + UV * field_rect.zw;
		float g = texture(light_tex, (p - light_rect.xy) / light_rect.zw).r;
		float l = g > 0.0 ? mix(lit_min, 1.0, g) * (1.0 - flicker) : 0.0;
		l = max(l, glow(p, eye));
		for (int i = 0; i < flash_n; i++) {
			l = max(l, glow(p, flashes[i].xyz) * flashes[i].w);
		}
		near_a = ambient * (1.0 - clamp(l, 0.0, 1.0));
	}
	COLOR = vec4(fog, mix(fog_a, near_a, clamp(v, 0.0, 1.0)));
}
"""

var top := 0.0                            # y верхнего края поля в координатах поля
var size_px := Vector2(1200, 640)         # размер поля
var eye := Vector2.ZERO
var obstacles: Array = []
var explore := false
var has_eye := false                      # где маг — ещё не знаем: маска пустая (ничего не открыть зря)
var _last_time := -1.0

var vis_vp := SubViewport.new()
var seen_vp := SubViewport.new()
var vis_draw := Node2D.new()
var seen_copy := Sprite2D.new()
var overlay := Sprite2D.new()
var seen_black := ColorRect.new()         # стирает открытое (сначала и «заново»): виден _wipe кадров
var _wipe := 2
var _frame: Node2D
var view := Rect2()                        # что на экране (пикс поля); пусто — всё поле
var _light_v := -1                        # какая сетка света загружена (meta.adventure.light.v)
var cfg: Callable                         # ключ конфига -> значение (field_view: fx.cfg); нет — числа шейдера
var own: Array = []                       # своя земля приключения: клетки [c, r] (meta.adventure.own)
var own_cell := 0.0                       # размер клетки уровня, пикс


func _init() -> void:
	for vp in [vis_vp, seen_vp]:
		vp.disable_3d = true
		vp.transparent_bg = false
		vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		add_child(vp)
	vis_vp.add_child(vis_draw)
	vis_draw.draw.connect(_draw_vis)
	seen_copy.centered = false
	seen_copy.texture = vis_vp.get_texture()
	var add := CanvasItemMaterial.new()
	add.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	seen_copy.material = add
	seen_vp.add_child(seen_copy)
	seen_vp.render_target_clear_mode = SubViewport.CLEAR_MODE_NEVER
	seen_black.color = Color.BLACK
	seen_vp.add_child(seen_black)
	seen_vp.move_child(seen_black, 0)
	overlay.centered = false
	overlay.texture = vis_vp.get_texture()
	overlay.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	var mat := ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = SHADER
	mat.shader = sh
	mat.set_shader_parameter("seen_tex", seen_vp.get_texture())
	mat.set_shader_parameter("dim", DIM)
	mat.set_shader_parameter("fog", Vector3(FOG.r, FOG.g, FOG.b))
	overlay.material = mat
	add_child(overlay)
	var frame := Node2D.new()
	frame.draw.connect(func():
		var r := Rect2(0, top, size_px.x, size_px.y)
		frame.draw_rect(Rect2(r.position.x - FRAME, r.position.y - FRAME, r.size.x + 2 * FRAME, FRAME), FOG)
		frame.draw_rect(Rect2(r.position.x - FRAME, r.end.y, r.size.x + 2 * FRAME, FRAME), FOG)
		frame.draw_rect(Rect2(r.position.x - FRAME, r.position.y, FRAME, r.size.y), FOG)
		frame.draw_rect(Rect2(r.end.x, r.position.y, FRAME, r.size.y), FOG))
	add_child(frame)
	_frame = frame


# Кадр: state — снимок, me_pos — где свой маг (нет — маски не трогаем), field_top — y верха поля; level — мета
# приключения (сетка света, темнота) или {}.
func update(state: Dictionary, me_pos, field_top: float, level: Dictionary = {}, view_rect := Rect2()) -> void:
	view = view_rect
	visible = state.get("sight") == true
	if not visible:
		return
	var t := float(state.get("time", 0.0))
	if t + 1.0 < _last_time:              # уровень заново — открытое забыть
		_wipe = 2
		has_eye = false
	_last_time = t
	var fs: Array = state.get("field", [size_px.x, size_px.y])
	var sz := Vector2(float(fs[0]), float(fs[1]))
	if sz != size_px or vis_vp.size == Vector2i.ZERO or field_top != top:
		size_px = sz
		top = field_top
		var px := Vector2i(ceili(sz.x / K), ceili(sz.y / K))
		vis_vp.size = px
		seen_vp.size = px
		vis_draw.scale = Vector2.ONE / K
		vis_draw.position = Vector2(0, -top / K)
		overlay.position = Vector2(0, top)
		overlay.scale = Vector2(K, K)
		_wipe = 2                          # другое поле — открытое заново
		_frame.queue_redraw()
	seen_black.size = Vector2(seen_vp.size)
	seen_black.visible = _wipe > 0
	seen_copy.visible = _wipe <= 0
	_wipe -= 1
	explore = state.get("explore") == true
	overlay.material.set_shader_parameter("explore", explore)
	obstacles = state.get("obstacles", [])
	own = level.get("own", []) if level.get("own") is Array else []
	own_cell = float(level.get("cell", 0))
	if me_pos != null:
		eye = me_pos
		has_eye = true
	_update_dark(state, level)
	vis_draw.queue_redraw()


# Темнота: сетка света из меты (раз на уровень и при сломе стены), свой маг, вспышки из снимка.
func _update_dark(state: Dictionary, level: Dictionary) -> void:
	var mat: ShaderMaterial = overlay.material
	var on: bool = level.get("dark") == true and level.get("light") is Dictionary \
		and (not cfg.is_valid() or cfg.call("ADVENTURE_SHADOWS") == true)
	mat.set_shader_parameter("dark", on)
	if not on:
		return
	var lg: Dictionary = level["light"]
	if int(lg.get("v", 0)) != _light_v:
		_light_v = int(lg.get("v", 0))
		var cols := int(lg["cols"])
		var rows := int(lg["rows"])
		var img := Image.create_from_data(cols, rows, false, Image.FORMAT_L8, Marshalls.base64_to_raw(str(lg["data"])))
		mat.set_shader_parameter("light_tex", ImageTexture.create_from_image(img))
		var step := float(lg["step"])
		mat.set_shader_parameter("light_rect", Vector4(float(lg["left"]), float(lg["top"]), cols * step, rows * step))
		if cfg.is_valid():
			mat.set_shader_parameter("ambient", float(cfg.call("ADVENTURE_AMBIENT")))
			mat.set_shader_parameter("lit_min", float(cfg.call("DARK_LIT_MIN")))
	mat.set_shader_parameter("field_rect", Vector4(0.0, top, size_px.x, size_px.y))
	var self_r := float(cfg.call("SELF_LIGHT_R")) if cfg.is_valid() else 0.0
	mat.set_shader_parameter("eye", Vector3(eye.x, eye.y, self_r if has_eye else 0.0))
	var fl := []
	var life := float(cfg.call("SHOT_LIGHT_TIME")) if cfg.is_valid() else 1.0
	for f in state.get("flashes", []):
		if fl.size() >= FLASHES:
			break
		fl.append(Vector4(float(f[0]), float(f[1]), float(f[2]), clampf(float(f[3]) / maxf(life, 0.01), 0.0, 1.0)))
	while fl.size() < FLASHES:
		fl.append(Vector4.ZERO)
	mat.set_shader_parameter("flashes", fl)
	mat.set_shader_parameter("flash_n", mini(state.get("flashes", []).size(), FLASHES))
	var amp := float(cfg.call("DARK_FLICKER")) if cfg.is_valid() else 0.0
	var t := Time.get_ticks_msec() / 1000.0
	mat.set_shader_parameter("flicker", amp * (0.5 + 0.5 * sin(t * 7.3) * sin(t * 2.9 + 1.0)))


func _draw_vis() -> void:
	vis_draw.draw_rect(Rect2(0, top, size_px.x, size_px.y), Color.BLACK)   # очистка вьюпорта — серая, не чёрная
	if not has_eye:
		return                             # чёрная маска: ничего не видно и не открыто
	var area := Rect2(0, top, size_px.x, size_px.y)
	if view.has_area():                    # видно и открывается только то, что на экране: тени — от стен в кадре
		area = area.intersection(view)     # (маг в кадре, кадр выпуклый — заслоняющее взгляд тоже в кадре)
	vis_draw.draw_rect(area, Color.WHITE)
	for o in obstacles:
		if o.get("hidden") or not (str(o.get("kind")) in OPAQUE):
			continue
		if view.has_area() and not _near(o, area):
			continue
		var poly := _outline(o)
		var c := Vector2.ZERO
		for v in poly:
			c += v
		c /= poly.size()
		var wall: bool = float(o.get("len", 0.0)) > 0.0
		for i in poly.size():
			if wall and i % 2 == 1:
				continue                   # торцы стены — без тени: на стыках они внутри соседней стены
			_back_face(poly[i], poly[(i + 1) % poly.size()], c)
	var cs := float(own_cell)
	for c in own:                          # своя земля приключения видна и открыта целиком, и за стеной
		vis_draw.draw_rect(Rect2(float(c[0]) * cs, top + float(c[1]) * cs, cs, cs), Color.WHITE)


# Препятствие задевает прямоугольник area (габарит с толщиной).
func _near(o: Dictionary, area: Rect2) -> bool:
	var p := Vector2(o["x"], o["y"])
	var r := float(o.get("r", 0.0)) + 2.0
	var box := Rect2(p - Vector2(r, r), Vector2(2 * r, 2 * r))
	if float(o.get("len", 0.0)) > 0.0:
		var d := Vector2(cos(o["angle"]), sin(o["angle"]))
		var a := p + d * float(o.get("start", 0.0))
		var b := a + d * float(o["len"])
		box = Rect2(Vector2(minf(a.x, b.x), minf(a.y, b.y)), (a - b).abs()).grow(r)
	return box.intersects(area)


# Контур препятствия — выпуклый многоугольник: стена — прямоугольник с торцами на r дальше концов
# (капсула сервера), круглое — ROUND-угольник.
func _outline(o: Dictionary) -> PackedVector2Array:
	var p := Vector2(o["x"], o["y"])
	var r: float = float(o.get("r", 0.0))
	var out := PackedVector2Array()
	if float(o.get("len", 0.0)) > 0.0:
		var d := Vector2(cos(o["angle"]), sin(o["angle"]))
		var nrm := Vector2(-d.y, d.x)
		var a: Vector2 = p + d * (float(o["start"]) - r)
		var b: Vector2 = p + d * (float(o["start"]) + float(o["len"]) + r)
		out.append_array([a - nrm * r, b - nrm * r, b + nrm * r, a + nrm * r])
	else:
		for i in ROUND:
			out.append(p + Vector2.from_angle(TAU * i / ROUND) * r)
	return out


# Грань a–b отвёрнута от глаза (глаз по ту же сторону, что середина препятствия c) — тень за ней.
# Тени отвёрнутых граней вместе — ровно тень выпуклого препятствия; ближние грани и тело стены — видны.
func _back_face(a: Vector2, b: Vector2, c: Vector2) -> void:
	var e := b - a
	var out_n := Vector2(e.y, -e.x)
	var mid := (a + b) * 0.5
	if out_n.dot(mid - c) < 0.0:
		out_n = -out_n                     # нормаль — наружу, от середины
	if out_n.dot(eye - mid) >= 0.0:        # глаз снаружи этой грани — она к нему лицом
		return
	if absf((a - eye).cross(b - eye)) < 0.5:
		return
	var da := (a - eye).normalized() * FAR
	var db := (b - eye).normalized() * FAR
	vis_draw.draw_colored_polygon(PackedVector2Array([a, b, b + db, a + da]), Color.BLACK)


# Видна ли точка магу сейчас (как сервер: взгляд не подходит к сердцевине препятствия ближе толщины).
func sees(p: Vector2) -> bool:
	if not has_eye:
		return false
	for o in obstacles:
		if o.get("hidden") or not (str(o.get("kind")) in OPAQUE):
			continue
		var c := Vector2(o["x"], o["y"])
		var r: float = float(o.get("r", 0.0))
		if float(o.get("len", 0.0)) > 0.0:
			var d := Vector2(cos(o["angle"]), sin(o["angle"]))
			var q := Geometry2D.get_closest_points_between_segments(eye, p, c + d * float(o["start"]),
				c + d * (float(o["start"]) + float(o["len"])))
			if q[0].distance_to(q[1]) < r:
				return false
		elif Geometry2D.get_closest_point_to_segment(c, eye, p).distance_to(c) < r:
			return false
	return true

