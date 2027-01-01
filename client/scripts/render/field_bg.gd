# Фон поля — рисует сам клиент по геометрии поля из пакета (content.json "fields", duel/content_pack.py:
# fields_data) и тайлам земель (sprites/tile_<земля>.png). Повторяет вид старого клиента (duel/ui/play.py:
# field_background_draw, draw_land_patches; duel/sprites.py: tiled_image, noir):
#   поле — клетки cols×rows, у каждой хозяин: синие, красные (тайл повтором, приглушённый «нуаром»),
#   нейтральная (брусчатка) или общая (косые полосы обеих земель); края соседних земель тают на FEATHER пикс;
#   «Смена земель» — поверх те же слои с землями наоборот (swap 0..1).
# Всё считает шейдер на каждый пиксель: картинок фона в пакете нет.
# Шейдер дорогой (каждый пиксель смешивает соседние клетки): на слабой видеокарте он один ронял партию до 30 кадров.
# Поэтому он рисует фон один раз в текстуру (_bake: SubViewport, разрешение — как на экране) и дальше на экран
# идёт готовая картинка; заново — когда сменились земли, поля окна или масштаб. Живьём шейдер работает только
# пока идёт «Смена земель» (swap между 0 и 1).
# Второй шаг (_stamp): на копию земли впечатываются камни, магазины и фонтаны (ground_layer.gd), на экран идёт одна
# картинка. Пропал камень — повторяется только этот дешёвый шаг, землю заново не считаем.
#
#   bg.setup(assets, geom)           # geom — content["fields"][режим]
#   bg.set_grounds("lava", "ice")    # земли синих и красных (HERO_LAND героев без «bg_»)
#   bg.swap = 0.0..1.0
#   bg.set_mob_land(blobs)           # пятна земли мобов из снимка (mobland.blobs) — рисует mob_land.gd поверх
#   bg.add_ground(узел)              # что впечатать; изменился — bg.restamp()
#   bg.ready_made()                  # на экране готовая картинка (с впечатанным)
extends Node2D

const MobLand := preload("res://scripts/render/mob_land.gd")
const Perf = preload("res://scripts/app/perf.gd")

const FEATHER := 16.0                 # мягкий переход земель, пикс
const MIXED_STRIPE := 14.0            # смешанный круг: ширина косой полосы
const TILE_PX := 96                   # тайл на экране — не мельче этого (32×32 — втрое; нейтральная 64×64 — вдвое)
const TILE_SCALE := 2                 # и не меньше чем вдвое
const MOB_TILE_SCALE := 2             # земля мобов — мельче земель героев: тайл ровно вдвое
const SATURATION := 0.8               # нуар: цвет земель приглушён (1 — как в тайле, 0 — серый)
const BRIGHTNESS := 1.1
const GROUND_TONE := {                # своя гамма отдельных земель: насыщенность, яркость, множители R, G, B
	"air": [1.5, 1.1, Vector3(0.9, 1.0, 1.12)],
	"ash": [0.9, 1.1, Vector3(0.95, 0.85, 1.2)],
}
const MOB_RIM := Color8(214, 160, 255)   # кромка земли мобов
const BG := Color8(26, 29, 40)
const MAX_CELLS := 128           # клеток земель не больше (арена 7×5, уровень приключения 12×8)
const RIVER_LEVELS := 8               # ступеней раскола в листах river_<земля>.png (tools/ground_tiles.py LEVELS)
const OWNERS := {"blue": 0.0, "red": 1.0, "neutral": 2.0, "mixed": 3.0}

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
uniform float feather;
uniform vec2 grid = vec2(7.0, 5.0);      // клеток в ряд и рядов
uniform float lands[128];                 // хозяин клетки: 0 синие, 1 красные, 2 нейтральная, 3 общая
uniform float stripe;
uniform float swap;
uniform vec4 bg_color : source_color;
// Река «Волны» (тот же шейдер, второй материал): тайлы — листы ступеней раскола (tools/ground_tiles.py),
// ступень — по расстоянию до середины ближайшей полосы; где полосы пересекаются — самая глубокая.
uniform bool river = false;
uniform int lane_n = 0;
uniform vec4 lane_a[8];                  // x, y начала (в координатах узла), угол, полуширина
uniform vec2 lane_b[8];                  // длина, прозрачность (таяние)
uniform float levels = 1.0;
uniform vec2 origin;                     // левый верх поля в координатах узла
varying vec2 world;

