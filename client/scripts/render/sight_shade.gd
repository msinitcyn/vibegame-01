# Что видит маг (снимок с "sight": сервер не шлёт то, что за непрозрачными препятствиями, duel/snapshot.py
# _sight). Две маски поля в 1/K величины:
#   vis  — видно сейчас: белое поле, чёрные тени за каждым препятствием (каждый кадр заново);
#   seen — открыто за уровень ("explore", приключение): vis копится сложением, не стирается.
# Поверх поля — одна картинка с шейдером: видно — прозрачно, открыто раньше — притемнено, не открыто — чёрное.
# Препятствия — с толщиной: тень от дальних граней (как у сервера: стена — капсула ширины 2r).
extends Node2D

const OPAQUE := ["column", "tree", "rock", "maze_wall", "wall_block"]   # непрозрачные (config OBSTACLES "opaque")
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
void fragment() {
	float v = texture(TEXTURE, UV).r;
	float s = explore ? texture(seen_tex, UV).r : 1.0;
	COLOR = vec4(fog, mix(1.0, dim, clamp(s, 0.0, 1.0)) * (1.0 - v));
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


# Кадр: state — снимок, me_pos — где свой маг (нет — маски не трогаем), field_top — y верха поля.
func update(state: Dictionary, me_pos, field_top: float) -> void:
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
	seen_black.size = Vector2(seen_vp.size)
	seen_black.visible = _wipe > 0
	seen_copy.visible = _wipe <= 0
	_wipe -= 1
	explore = state.get("explore") == true
	overlay.material.set_shader_parameter("explore", explore)
	obstacles = state.get("obstacles", [])
	if me_pos != null:
		eye = me_pos
		has_eye = true
	vis_draw.queue_redraw()


func _draw_vis() -> void:
	vis_draw.draw_rect(Rect2(0, top, size_px.x, size_px.y), Color.BLACK)   # очистка вьюпорта — серая, не чёрная
	if not has_eye:
		return                             # чёрная маска: ничего не видно и не открыто
	vis_draw.draw_rect(Rect2(0, top, size_px.x, size_px.y), Color.WHITE)
	for o in obstacles:
		if o.get("hidden") or not (str(o.get("kind")) in OPAQUE):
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

