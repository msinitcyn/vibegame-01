# Фон поля — рисует сам клиент по геометрии поля из пакета (content.json "fields", duel/content_pack.py:
# fields_data) и тайлам земель (sprites/tile_<земля>.png). Повторяет вид старого клиента (duel/ui/play.py:
# field_background_draw, draw_land_patches; duel/sprites.py: tiled_image, noir):
#   левая половина — земля синих, правая — красных (тайл повтором, приглушённый «нуаром»);
#   нейтральная полоса посередине — брусчатка, края тают на FEATHER пикс;
#   куски земель (выпуклые многоугольники) — земля хозяина, края тают;
#   смешанный круг в центре — косые полосы обеих земель;
#   «Смена земель» — поверх те же слои с землями наоборот (swap 0..1).
# Всё считает шейдер на каждый пиксель: картинок фона в пакете нет.
# Шейдер дорогой (каждый пиксель перебирает куски земель): на слабой видеокарте он один ронял партию до 30 кадров.
# Поэтому он рисует фон один раз в текстуру (_bake: SubViewport, разрешение — как на экране) и дальше на экран
# идёт готовая картинка; заново — когда сменились земли, поля окна или масштаб. Живьём шейдер работает только
# пока идёт «Смена земель» (swap между 0 и 1).
# Второй шаг (_stamp): на копию земли впечатываются камни, магазины и фонтаны (ground_layer.gd), на экран идёт одна
# картинка. Пропал камень — повторяется только этот дешёвый шаг, землю заново не считаем.
#
#   bg.setup(assets, geom)           # geom — content["fields"][режим]
#   bg.set_grounds("lava", "ice")    # земли синих и красных (HERO_LAND героев без «bg_»)
#   bg.swap = 0.0..1.0
#   bg.add_ground(узел)              # что впечатать; изменился — bg.restamp()
#   bg.ready_made()                  # на экране готовая картинка (с впечатанным)
extends Node2D

const FEATHER := 16.0                 # мягкий переход земель, пикс
const MIXED_STRIPE := 14.0            # смешанный круг: ширина косой полосы
const TILE_PX := 128                  # тайл на экране — не мельче этого (32×32 — вчетверо)
const TILE_SCALE := 2                 # и не меньше чем вдвое
const SATURATION := 0.8               # нуар: цвет земель приглушён (1 — как в тайле, 0 — серый)
const BRIGHTNESS := 1.1
const GROUND_TONE := {                # своя гамма отдельных земель: насыщенность, яркость, множители R, G, B
	"air": [1.5, 1.1, Vector3(0.9, 1.0, 1.12)],
	"ash": [0.9, 1.1, Vector3(0.95, 0.85, 1.2)],
}
const BG := Color8(26, 29, 40)
const MAX_PATCHES := 8
const MAX_PTS := 64

