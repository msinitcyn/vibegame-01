# Спрайты поля из листов, которые клиент собирает сам (sheets.gd): маги, мобы, деревья, камни, магазины. Кадры выбираются как в duel/render.py (walk_dir_frame, mob_dir_frame).
extends RefCounted

const Sheets = preload("res://scripts/render/sheets.gd")
const SPRITE_TO_HITBOX := 1.15        # спрайт чуть больше круга попадания (sprites.SPRITE_TO_HITBOX)
const AIM_HOLD := 0.5                 # после выстрела/удара маг ещё столько секунд смотрит к прицелу
const CAST_FRAMES := 4               # кадров каста у мага (dirN_cast1…4), крутятся, пока идёт каст
const CAST_FPS := 8.0
const MELEE_FRAMES := 4              # кадров удара посохом у мага (dirN_melee1…4 в mage3d.json)
const DIR_WALK_FPS := 5.0             # шаг мага: два кадра по очереди
const MOB_STILL := 0.2                # моб не двигался дольше — стоит
const MOB_TURN := 1.25                # смена оси моба — только если по новой оси заметно больше
const SHADOW := Color(0, 0, 0, 110.0 / 255.0)

var assets
var sheets                             # листы (sheets.gd)
var info := {}                         # описание листов: sheets.info
var _params := {}                      # effects/<имя>.json (медведь: run_fps, время превращения)
var _aim_until := {}                   # маг -> [до какого времени, угол в градусах]
var _last_dir := {}                    # маг -> угол
var _mob_dir := {}                     # моб -> [x, y, когда сдвинулся, направление 0..3]
var _bear_face := {}                   # медведь -> куда бежал последним (стоит — так и смотрит)
var _regions := {}                     # "лист|кадр|вариант" -> [текстура, Rect2] (каждый кадр — не пересчитывать)
var _feet_row := {}                    # лист -> нижний непрозрачный ряд первого кадра (где ноги)
var _walk_steps := {}                  # "лист|направление" -> сколько кадров ходьбы у моба; "лист|префикс" -> кадров prefix1…N (_count)


func _init(a) -> void:
	assets = a
	sheets = Sheets.of(a)
	if sheets != null:
		info = sheets.info


# Числа эффекта (effects/<name>.json); нет файла — пусто, берутся значения по умолчанию.
func params(name: String) -> Dictionary:
	if not _params.has(name):
		var data = null
		var raw := PackedByteArray()
		if assets != null:
			raw = assets.bytes("effects/%s.json" % name)
		if raw.size() > 0:
			data = JSON.parse_string(raw.get_string_from_utf8())
		_params[name] = data if data is Dictionary else {}
	return _params[name]


# Значение из конфига пакета (duel/config). Чисел-дублей в клиенте нет: нет ключа — ошибка в журнале, не тихая подмена.
func cfg(key: String):
	var c: Dictionary = assets.content.get("config", {}) if assets != null else {}
	if not c.has(key):
		push_error("нет в конфиге: " + key)
	return c.get(key)


func has(name: String) -> bool:
	return info.has(name)


# Кадр листа как прямоугольник текстуры; variant: "" — как есть, "_edge" — с контуром, "_white" — силуэт.
func _region(name: String, frame: String, variant: String) -> Array:
	var key := name + "|" + frame + "|" + variant
	var hit = _regions.get(key)
	if hit != null:
		return hit
	var e: Dictionary = info[name]
	var frames: Dictionary = e["frames"]
	var i: int = int(frames[frame]) if frames.has(frame) else int(frames.get("idle", frames.values()[0]))
	var cell: int = int(e.get("edge_cell", e["cell"])) if variant == "_edge" else int(e["cell"])
	var cols: int = int(e["cols"])
	var out := [sheets.texture(name, variant), Rect2((i % cols) * cell, (i / cols) * cell, cell, cell)]
	if out[0] != null:                   # текстура ещё не загружена — не запоминать пустое
		_regions[key] = out
	return out


# Существо по центру круга попадания r (как sprites.draw_unit). edge — маг: тень под ногами и контур.
const WADE_DEPTH := 0.24              # в воде скрыта такая доля роста (от ступней)


