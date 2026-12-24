# Удар посохом: от ног мага до края радиуса удара расходится волна — у каждого героя своя (STYLES).
# Удар бьёт вокруг мага: фронт волны останавливается ровно на радиусе удара, сколько бы его ни растили мечи.
# Кадры самого мага (удар посохом в землю) — в листе mage3d (dirN_melee1…4, units.mage_frame).
# Время волны своё (DUR), дольше вспышки сервера melee_flash: начало ловим по её росту.
# back() — до мага (земля и всё, что за ним), front() — после (частицы перед магом).
extends RefCounted

const DUR := 0.58                       # сколько длится весь удар, с (перезарядка удара — 0.6 с)
const RUN := 0.24                       # за столько фронт волны доходит до края
const WAVES := [[0.0, 1.0], [0.13, 0.7]]   # волны: [задержка, с; яркость] — вторая догоняет первую
const BOLD := 1.4                       # частицы и кольца крупнее
const PX := 3.0                         # пиксель частиц
# герой -> вид волны
const STYLES := {"fire": "fire", "frost": "frost", "light": "light", "wind": "wind", "dark": "dark", "earth": "earth"}

var fx
var claws: Texture2D                    # тьма: 6 когтей в ряд (sprites/claws_dark.png), низ ячейки — основание
var started := {}                       # id мага -> когда начался удар (now)
var last := {}                          # id мага -> прошлое melee_flash


func _init(f, assets) -> void:
	fx = f
	claws = assets.texture("sprites/claws_dark.png") if assets != null else null


func _h(i: int, k: int) -> float:
	return fposmod(sin(i * 127.1 + k * 311.7) * 43758.5453, 1.0)


func _style(p: Dictionary) -> String:
	return str(STYLES.get(str(p.get("hero", "")), ""))


# Своя волна у этого мага? (у шести героев — да; у прочих — общая белая дуга fx.bash)
func owns(p: Dictionary) -> bool:
	return _style(p) != ""


# Каждый кадр: заметить новый удар (melee_flash вырос) и вернуть, сколько прошло с его начала (или -1).
func _age(p: Dictionary, now: float) -> float:
	var id := str(p["id"])
	var m := float(p.get("melee_flash", 0))
	if m > float(last.get(id, 0.0)) + 0.001:
		started[id] = now
	last[id] = m
	return _since(id, now)


func _since(id: String, now: float) -> float:
	if not started.has(id):
		return -1.0
	var age: float = now - float(started[id])
	if age < 0 or age > DUR:
		return -1.0
	return age


func _reach(p: Dictionary, r: float) -> float:
	var gear: Array = p.get("gear", []) if p.get("gear") is Array else []
	return r + float(p.get("reach", fx.cfg("MELEE_RANGE", 22))) + float(fx.cfg("GEAR_REACH", 0)) * gear.count("sword")


func _feet(pos: Vector2, r: float) -> Vector2:
	return pos + Vector2(0, roundi(r * 2.0 * 1.15) * 0.42)      # где ступни (как тень в units.draw_unit)


func _snap(v: Vector2) -> Vector2:
	return Vector2(roundf(v.x / PX) * PX, roundf(v.y / PX) * PX)


func back(ci: CanvasItem, p: Dictionary, pos: Vector2, r: float, now: float) -> void:
	var age := _age(p, now)
	if age >= 0:
		_waves(ci, p, pos, r, age, true)


func front(ci: CanvasItem, p: Dictionary, pos: Vector2, r: float, now: float) -> void:
	var age := _since(str(p["id"]), now)
	if age >= 0:
		_waves(ci, p, pos, r, age, false)


func _waves(ci: CanvasItem, p: Dictionary, pos: Vector2, r: float, age: float, behind: bool) -> void:
	var life := DUR - float(WAVES[-1][0])                          # каждая волна живёт одинаково
	for w in WAVES.size():
		var a: float = age - float(WAVES[w][0])
		if a >= 0 and a <= life:
			_wave(ci, p, pos, r, a, behind, float(WAVES[w][1]), life, w)