const SHADER := """
shader_type canvas_item;
uniform sampler2D tile_blue : filter_nearest, repeat_enable;
uniform sampler2D tile_red : filter_nearest, repeat_enable;
uniform sampler2D cobble : filter_nearest, repeat_enable;
uniform float blue_px = 128.0;
uniform float red_px = 128.0;
uniform float cobble_px = 64.0;
uniform vec2 size;
uniform float from_x;          // левый край рисуемого (меньше 0 — поле продолжается влево)
uniform float draw_w;
uniform float half_x;
uniform float strip_x0;
uniform float strip_w;
uniform float strip_origin;
uniform float neutral_oval;
uniform float neutral_half;
uniform float feather;
uniform int patch_count;
uniform vec2 pts[64];
uniform float patch_start[8];
uniform float patch_len[8];
uniform float patch_owner[8];
uniform vec2 patch_origin[8];
uniform vec2 hole_c;
uniform float hole_r;
uniform vec2 hole_origin;
uniform float hole_d;
uniform float stripe;
uniform float swap;
uniform vec4 bg_color : source_color;

float ramp(float d) {
	if (feather <= 0.0) { return d >= 0.0 ? 1.0 : 0.0; }
	return clamp(d / feather + 0.5, 0.0, 1.0);
}

vec3 ground(float owner, bool swapped, vec2 p, vec2 origin) {
	bool red = (owner > 0.5) != swapped;
	if (red) { return texture(tile_red, (p - origin) / red_px).rgb; }
	return texture(tile_blue, (p - origin) / blue_px).rgb;
}

vec3 compose(vec2 p, bool sw) {
	vec3 col = bg_color.rgb;
	col = p.x < half_x ? ground(0.0, sw, p, vec2(0.0)) : ground(1.0, sw, p, vec2(half_x, 0.0));
	// нейтральная полоса: края огибают верх и низ поля полуовалами (fillet_at старого клиента)
	float fil = 0.0;
	if (neutral_oval > 0.0) {
		float e = min(p.y, size.y - p.y) / neutral_oval;
		fil = e >= 1.0 ? neutral_half : neutral_half * (1.0 - sqrt(max(0.0, 1.0 - e * e)));
	}
	float xl = strip_x0 + fil;
	float xr = strip_x0 + strip_w - fil;
	float a = ramp(min(p.x - xl, xr - p.x));
	col = mix(col, texture(cobble, (p - vec2(strip_origin, 0.0)) / cobble_px).rgb, a);
	// куски земель: расстояние внутрь до ближайшей стороны выпуклого многоугольника
	for (int i = 0; i < 8; i++) {
		if (i >= patch_count) { break; }
		int s = int(patch_start[i]);
		int n = int(patch_len[i]);
		vec2 cen = vec2(0.0);
		for (int j = 0; j < 16; j++) { if (j >= n) { break; } cen += pts[s + j]; }
		cen /= float(n);
		float d = 1e9;
		for (int j = 0; j < 16; j++) {
			if (j >= n) { break; }
			vec2 a0 = pts[s + j];
			vec2 a1 = pts[s + (j + 1) % n];
			vec2 nrm = vec2(a1.y - a0.y, a0.x - a1.x);
			float len = length(nrm);
			if (len < 1e-6) { continue; }
			nrm /= len;
			float c = dot(nrm, a0);
			if (dot(nrm, cen) > c) { nrm = -nrm; c = -c; }
			d = min(d, c - dot(nrm, p));
		}
		col = mix(col, ground(patch_owner[i], sw, p, patch_origin[i]), ramp(d));
	}
	// смешанный круг: косые полосы обеих земель
	if (hole_r > 0.0) {
		float dd = max(0.001, length(p - hole_c));
		float d = (hole_r * hole_r - dd * dd) / (2.0 * dd);
		vec2 l = floor(p - hole_origin);
		bool red = mod(l.x - l.y + hole_d, 2.0 * stripe) < stripe;
		vec3 mixed = ground(red ? 1.0 : 0.0, sw, p, hole_origin);
		col = mix(col, mixed, ramp(d));
	}
	return col;
}

void fragment() {
	vec2 p = vec2(from_x + UV.x * draw_w, UV.y * size.y);   // точка фона (x от левого края поля, y от верха поля)
	vec3 col = compose(p, false);
	if (swap > 0.0) { col = mix(col, compose(p, true), swap); }
	COLOR = vec4(col, 1.0);
}
"""

var assets
var geom: Dictionary = {}
var grounds := ["", ""]
var swap := 0.0:
	set(v):
		if absf(v - swap) > 0.001 and _mat != null:
			_mat.set_shader_parameter("swap", v)
			if _live != null:
				_live.queue_redraw()
			if v <= 0.0 or v >= 1.0:              # смена кончилась — новый вид запечь
				_dirty = true
		swap = v
# Широкое окно: фон продолжается за края поля на margin — земля синих влево, красных вправо.
var margin := 0.0:
	set(v):
		if absf(v - margin) > 0.5:
			margin = v
			_apply_margin()