# Где ноги у нарисованного спрайта (низ первого кадра листа): спрайт больше круга попадания, «центр + r» — выше ног.
# Листа нет — рисуется круг, ноги — низ круга.
func feet(name: String, center: Vector2, r: float) -> Vector2:
	if not info.has(name):
		return center + Vector2(0, r)
	var e: Dictionary = info[name]
	if not _feet_row.has(name):
		var reg := _region(name, str(e["frames"].keys()[0]), "")
		if reg[0] == null:
			return center + Vector2(0, r)
		_feet_row[name] = reg[0].get_image().get_region(Rect2i(reg[1])).get_used_rect().end.y
	var size := float(roundi(roundi(r * 2.0 * SPRITE_TO_HITBOX) * float(e["scale"])))
	return center + Vector2(0, (float(_feet_row[name]) - float(e["cell"]) / 2.0) * size / float(e["cell"]))


func draw_unit(ci: CanvasItem, name: String, center: Vector2, r: float, frame: String,
		white := false, edge := false, flip := false, tint := Color.WHITE, wet := false) -> void:
	if not info.has(name):
		ci.draw_circle(center, r, Color(0.6, 0.6, 0.6))
		return
	var e: Dictionary = info[name]
	var size := float(roundi(roundi(r * 2.0 * SPRITE_TO_HITBOX) * float(e["scale"])))
	if edge and not wet:                  # в воде тени нет
		var sw := maxf(4, roundf(size / float(e["scale"]) * 0.6))
		var sh := maxf(2, roundf(size / float(e["scale"]) * 0.2))
		var base := roundi(r * 2.0 * SPRITE_TO_HITBOX)
		_ellipse(ci, center + Vector2(0, base * 0.42), sw * 0.5, sh * 0.5, SHADOW)
	if frame.ends_with("~"):
		frame = frame.trim_suffix("~")
		flip = not flip
	var variant := "_white" if white else ("_edge" if edge else "")
	var reg := _region(name, frame, variant)
	if reg[0] == null:
		return
	var px := size / float(e["cell"])                        # пикселей экрана на пиксель спрайта
	var full: float = reg[1].size.x * px
	var rect := Rect2(center - Vector2(full, full) / 2.0, Vector2(full, full))
	var src: Rect2 = reg[1]
	if wet:                              # стоит в воде («Волна»): ниже линии воды не видно — ноги срезаны
		var line := waterline(center, r) - rect.position.y
		if line <= 0:
			return
		rect.size.y = minf(rect.size.y, line)
		src.size.y = rect.size.y / px
	if flip:
		rect.size.x = -full              # Godot отражает на месте: левый край остаётся прежним
	ci.draw_texture_rect_region(reg[0], rect, src, tint)


# Линия воды у существа, стоящего в полосе «Волны»: чуть выше ступней (ступни — там же, где тень).
func waterline(center: Vector2, r: float) -> float:
	var base := roundi(r * 2.0 * SPRITE_TO_HITBOX)
	return center.y + base * (0.42 - WADE_DEPTH)


# Существо «в мареве» (fx.mage.haze_blit): полупрозрачное, полоски по 2 пикселя спрайта дрожат синусом.
# Нужно невидимости: маг растворяется и проявляется. amp — размах дрожи в пикселях экрана.
func draw_unit_hazed(ci: CanvasItem, name: String, center: Vector2, r: float, frame: String,
		alpha: float, time: float, amp: float, edge := false, flip := false) -> void:
	if not info.has(name):
		return
	var e: Dictionary = info[name]
	var size := float(roundi(roundi(r * 2.0 * SPRITE_TO_HITBOX) * float(e["scale"])))
	if frame.ends_with("~"):
		frame = frame.trim_suffix("~")
		flip = not flip
	var variant := "_edge" if edge else ""
	var reg := _region(name, frame, variant)
	if reg[0] == null:
		return
	var px := size / float(e["cell"])
	var cell: Vector2 = reg[1].size
	var full: float = cell.x * px
	var left := center.x - full / 2.0
	var top := center.y - full / 2.0
	var tint := Color(1, 1, 1, clampf(alpha, 0, 255) / 255.0)
	var y := 0.0
	while y < cell.y:
		var h := minf(2.0, cell.y - y)
		var dx := roundf(amp * sin(time * 14.0 + y * 0.45))
		var x := left + dx
		var w := full
		if flip:
			w = -full
		var strip := Rect2(reg[1].position + Vector2(0, y), Vector2(cell.x, h))
		ci.draw_texture_rect_region(reg[0], Rect2(Vector2(x, top + y * px), Vector2(w, h * px)), strip, tint)
		y += 2.0