void vertex() {
	world = VERTEX;
}

vec3 tex(sampler2D s, vec2 uv, float lv) {   // повтор тайла; в листе — квадрат ступени lv
	vec2 f = fract(uv);
	return texture(s, vec2(f.x, (f.y + lv) / levels)).rgb;
}

vec3 ground(float owner, bool swapped, vec2 p, vec2 origin_x, float lv) {
	bool red = (owner > 0.5) != swapped;
	if (red) { return tex(tile_red, (p - origin_x) / red_px, lv); }
	return tex(tile_blue, (p - origin_x) / blue_px, lv);
}

int cell_index(vec2 c) {                 // за краем поля — ближайшая клетка
	c = clamp(c, vec2(0.0), grid - 1.0);
	return int(c.y) * int(grid.x) + int(c.x);
}

vec3 cell_color(vec2 c, bool sw, vec2 p, float lv) {
	float owner = lands[cell_index(c)];
	if (owner > 2.5) {                   // общая: косые полосы обеих земель
		vec2 l = floor(p);
		owner = mod(l.x - l.y, 2.0 * stripe) < stripe ? 1.0 : 0.0;
	} else if (owner > 1.5) {
		return tex(cobble, p / cobble_px, lv);
	}
	return ground(owner, sw, p, owner > 0.5 ? vec2(half_x, 0.0) : vec2(0.0), lv);
}

vec3 compose(vec2 p, bool sw, float lv) {
	// четыре ближайшие клетки; вдали от края вес целиком у своей
	vec2 cs = size / grid;
	vec2 g = p / cs - 0.5;
	vec2 c = floor(g);
	vec2 t = clamp((g - c - 0.5) * cs / feather + 0.5, 0.0, 1.0);
	return mix(
		mix(cell_color(c, sw, p, lv), cell_color(c + vec2(1.0, 0.0), sw, p, lv), t.x),
		mix(cell_color(c + vec2(0.0, 1.0), sw, p, lv), cell_color(c + vec2(1.0), sw, p, lv), t.x), t.y);
}