var _mat: ShaderMaterial
var _tiles := {}               # земля -> [ImageTexture, размер на экране]
var _rect := Rect2()
var _vp: SubViewport           # здесь шейдер рисует фон один раз (UPDATE_ONCE)
var _stamp: SubViewport        # земля + впечатанное: это и видно на экране
var _copy: Sprite2D            # земля внутри _stamp
var _ground: Node2D            # впечатанное (ground_layer.gd)
var _stamp_left := 0           # сколько кадров ещё обновлять _stamp
var _painter: Quad             # прямоугольник с шейдером внутри _vp
var _live: Quad                # тот же шейдер прямо на экран — только во время «Смены земель»
var _dirty := true             # запечь заново
var _wait := 0                 # кадров до готовности запечённого (до тех пор — живьём)
var _baked_scale := 0.0


# Прямоугольник с UV 0..1 — цвет каждого пикселя считает шейдер (материал задаёт владелец).
class Quad extends Node2D:
	var rect := Rect2()
	var white: ImageTexture
	func _draw() -> void:
		if white == null:
			var img := Image.create_empty(1, 1, false, Image.FORMAT_RGBA8)
			img.fill(Color.WHITE)
			white = ImageTexture.create_from_image(img)
		draw_texture_rect(white, rect, false)


func setup(a, g: Dictionary) -> void:
	assets = a
	geom = g
	show_behind_parent = true
	var sh := Shader.new()
	sh.code = SHADER
	_mat = ShaderMaterial.new()
	_mat.shader = sh
	var left := float(g.get("left", 0))
	var top := float(g.get("top", 84))
	var w := float(g.get("right", 1000)) - left
	var h := float(g.get("bottom", 724)) - top
	_rect = Rect2(left, top, w, h)
	var half := floorf(w / 2)
	var arena: Array = g.get("arena", [w / 2, top + h / 2])
	var nh := float(g.get("neutral_half", 150))
	var nx0 := floorf(float(arena[0]) - nh)
	var pad := FEATHER + 4                 # RAGGED_AMP + FEATHER + 4: начало брусчатки — как в старом клиенте
	_mat.set_shader_parameter("size", Vector2(w, h))
	_mat.set_shader_parameter("half_x", half)
	_mat.set_shader_parameter("strip_x0", nx0)
	_mat.set_shader_parameter("strip_w", floorf(2 * nh))
	_mat.set_shader_parameter("strip_origin", nx0 - pad)
	_mat.set_shader_parameter("neutral_oval", float(g.get("neutral_oval", 0)))
	_mat.set_shader_parameter("neutral_half", nh)
	_mat.set_shader_parameter("feather", FEATHER)
	_mat.set_shader_parameter("bg_color", BG)
	var cob := _cobble_tile()
	_mat.set_shader_parameter("cobble", cob)
	_mat.set_shader_parameter("cobble_px", float(cob.get_width()))
	# куски земель: точки подряд, у каждого — начало, число точек, хозяин, начало раскладки тайла
	var pts := PackedVector2Array()
	var starts := PackedFloat32Array()
	var lens := PackedFloat32Array()
	var owners := PackedFloat32Array()
	var origins := PackedVector2Array()
	var patches: Array = g.get("patches", [])
	for pt in patches.slice(0, MAX_PATCHES):
		var ps: Array = pt.get("pts", [])
		if pts.size() + ps.size() > MAX_PTS:
			break
		starts.append(pts.size())
		lens.append(ps.size())
		for q in ps:
			pts.append(Vector2(float(q[0]) - left, float(q[1]) - top))
		owners.append(1.0 if str(pt.get("owner")) == "red" else 0.0)
		var box: Array = pt.get("box", [0, 0, 0, 0])
		origins.append(Vector2(int(box[0]) - FEATHER, int(float(box[1]) - top) - FEATHER))
	while pts.size() < MAX_PTS:
		pts.append(Vector2.ZERO)
	while starts.size() < MAX_PATCHES:
		starts.append(0)
		lens.append(0)
		owners.append(0)
		origins.append(Vector2.ZERO)
	_mat.set_shader_parameter("patch_count", mini(patches.size(), MAX_PATCHES))
	_mat.set_shader_parameter("pts", pts)
	_mat.set_shader_parameter("patch_start", starts)
	_mat.set_shader_parameter("patch_len", lens)
	_mat.set_shader_parameter("patch_owner", owners)
	_mat.set_shader_parameter("patch_origin", origins)
	var r := floorf(float(g.get("hole", 0)))
	var c := Vector2(floorf(float(arena[0]) - left), floorf(float(arena[1]) - top))
	var d := 2 * (r + FEATHER) + 4
	_mat.set_shader_parameter("hole_r", r)
	_mat.set_shader_parameter("hole_c", c)
	_mat.set_shader_parameter("hole_d", d)
	_mat.set_shader_parameter("hole_origin", Vector2(c.x - floorf(d / 2), c.y - floorf(d / 2)))
	_mat.set_shader_parameter("stripe", MIXED_STRIPE)
	_mat.set_shader_parameter("swap", swap)
	_vp = SubViewport.new()
	_vp.transparent_bg = false
	_vp.disable_3d = true
	_vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_vp.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(_vp)
	_painter = Quad.new()
	_painter.material = _mat
	_vp.add_child(_painter)
	_stamp = SubViewport.new()
	_stamp.disable_3d = true
	_stamp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_stamp.canvas_item_default_texture_filter = Viewport.DEFAULT_CANVAS_ITEM_TEXTURE_FILTER_NEAREST
	add_child(_stamp)
	_copy = Sprite2D.new()
	_copy.centered = false
	_copy.texture = _vp.get_texture()
	_stamp.add_child(_copy)
	_live = Quad.new()
	_live.material = _mat
	_live.show_behind_parent = true
	add_child(_live)
	_apply_margin()