static var _circle := PackedVector2Array()    # круг радиуса 1 — растягивается в тень


func _ellipse(ci: CanvasItem, c: Vector2, rx: float, ry: float, color: Color) -> void:
	if _circle.is_empty():
		for i in 24:
			_circle.append(Vector2.from_angle(TAU * i / 24.0))
	ci.draw_colored_polygon(Transform2D(0.0, Vector2(rx, ry), 0.0, c) * _circle, color)


# Один кадр (дерево, камень, магазин): левый верхний угол at, размер size (0 — как в файле).
func draw_single(ci: CanvasItem, name: String, at: Vector2, size := Vector2.ZERO, alpha := 1.0) -> void:
	var tex = sheets.texture(name) if info.has(name) else null
	if tex == null:
		return
	ci.draw_texture_rect(tex, Rect2(at, tex.get_size() if size == Vector2.ZERO else size), false, Color(1, 1, 1, alpha))


func image_size(name: String) -> Vector2:
	var tex = sheets.texture(name) if info.has(name) else null
	return tex.get_size() if tex != null else Vector2.ZERO


# Правый маг нарисован зеркально: посох в другой руке, чем у левого. Кадр с «~» на конце рисуется отражённым;
# чтобы маг смотрел туда же, для «вправо» берётся отражённый кадр «влево» и наоборот.
static func mirrored(p: Dictionary) -> bool:
	return str(p.get("team", p.get("id", ""))).begins_with("red")


static func side_frame(p: Dictionary, frame: String) -> String:
	if not mirrored(p):
		return frame
	if frame.begins_with("dir0"):
		return "dir2" + frame.substr(4) + "~"
	if frame.begins_with("dir2"):
		return "dir0" + frame.substr(4) + "~"
	return frame + "~"


func _frame_exists(name: String, frame: String) -> bool:
	return info.has(name) and info[name]["frames"].has(frame)


# Кадр направления мага (render.walk_dir_frame + шаг): выстрел и удар — к прицелу (ещё AIM_HOLD с), идёт вбок —
# влево/вправо, вверх-вниз — вверх/вниз, стоит — на ближайшего противника, иначе последнее направление.
func mage_frame(name: String, p: Dictionary, time: float) -> String:
	var pid := str(p["id"])
	var ang := 0.0
	var aim = p.get("aim")
	var melee := float(p.get("melee_flash", 0))
	if aim != null and (float(p.get("shot", 0)) > 0 or melee > 0):
		ang = fposmod(rad_to_deg(aim), 360.0)
		_aim_until[pid] = [time + AIM_HOLD, ang]
		if melee > 0 and _frame_exists(name, _dir(ang) + "_melee1"):     # удар посохом: кадры dirN_melee1…4
			var k := 1.0 - melee / float(cfg("MELEE_FLASH"))
			return side_frame(p, "%s_melee%d" % [_dir(ang), clampi(int(k * MELEE_FRAMES) + 1, 1, MELEE_FRAMES)])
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


# Сколько кадров prefix1…N у листа (считается один раз).
func _count(name: String, prefix: String) -> int:
	var key := name + "|" + prefix
	if not _walk_steps.has(key):
		var n := 0
		while _frame_exists(name, prefix + str(n + 1)):
			n += 1
		_walk_steps[key] = n
	return _walk_steps[key]


# Сколько секунд назад наложен «Страх» (наложили заново — снова с нуля).
static func fear_since(p: Dictionary) -> float:
	var left := float(p.get("effects", {}).get("hexed", 0))
	var full := float(p.get("effects_full", {}).get("hexed", left))
	return maxf(0.0, full - left)


func _dir(ang: float) -> String:
	return "dir%d" % (roundi(ang / 90.0) % 4)