void fragment() {
	vec2 p = vec2(from_x + UV.x * draw_w, UV.y * size.y);   // точка фона (x от левого края поля, y от верха поля)
	float lv = 0.0;
	float a = 1.0;
	if (river) {
		p = world - origin;
		a = 0.0;
		for (int i = 0; i < lane_n; i++) {
			vec2 dir = vec2(cos(lane_a[i].z), sin(lane_a[i].z));
			vec2 q = world - lane_a[i].xy;
			float hw = lane_a[i].w;
			float along = dot(q, dir) / hw;
			float e = min(along, lane_b[i].x / hw - along);   // к концам полосы река сходит на нет
			float d = max(abs(dot(q, vec2(-dir.y, dir.x))) / hw, 1.3 - e);
			float l = floor(pow(clamp((1.3 - d) / 1.3, 0.0, 1.0), 0.8) * (levels - 1.0) + 0.5);
			if (l > lv) { lv = l; a = lane_b[i].y; }
		}
		if (lv < 0.5) { discard; }               // ступень 0 — обычная земля: не перекрывать соседнюю полосу
	}
	vec3 col = compose(p, false, lv);
	if (swap > 0.0) { col = mix(col, compose(p, true, lv), swap); }
	COLOR = vec4(col, a);
}
"""

var assets
var geom: Dictionary = {}
var grounds := ["", ""]
var swap := 0.0:
	set(v):
		var edge := (v <= 0.0 or v >= 1.0) and v != swap   # дошли до края: смена кончилась — новый вид запечь
		if (absf(v - swap) > 0.001 or edge) and _mat != null:
			_param("swap", v)
			if _live != null:
				_live.queue_redraw()
			if edge:                              # (без порога: последний шаг до 1.0 бывает меньше 0.001)
				_dirty = true
		swap = v
# Широкое окно: фон продолжается за края поля на margin — земля синих влево, красных вправо.
var margin := 0.0:
	set(v):
		if absf(v - margin) > 0.5:
			margin = v
			_apply_margin()
var _mat: ShaderMaterial
var _rmat: ShaderMaterial          # тот же шейдер для реки «Волны» (river = true, тайлы — листы ступеней)
var _river: RiverLayer             # полосы «Волны» — между землёй и впечатанным (камни, магазины поверх)
# Тайлы и листы раскола в гамме земли — общие для всех партий (пересчёт гаммы попиксельно — дорогой, в браузере
# десятки мс): строятся заранее в меню (warm), пока не сменился пакет.
static var _rivers := {}           # земля -> лист ступеней раскола (в гамме земли)
static var _tiles := {}            # земля -> [ImageTexture, размер на экране]
static var _cache_for = null       # для каких ресурсов построены
static var _warm_left = null
var _had_lanes := false
var _rect := Rect2()
var _vp: SubViewport           # здесь шейдер рисует фон один раз (UPDATE_ONCE)
var _stamp: SubViewport        # земля + впечатанное: это и видно на экране
var _copy: Sprite2D            # земля внутри _stamp
var _ground: Node2D            # впечатанное (ground_layer.gd)
var _stamp_left := 0           # сколько кадров ещё обновлять _stamp
var _painter: Quad             # прямоугольник с шейдером внутри _vp
var _live: Quad                # тот же шейдер прямо на экран — только во время «Смены земель»
var _mobs                      # земля мобов поверх фона (mob_land.gd)
var _dirty := true             # запечь заново
var _wait := 0                 # кадров до готовности запечённого (до тех пор — живьём)
var _baked_scale := 0.0


# Полосы «Волны»: прямоугольник вдоль полосы, чуть шире воды (река сходит в трещины по краям);
# что рисовать в каждой точке, шейдер решает сам по всем полосам (униформы lane_a, lane_b).
class RiverLayer extends Node2D:
	const SIDE := 1.35
	const MAX := 8
	var lanes: Array = []
	func _draw() -> void:
		var la := []
		var lb := []
		for ln in lanes.slice(0, MAX):
			la.append(Vector4(float(ln["x"]), float(ln["y"]), float(ln["ang"]), maxf(1.0, float(ln["w"]) / 2.0)))
			lb.append(Vector2(float(ln["len"]), clampf(float(ln["left"]) / 0.6, 0.0, 1.0)))
		la.resize(MAX)
		lb.resize(MAX)
		for i in MAX:
			if la[i] == null:
				la[i] = Vector4.ZERO
				lb[i] = Vector2.ZERO
		var m := material as ShaderMaterial
		m.set_shader_parameter("lane_n", mini(lanes.size(), MAX))
		m.set_shader_parameter("lane_a", la)
		m.set_shader_parameter("lane_b", lb)
		for ln in lanes:
			var length := float(ln["len"])
			var hw := float(ln["w"]) / 2.0
			if length <= 1.0 or hw <= 1.0:
				continue
			var a := float(ln["ang"])
			var dir := Vector2(cos(a), sin(a))
			var side := Vector2(-dir.y, dir.x) * hw * SIDE
			var o := Vector2(ln["x"], ln["y"])
			draw_colored_polygon(PackedVector2Array([o - side, o + dir * length - side, o + dir * length + side,
				o + side]), Color.WHITE)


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
	_rmat = ShaderMaterial.new()
	_rmat.shader = sh
	_rmat.set_shader_parameter("river", true)
	_rmat.set_shader_parameter("levels", float(RIVER_LEVELS))
	var left := float(g.get("left", 0))
	var top := float(g.get("top", 84))
	var w := float(g.get("right", 1000)) - left
	var h := float(g.get("bottom", 724)) - top
	_rect = Rect2(left, top, w, h)
	var half := floorf(w / 2)
	_param("size", Vector2(w, h))
	_param("half_x", half)
	_param("feather", FEATHER)
	_param("bg_color", BG)
	var cob: Texture2D = assets.texture("sprites/tile_cobble.png") if assets != null else null
	if cob == null:                       # в пакете нет тайла — ровные ряды кодом, как раньше
		cob = _cobble_tile()
	_param("cobble", cob)
	_param("cobble_px", float(cob.get_width()))
	_rmat.set_shader_parameter("cobble", _river_sheet(assets, "cobble", cob))
	_rmat.set_shader_parameter("origin", _rect.position)
	var lands := PackedFloat32Array()
	for owner in g.get("lands", []):
		lands.append(OWNERS.get(str(owner), 2.0))
	lands.resize(MAX_CELLS)
	_param("grid", Vector2(float(g.get("cols", 7)), float(g.get("rows", 5))))
	_param("lands", lands)
	_param("stripe", MIXED_STRIPE)
	_param("swap", swap)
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
	_river = RiverLayer.new()
	_river.material = _rmat
	_stamp.add_child(_river)
	_live = Quad.new()
	_live.material = _mat
	_live.show_behind_parent = true
	add_child(_live)
	_mobs = MobLand.new()
	var tm: Array = _tile(assets, "arena")
	_mobs.setup(tm[0], float(tm[0].get_width() * MOB_TILE_SCALE), MOB_RIM)
	_mobs.set_river(_river_sheet(assets, "arena", tm[0]), RIVER_LEVELS)
	add_child(_mobs)
	_apply_margin()


func add_ground(node: Node2D) -> void:
	_ground = node
	_stamp.add_child(node)


# Два кадра подряд: в первом узел мог ещё не успеть перерисоваться.
func restamp() -> void:
	_stamp_left = 2


func ready_made() -> bool:
	return _vp != null and not _live.visible


# Земли клеток поменялись (приключение: своя земля уровня — клетки own из меты, сетка cols × rows).
var _cells_key := ""
func set_cells(cols: int, rows: int, owners: Array) -> void:
	var key := "%d:%d:%s" % [cols, rows, str(owners)]
	if key == _cells_key:
		return
	_cells_key = key
	var lands := PackedFloat32Array()
	for owner in owners:
		lands.append(OWNERS.get(str(owner), 2.0))
	lands.resize(MAX_CELLS)
	_param("grid", Vector2(float(cols), float(rows)))
	_param("lands", lands)
	_dirty = true


func set_grounds(blue: String, red: String) -> void:
	if grounds[0] == blue and grounds[1] == red:
		return
	grounds = [blue, red]
	var tb: Array = _tile(assets, blue)
	var tr: Array = _tile(assets, red)
	_param("blue_px", tb[1])
	_param("red_px", tr[1])
	_mat.set_shader_parameter("tile_blue", tb[0])
	_mat.set_shader_parameter("tile_red", tr[0])
	_rmat.set_shader_parameter("tile_blue", _river_sheet(assets, blue, tb[0]))
	_rmat.set_shader_parameter("tile_red", _river_sheet(assets, red, tr[0]))
	_dirty = true


# Полосы «Волны» из снимка (lanes). Пока они есть — впечатанное перерисовывается каждый кадр.
func set_lanes(lanes: Array) -> void:
	if _river == null or (lanes.is_empty() and not _had_lanes):
		return
	_had_lanes = not lanes.is_empty()
	_river.lanes = lanes
	if _mobs != null:
		_mobs.set_lanes(lanes)
	_river.queue_redraw()
	_stamp_left = maxi(_stamp_left, 1)


func set_mob_land(blobs: Array) -> void:
	if _mobs != null:
		_mobs.set_blobs(blobs, _area())


func _apply_margin() -> void:
	if _mat == null:
		return
	_param("from_x", -margin)
	_param("draw_w", _rect.size.x + 2 * margin)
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
	for n in [_ground, _river]:              # координаты поля -> точки картинки
		if n != null:
			n.scale = Vector2(_vp.size) / area.size
			n.position = -area.position * n.scale
	_wait = 4                                # два кадра — земля, два — впечатать остальное; пока — живьём
	_live.visible = true


func _draw() -> void:
	if _vp == null or _live.visible:
		return
	draw_texture_rect(_stamp.get_texture(), _area(), false)


func _param(n: String, v) -> void:
	_mat.set_shader_parameter(n, v)
	if _rmat != null:
		_rmat.set_shader_parameter(n, v)


# Лист ступеней раскола земли (sprites/river_<земля>.png) — в гамме той же земли, что и её тайл.
# Нет листа — все ступени — сам тайл (река не видна, только рябь и льдины кодом).
static func _river_sheet(assets, name: String, tile: Texture2D) -> Texture2D:
	_check_cache(assets)
	if _rivers.has(name):
		return _rivers[name]
	var t0 := Time.get_ticks_usec()
	var tex: Texture2D = assets.texture("sprites/river_%s.png" % name) if assets != null else null
	var img: Image
	if tex != null and tex.get_height() == tex.get_width() * RIVER_LEVELS:
		img = tex.get_image().duplicate()
		if img.is_compressed():
			img.decompress()
		img.convert(Image.FORMAT_RGBA8)
		if name != "cobble":
			_tone(img, name)
	else:
		var one: Image = tile.get_image()
		img = Image.create_empty(one.get_width(), one.get_height() * RIVER_LEVELS, false, one.get_format())
		for i in RIVER_LEVELS:
			img.blit_rect(one, Rect2i(Vector2i.ZERO, one.get_size()), Vector2i(0, i * one.get_height()))
	_rivers[name] = ImageTexture.create_from_image(img)
	Perf.loaded("river " + name, Time.get_ticks_usec() - t0)
	return _rivers[name]


# Тайл земли в общей гамме (нуар: меньше цвета, ярче; у air и ash — своя гамма). На экране — во столько раз
# крупнее, чтобы быть не мельче TILE_PX (пиксели остаются квадратными: фильтр «ближайший»).
static func _check_cache(assets) -> void:
	if not is_same(_cache_for, assets):
		_cache_for = assets
		_rivers = {}
		_tiles = {}
		_warm_left = null


# Построить заранее ещё один тайл или лист раскола (зовёт main.gd в меню); false — всё готово.
static func warm(assets) -> bool:
	if assets == null:
		return false
	_check_cache(assets)
	if _warm_left == null:
		_warm_left = []
		for land in ["arena", "air", "ash", "grass", "ice", "lava", "light", "neutral", "cobble"]:
			_warm_left.append(land)
	while not _warm_left.is_empty():
		var land: String = _warm_left.pop_front()
		if _rivers.has(land):
			continue
		if land == "cobble":
			var cob: Texture2D = assets.texture("sprites/tile_cobble.png")
			_river_sheet(assets, land, cob if cob != null else _cobble_tile())
		else:
			_river_sheet(assets, land, _tile(assets, land)[0])
		break
	return not _warm_left.is_empty()


static func _tile(assets, name: String) -> Array:
	_check_cache(assets)
	if _tiles.has(name):
		return _tiles[name]
	var t0 := Time.get_ticks_usec()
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
	_tone(img, name)
	var k := maxi(TILE_SCALE, TILE_PX / maxi(1, img.get_width()))
	_tiles[name] = [ImageTexture.create_from_image(img), float(img.get_width() * k)]
	Perf.loaded("tile " + name, Time.get_ticks_usec() - t0)
	return _tiles[name]


static func _tone(img: Image, name: String) -> void:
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