func add_ground(node: Node2D) -> void:
	_ground = node
	_stamp.add_child(node)


# Два кадра подряд: в первом узел мог ещё не успеть перерисоваться.
func restamp() -> void:
	_stamp_left = 2


func ready_made() -> bool:
	return _vp != null and not _live.visible


func set_grounds(blue: String, red: String) -> void:
	if grounds[0] == blue and grounds[1] == red:
		return
	grounds = [blue, red]
	var tb: Array = _tile(blue)
	var tr: Array = _tile(red)
	_mat.set_shader_parameter("tile_blue", tb[0])
	_mat.set_shader_parameter("blue_px", tb[1])
	_mat.set_shader_parameter("tile_red", tr[0])
	_mat.set_shader_parameter("red_px", tr[1])
	_dirty = true


func _apply_margin() -> void:
	if _mat == null:
		return
	_mat.set_shader_parameter("from_x", -margin)
	_mat.set_shader_parameter("draw_w", _rect.size.x + 2 * margin)
	_dirty = true


func _area() -> Rect2:
	return _rect.grow_individual(margin, 0, margin, 0)


# Во сколько раз фон крупнее на экране (окно, масштаб сцены и поля) — в таком разрешении и печём.
func _screen_scale() -> float:
	var k := get_global_transform_with_canvas().get_scale().x * get_viewport().get_final_transform().get_scale().x
	return clampf(k, 0.5, 3.0)


func _process(_dt: float) -> void:
	if _vp == null:
		return
	var k := _screen_scale()
	if absf(k - _baked_scale) > 0.02:
		_dirty = true
	var swapping := swap > 0.0 and swap < 1.0
	if _dirty and not swapping:
		_bake(k)
	elif _wait > 0:
		_wait -= 1
		if _wait == 2:                       # земля готова — впечатать остальное
			restamp()
		if _wait == 0:
			queue_redraw()
	var live := swapping or _wait > 0
	if _live.visible != live:
		_live.visible = live
		queue_redraw()
	_live.rect = _area()
	if _stamp_left > 0:
		_stamp_left -= 1
		_stamp.render_target_update_mode = SubViewport.UPDATE_ONCE


func _bake(k: float) -> void:
	_dirty = false
	_baked_scale = k
	var area := _area()
	_vp.size = Vector2i(maxi(1, ceili(area.size.x * k)), maxi(1, ceili(area.size.y * k)))
	_painter.rect = Rect2(Vector2.ZERO, Vector2(_vp.size))
	_painter.queue_redraw()
	_vp.render_target_update_mode = SubViewport.UPDATE_ONCE
	_stamp.size = _vp.size
	if _ground != null:                      # координаты поля -> точки картинки
		_ground.scale = Vector2(_vp.size) / area.size
		_ground.position = -area.position * _ground.scale
	_wait = 4                                # два кадра — земля, два — впечатать остальное; пока — живьём
	_live.visible = true


