# Спрайты поля из листов assets/units/ (их делает tools/unit_images.py тем же кодом, что у pygame-клиента):
# маги, мобы, деревья, камни, магазины. Кадры выбираются как в duel/render.py (walk_dir_frame, mob_dir_frame).
extends RefCounted

const SPRITE_TO_HITBOX := 1.15        # спрайт чуть больше круга попадания (sprites.SPRITE_TO_HITBOX)
const AIM_HOLD := 0.5                 # после выстрела/удара маг ещё столько секунд смотрит к прицелу
const DIR_WALK_FPS := 5.0             # шаг мага: два кадра по очереди
const MOB_STILL := 0.2                # моб не двигался дольше — стоит
const MOB_TURN := 1.25                # смена оси моба — только если по новой оси заметно больше
const SHADOW := Color(0, 0, 0, 110.0 / 255.0)

var assets
var info := {}                         # units.json
var _aim_until := {}                   # маг -> [до какого времени, угол в градусах]
var _last_dir := {}                    # маг -> угол
var _mob_dir := {}                     # моб -> [x, y, когда сдвинулся, направление 0..3]


func _init(a) -> void:
	assets = a
	var path: String = a.dir + "units/units.json" if a != null else ""
	if path != "" and FileAccess.file_exists(path):
		info = JSON.parse_string(FileAccess.get_file_as_string(path))


func has(name: String) -> bool:
	return info.has(name)


# Кадр листа как прямоугольник текстуры; variant: "" — как есть, "_edge" — с контуром, "_white" — силуэт.
func _region(name: String, frame: String, variant: String) -> Array:
	var e: Dictionary = info[name]
	var frames: Dictionary = e["frames"]
	var i: int = int(frames.get(frame, frames.get("idle", frames.values()[0])))
	var cell: int = int(e.get("edge_cell", e["cell"])) if variant == "_edge" else int(e["cell"])
	var cols: int = int(e["cols"])
	return [assets.texture("units/%s%s.png" % [name, variant]), Rect2((i % cols) * cell, (i / cols) * cell, cell, cell)]


# Существо по центру круга попадания r (как sprites.draw_unit). edge — маг: тень под ногами и контур.
func draw_unit(ci: CanvasItem, name: String, center: Vector2, r: float, frame: String,
		white := false, edge := false, flip := false, tint := Color.WHITE) -> void:
	if not info.has(name):
		ci.draw_circle(center, r, Color(0.6, 0.6, 0.6))
		return
	var e: Dictionary = info[name]
	var size := float(roundi(roundi(r * 2.0 * SPRITE_TO_HITBOX) * float(e["scale"])))
	if edge:
		var sw := maxf(4, roundf(size / float(e["scale"]) * 0.6))
		var sh := maxf(2, roundf(size / float(e["scale"]) * 0.2))
		var base := roundi(r * 2.0 * SPRITE_TO_HITBOX)
		_ellipse(ci, center + Vector2(0, base * 0.42), sw * 0.5, sh * 0.5, SHADOW)
	var variant := "_white" if white else ("_edge" if edge else "")
	var reg := _region(name, frame, variant)
	if reg[0] == null:
		return
	var px := size / float(e["cell"])                        # пикселей экрана на пиксель спрайта
	var full: float = reg[1].size.x * px
	var rect := Rect2(center - Vector2(full, full) / 2.0, Vector2(full, full))
	if flip:
		rect = Rect2(rect.position + Vector2(full, 0), Vector2(-full, full))
	ci.draw_texture_rect_region(reg[0], rect, reg[1], tint)


func _ellipse(ci: CanvasItem, c: Vector2, rx: float, ry: float, color: Color) -> void:
	var pts := PackedVector2Array()
	for i in 24:
		var a := TAU * i / 24.0
		pts.append(c + Vector2(cos(a) * rx, sin(a) * ry))
	ci.draw_colored_polygon(pts, color)


# Один кадр (дерево, камень, магазин): левый верхний угол at, размер size (0 — как в файле).
func draw_single(ci: CanvasItem, name: String, at: Vector2, size := Vector2.ZERO, alpha := 1.0) -> void:
	var tex = assets.texture("units/%s.png" % name) if info.has(name) else null
	if tex == null:
		return
	ci.draw_texture_rect(tex, Rect2(at, tex.get_size() if size == Vector2.ZERO else size), false, Color(1, 1, 1, alpha))