func _with_walk(name: String, p: Dictionary, frame: String, time: float) -> String:
	var eff = p.get("effects")
	if eff is Dictionary and eff.has("hexed") and _frame_exists(name, frame + "_fear1"):   # «Страх» Тьмы: вскрикивает (крик — sfx.gd)
		var k := int(fear_since(p) * float(cfg("FEAR_FPS")))   # кадры подряд один раз, с момента каста
		if k < _count(name, frame + "_fear"):
			return side_frame(p, "%s_fear%d" % [frame, k + 1])
	if p.get("cast") is Dictionary and _frame_exists(name, frame + "_cast1"):   # кастует — кадры каста по кругу
		return side_frame(p, "%s_cast%d" % [frame, int(time * CAST_FPS) % CAST_FRAMES + 1])
	if p.get("moving") and _frame_exists(name, frame + "_walk1"):
		frame = "%s_walk%d" % [frame, int(time * DIR_WALK_FPS) % 2 + 1]
	return side_frame(p, frame)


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
	var frames: Dictionary = info[name]["frames"] if info.has(name) else {}
	var swing := float(m.get("swing", 0))
	if (float(m.get("windup", 0)) > 0 or swing > 0) and m.get("swing_dir") != null and frames.has("atk1"):
		# удар (кадры atk из RD, только вбок): atk1 — замах, остальные — по ходу дуги удара; влево — зеркало
		var flip := "" if cos(float(m["swing_dir"])) >= 0.0 else "~"
		var n := _frame_count(frames, "atk")
		if swing <= 0 or n < 2:
			return "atk1" + flip
		var k := clampf(1.0 - swing / float(cfg("MOB_SWING_TIME")), 0.0, 0.999)
		return "atk%d%s" % [2 + int(k * (n - 1)), flip]
	if time - moved_at < MOB_STILL and info.has(name):
		var skey := name + "|" + str(d)
		var steps: int = _walk_steps.get(skey, -1)
		if steps < 0:                     # сколько кадров ходьбы — один раз на лист и направление
			steps = 0
			while _frame_exists(name, "dir%d_walk%d" % [d, steps + 1]):
				steps += 1
			_walk_steps[skey] = steps
		if steps:
			return "dir%d_walk%d" % [d, int(time * float(info[name].get("walk_fps", 10))) % steps + 1]
	if (d == 0 or d == 2) and frames.has("rest1"):     # стоит вбок — дышит (кадры rest из RD; влево — зеркало)
		var n := _frame_count(frames, "rest")
		var phase := float(hash(key) % 97) / 97.0     # мобы дышат вразнобой
		var i := int(time * float(info[name].get("rest_fps", 6)) + phase * n) % n + 1
		return "rest%d%s" % [i, "" if d == 0 else "~"]
	return "dir%d" % d


# Кадр медведя (render.bear_frame): удар (atk1…, иначе swipe_wind/swipe), бег (вбок run, строго вниз/вверх
# down_run/up_run, если нарисованы) или стоит (смотрит, куда бежал). time — время партии.
func bear_frame(name: String, p: Dictionary, time: float) -> String:
	var frames: Dictionary = info[name]["frames"] if info.has(name) else {}
	if float(p.get("melee_flash", 0)) > 0:
		var k := 1.0 - float(p["melee_flash"]) / float(cfg("MELEE_FLASH"))
		var atk := _frame_count(frames, "atk")
		if atk > 0:
			return "atk%d" % mini(atk, int(k * atk) + 1)
		return "swipe_wind" if k < 0.3 else "swipe"
	var mx := float(p.get("mx", 0))
	var my := float(p.get("my", 0))
	var prefix := "run"
	if mx == 0 and my != 0:
		prefix = "down_run" if my > 0 else "up_run"
		if not frames.has(prefix + "1"):
			prefix = "run"
	if mx != 0 or my != 0:
		_bear_face[str(p["id"])] = prefix
	if p.get("moving"):
		var runs := _frame_count(frames, prefix)
		if runs == 0:
			runs = 4
		return "%s%d" % [prefix, int(time * float(params("bear").get("run_fps", 11))) % runs + 1]
	var idle: String = {"down_run": "idle_down", "up_run": "idle_up"}.get(str(_bear_face.get(str(p["id"]), "")), "idle")
	return idle if frames.has(idle) else "idle"


func _frame_count(frames: Dictionary, prefix: String) -> int:
	var n := 0
	while frames.has("%s%d" % [prefix, n + 1]):
		n += 1
	return n