# Волна: k — где фронт (0…1 радиуса), fade — гаснет к концу. behind — рисуем то, что за магом (выше ног).
func _wave(ci: CanvasItem, p: Dictionary, pos: Vector2, r: float, age: float, behind: bool,
		bright: float, life: float, w: int) -> void:
	var o := _feet(pos, r)
	var R := _reach(p, r)
	var k := 1.0 - pow(1.0 - minf(1.0, age / RUN), 2.0)           # быстро вначале, тормозит у края
	var fade := (1.0 - maxf(0.0, (age - RUN) / (life - RUN))) * bright
	var rr := R * k
	var id := str(p["id"]).hash() % 97 + w * 31                    # у второй волны частицы в других местах
	var n := maxi(10, int(TAU * R / 11.0))                         # частиц по краю — по длине края
	match _style(p):
		"fire":
			if behind:
				ci.draw_arc(o, rr, 0, TAU, 48, Color8(255, 120, 30, int(150 * fade)), 3.0 * BOLD)
			for i in n:
				var a := TAU * i / n + _h(i + id, 1) * 0.3
				var at := o + Vector2(cos(a), sin(a)) * rr
				if (at.y < o.y) != behind:
					continue
				var hgt := (4 + _h(i, 2) * 6) * PX * fade * (0.6 + 0.4 * sin(age * 40.0 + i))
				var col := Color8(255, 220, 90) if _h(i, 3) > 0.6 else Color8(255, 120, 30)
				ci.draw_rect(Rect2(_snap(at - Vector2(PX, hgt)), Vector2(PX * 2, hgt)), Color(col, 0.9 * fade))
				var ember := at - Vector2(0, (6 + age * 60.0 * (0.5 + _h(i, 4))) * PX * 0.5)
				ci.draw_rect(Rect2(_snap(ember), Vector2(PX, PX)), Color8(255, 200, 80, int(220 * fade)))
		"frost":
			if behind:
				ci.draw_arc(o, rr, 0, TAU, 48, Color8(200, 240, 255, int(170 * fade)), 2.0 * BOLD)
				ci.draw_arc(o, rr * 0.8, 0, TAU, 40, Color8(150, 210, 240, int(90 * fade)), 2.0 * BOLD)
			for i in n:
				var a := TAU * i / n + _h(i + id, 1) * 0.25
				var dir := Vector2(cos(a), sin(a))
				var at := o + dir * rr
				if (at.y < o.y) != behind:
					continue
				var s := (3 + _h(i, 2) * 4) * PX * fade
				if s < 1.0:
					continue
				var up := (dir * 0.6 - Vector2(0, 1)).normalized()      # осколок торчит наружу и вверх
				var side := Vector2(-up.y, up.x)                         # основание — поперёк осколка
				var c := Color8(210, 245, 255, int(230 * fade))
				ci.draw_primitive(PackedVector2Array([at - side * PX, at + up * s, at + side * PX]),
					PackedColorArray([c, c, c]), PackedVector2Array())
		"light":
			if behind:
				ci.draw_arc(o, rr, 0, TAU, 48, Color8(255, 230, 130, int(200 * fade)), 3.0 * BOLD)
				ci.draw_arc(o, rr - 3, 0, TAU, 48, Color8(255, 250, 210, int(140 * fade)), 1.0 * BOLD)
			for i in int(n * 0.6):
				var a := TAU * _h(i + id, 1)
				var at := o + Vector2(cos(a), sin(a)) * rr * (0.7 + 0.3 * _h(i, 2))
				if (at.y < o.y) != behind:
					continue
				var tw := absf(sin(age * 25.0 + i * 1.7))               # звёздочка мерцает
				var s := roundf((1 + tw * 2) * fade) * PX
				var c := Color8(255, 250, 200, int(255 * fade))
				ci.draw_rect(Rect2(_snap(at) - Vector2(s, PX / 2), Vector2(s * 2, PX)), c)
				ci.draw_rect(Rect2(_snap(at) - Vector2(PX / 2, s), Vector2(PX, s * 2)), c)
		"wind":
			if not behind:
				for j in 3:                                              # закрученные дуги вихря
					var start := age * 14.0 + j * TAU / 3.0
					ci.draw_arc(o, rr * (0.75 + 0.1 * j), start, start + 1.6, 16,
						Color8(220, 255, 235, int(200 * fade)), 2.0)
			for i in int(n * 0.5):
				var a := TAU * _h(i + id, 1) + age * 10.0
				var at := o + Vector2(cos(a), sin(a)) * rr
				if (at.y < o.y) != behind:
					continue
				var t := Vector2(-sin(a), cos(a)) * 5 * PX                # чёрточки по касательной
				ci.draw_line(_snap(at), _snap(at + t), Color8(240, 255, 245, int(180 * fade)), PX)
		"dark":
			if behind:
				ci.draw_arc(o, rr, 0, TAU, 48, Color8(40, 10, 60, int(170 * fade)), 6.0 * BOLD)
				ci.draw_arc(o, rr, 0, TAU, 48, Color8(140, 70, 190, int(200 * fade)), 2.0 * BOLD)
			if claws != null:                                            # на фронте выскакивают маленькие когти
				var cw := claws.get_width() / 6.0
				var ch := float(claws.get_height())
				for i in int(n * 0.6):
					var a := TAU * i / int(n * 0.6) + 0.3
					var at := o + Vector2(cos(a), sin(a)) * rr
					if (at.y < o.y) != behind:
						continue
					var up := sin(minf(1.0, age / life) * PI)
					var sc := 0.32 * r / 14.0
					var vis := ch * sc * up
					if vis < 1.0:
						continue
					var idx := int(_h(i + id, 6) * 6.0) % 6
					var dst := Rect2(at.x - cw * sc / 2.0, at.y - vis, cw * sc, vis)
					if cos(a) < 0:
						dst.position.x += cw * sc
						dst.size.x = -cw * sc
					ci.draw_texture_rect_region(claws, dst, Rect2(idx * cw, 0, cw, ch * up), Color(1, 1, 1, fade))
		"earth":
			if behind:
				ci.draw_arc(o, rr, 0, TAU, 48, Color8(150, 120, 80, int(160 * fade)), 4.0 * BOLD)
				for i in 6:                                              # трещины от ног
					var a := TAU * _h(i + id, 7)
					var d := Vector2(cos(a), sin(a))
					ci.draw_line(o + d * 4, o + d * rr * 0.7, Color8(60, 45, 30, int(160 * fade)), PX)
			for i in n:
				var a := TAU * i / n + _h(i + id, 1) * 0.4
				var at := o + Vector2(cos(a), sin(a)) * rr
				if (at.y < o.y) != behind:
					continue
				var hop := sin(minf(1.0, age / (life * 0.8)) * PI) * (3 + _h(i, 2) * 5) * PX   # камешек подпрыгнул
				var col := Color8(130, 125, 115) if _h(i, 3) > 0.5 else Color8(170, 140, 100)
				ci.draw_rect(Rect2(_snap(at - Vector2(0, hop)), Vector2(PX * 2, PX * 2) if _h(i, 4) > 0.7 else Vector2(PX, PX)),
					Color(col, fade))