func image_size(name: String) -> Vector2:
	var tex = assets.texture("units/%s.png" % name) if info.has(name) else null
	return tex.get_size() if tex != null else Vector2.ZERO


func _frame_exists(name: String, frame: String) -> bool:
	return info.has(name) and info[name]["frames"].has(frame)


# Кадр направления мага (render.walk_dir_frame + шаг): выстрел и удар — к прицелу (ещё AIM_HOLD с), идёт вбок —
# влево/вправо, вверх-вниз — вверх/вниз, стоит — на ближайшего противника, иначе последнее направление.
func mage_frame(name: String, p: Dictionary, time: float) -> String:
	var pid := str(p["id"])
	var ang := 0.0
	var aim = p.get("aim")
	if aim != null and (float(p.get("shot", 0)) > 0 or float(p.get("melee_flash", 0)) > 0):
		ang = fposmod(rad_to_deg(aim), 360.0)
		_aim_until[pid] = [time + AIM_HOLD, ang]
		return _with_walk(name, p, _dir(ang), time)
	var held: Array = _aim_until.get(pid, [-1.0, 0.0])
	if time < held[0] - AIM_HOLD - 0.01:
		_aim_until.erase(pid)
	elif time < held[0]:
		return _with_walk(name, p, _dir(held[1]), time)
	var mx: float = float(p.get("mx", 0))
	var my: float = float(p.get("my", 0))
	if mx != 0:
		ang = 0.0 if mx > 0 else 180.0
	elif my != 0:
		ang = 90.0 if my > 0 else 270.0
	elif p.get("foe_at") is Array:
		var f: Array = p["foe_at"]
		ang = fposmod(rad_to_deg(atan2(f[1] - p["y"], f[0] - p["x"])), 360.0)
	else:
		ang = _last_dir.get(pid, 0.0 if str(p.get("team", "blue")) == "blue" else 180.0)
	_last_dir[pid] = ang
	return _with_walk(name, p, _dir(ang), time)


func _dir(ang: float) -> String:
	return "dir%d" % (roundi(ang / 90.0) % 4)


func _with_walk(name: String, p: Dictionary, frame: String, time: float) -> String:
	if p.get("moving") and _frame_exists(name, frame + "_walk1"):
		return "%s_walk%d" % [frame, int(time * DIR_WALK_FPS) % 2 + 1]
	return frame


# Моб (render.mob_dir_frame): направление и шаг — по сдвигу между кадрами; замах — к цели; стрелок — к цели.
func mob_frame(name: String, m: Dictionary, time: float) -> String:
	var key := str(m.get("id", ""))
	var x: float = m["x"]
	var y: float = m["y"]
	var prev: Array = _mob_dir.get(key, [x, y, -1.0, 0])
	var dx: float = x - prev[0]
	var dy: float = y - prev[1]
	var moved_at: float = prev[2]
	var d: int = prev[3]
	if Vector2(dx, dy).length() > 40:
		dx = 0
		dy = 0
	if Vector2(dx, dy).length() > 0.3:
		moved_at = time
		if absf(dx) > absf(dy) * MOB_TURN:
			d = 0 if dx > 0 else 2
		elif absf(dy) > absf(dx) * MOB_TURN:
			d = 1 if dy > 0 else 3
	if (float(m.get("windup", 0)) > 0 or float(m.get("swing", 0)) > 0) and m.get("swing_dir") != null:
		d = roundi(fposmod(rad_to_deg(m["swing_dir"]), 360.0) / 90.0) % 4
	elif m.get("aim") != null:
		d = roundi(fposmod(rad_to_deg(m["aim"]), 360.0) / 90.0) % 4
	_mob_dir[key] = [x, y, moved_at, d]
	if time - moved_at < MOB_STILL and info.has(name):
		var steps := 0
		while _frame_exists(name, "dir%d_walk%d" % [d, steps + 1]):
			steps += 1
		if steps:
			return "dir%d_walk%d" % [d, int(time * float(info[name].get("walk_fps", 10))) % steps + 1]
	return "dir%d" % d