func _draw() -> void:
	if _vp == null or _live.visible:
		return
	draw_texture_rect(_stamp.get_texture(), _area(), false)


# Тайл земли в общей гамме (нуар: меньше цвета, ярче; у air и ash — своя гамма). На экране — во столько раз
# крупнее, чтобы быть не мельче TILE_PX (пиксели остаются квадратными: фильтр «ближайший»).
func _tile(name: String) -> Array:
	if _tiles.has(name):
		return _tiles[name]
	var tex: Texture2D = assets.texture("sprites/tile_%s.png" % name) if assets != null else null
	if tex == null:
		var empty := Image.create_empty(1, 1, false, Image.FORMAT_RGBA8)
		empty.fill(Color8(60, 60, 66))
		_tiles[name] = [ImageTexture.create_from_image(empty), 128.0]
		return _tiles[name]
	var img: Image = tex.get_image().duplicate()
	if img.is_compressed():
		img.decompress()
	img.convert(Image.FORMAT_RGBA8)
	var tone: Array = GROUND_TONE.get(name, [SATURATION, BRIGHTNESS, Vector3.ONE])
	var sat: float = tone[0]
	var bright: float = tone[1]
	var tint: Vector3 = tone[2]
	for y in img.get_height():
		for x in img.get_width():
			var c := img.get_pixel(x, y)
			var grey := 0.3 * c.r + 0.59 * c.g + 0.11 * c.b
			img.set_pixel(x, y, Color(
				clampf((grey + (c.r - grey) * sat) * bright * tint.x, 0, 1),
				clampf((grey + (c.g - grey) * sat) * bright * tint.y, 0, 1),
				clampf((grey + (c.b - grey) * sat) * bright * tint.z, 0, 1), c.a))
	var k := maxi(TILE_SCALE, TILE_PX / maxi(1, img.get_width()))
	_tiles[name] = [ImageTexture.create_from_image(img), float(img.get_width() * k)]
	return _tiles[name]


# Бесшовный тайл брусчатки 64×64 (duel/ui/play.py cobble_tile): ряды камней по 8 пикс со сдвигом, камни
# приглушённо-серые со светлой кромкой сверху и тёмной снизу, швы тёмные; камни заворачивают через край.
static func _cobble_tile(size := 64, seed := 5) -> ImageTexture:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed
	var img := Image.create_empty(size, size, false, Image.FORMAT_RGBA8)
	img.fill(Color8(26, 24, 24))
	var y := 0
	for row in 8:
		var rh := 8
		var x := rng.randi_range(0, 11)
		var widths := []
		var total := 0
		while total < size:
			var w: int = [9, 10, 11, 12, 13][rng.randi_range(0, 4)]
			widths.append(w)
			total += w
		widths[-1] -= total - size
		if widths[-1] < 6 and widths.size() > 1:
			widths[-2] += widths.pop_back()
		for w in widths:
			var g := rng.randi_range(-10, 10)
			var base := Color8(74 + g, 70 + g, 66 + g)
			var hi := Color8(mini(255, 90 + g), mini(255, 86 + g), mini(255, 82 + g))
			var lo := Color8(maxi(0, 56 + g), maxi(0, 52 + g), maxi(0, 48 + g))
			for ox in [0, -size]:
				var r := Rect2i(x + ox + 1, y + 1, w - 2, rh - 2)
				for py in range(r.position.y, r.end.y):
					for px in range(r.position.x, r.end.x):
						var corner := (px == r.position.x or px == r.end.x - 1) and (py == r.position.y or py == r.end.y - 1)
						if corner or px < 0 or px >= size:       # скруглённые углы (радиус 2)
							continue
						var col := base
						if py == r.position.y and px > r.position.x and px < r.end.x - 1:
							col = hi
						elif py == r.end.y - 1 and px > r.position.x and px < r.end.x - 1:
							col = lo
						img.set_pixel(px, py, col)
			x = (x + w) % size
		y += rh
	return ImageTexture.create_from_image(img)
