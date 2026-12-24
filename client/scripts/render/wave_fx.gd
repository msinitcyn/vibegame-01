# «Волна» фроста: полоса ледяной воды и катящиеся по ней пенные гребни (спрайты — assets/art_src/wave,
# всё движение — кодом: течение, льдины, бурление гребня, брызги и кувыркающийся лёд).
# Полоса ln: {x, y, ang, len, w, left, total}; гребень s: {x, y, ang} — точка фронта.
extends RefCounted

const PX := 3.0                                   # пиксель спрайта на поле — как у тайлов земли (TILE_PX)
const DEEP := Color8(18, 33, 60)                  # вода — 4 цвета палитры (как лёд-земля, но темнее)
const MID := Color8(36, 66, 102)
const ICE := Color8(78, 122, 158)
const FOAM := Color8(158, 204, 222)
const SPRAY := Color8(232, 246, 250)
const FLOW := 34.0                                # течение полосы, пикс/с (льдины плывут по ходу волн)
const FLOE_AREA := 95.0 * 95.0                    # одна льдина на такую площадь — воды больше, чем льда
const FLOES_IN_RIVER := false                     # льдины поверх реки из трещин (выключены на пробу)

var floes: Texture2D                              # лист льдин 16×16 в ряд
var crest: Texture2D                              # пенный гребень (вдоль — поперёк полосы, пена сверху)
var face: Texture2D                               # стенка вала сбоку: пена сверху, тёмная вода снизу (15 строк)
const WALL := 15.0                                # высота вала, пикселей спрайта (вид в три четверти: вверх по экрану)


func _h(i: int, k: int) -> float:
	return fposmod(sin(i * 127.1 + k * 311.7) * 43758.5453, 1.0)


func _snap(v: Vector2) -> Vector2:
	return Vector2(roundf(v.x / PX) * PX, roundf(v.y / PX) * PX)


# Полоса: вдоль — x, поперёк — y (локально); растёт от мага, течёт, к концу тает.
# river — саму воду уже нарисовал фон (река из трещин земли, field_bg.gd): здесь только рябь, льдины, иней.
func lane(ci: CanvasItem, ln: Dictionary, time: float, river := false) -> void:
	var length := float(ln["len"])
	if length <= 1.0:
		return
	var half := float(ln["w"]) / 2.0
	var full := float(ln.get("full", 800.0))
	var k := clampf(float(ln["left"]) / 0.6, 0.0, 1.0)            # последние 0.6 с — тает
	var id := int(ln.get("id", 1))
	ci.draw_set_transform(Vector2(ln["x"], ln["y"]), float(ln["ang"]))
	if not river:
		ci.draw_rect(Rect2(0, -half, length, half * 2), Color(DEEP, 0.92 * k))
	var ripple := Color(1, 1, 1, 0.22 * k) if river else Color(MID, k)
	# рябь: короткие штрихи по течению
	var step := Vector2(14, 6) * PX
	var shift := fmod(time * FLOW, step.x)
	var cols := int(length / step.x) + 2
	var rows := int(half * 2 / step.y)
	for c in cols:
		for r in rows:
			var n := c * 31 + r * 7 + id
			if _h(n, 1) > 0.45:
				continue
			var p := Vector2(c * step.x + shift + _h(n, 2) * step.x * 0.6 - step.x, -half + (r + 0.5) * step.y)
			if p.x < 0 or p.x + 4 * PX > length or (river and absf(p.y) > half * 0.7):
				continue
			ci.draw_rect(Rect2(_snap(p), Vector2((2 + int(_h(n, 3) * 3)) * PX, PX)), ripple)
	# льдины плывут по течению; на ещё не простеленной части их нет
	var n_floes := int(full * half * 2 / FLOE_AREA) if FLOES_IN_RIVER or not river else 0
	for i in n_floes:
		var u := fposmod(_h(i + id, 4) * full + time * FLOW * (0.8 + _h(i, 5) * 0.4), full)
		var v := (_h(i + id, 6) - 0.5) * (half * 2 - 16 * PX) + sin(time * 1.3 + i) * PX
		if u > length - 8 * PX:
			continue
		var idx := int(_h(i, 7) * 12)
		var src := Rect2(idx * 16, 0, 16, 16)
		ci.draw_texture_rect_region(floes, Rect2(_snap(Vector2(u, v) - Vector2(8, 8) * PX), Vector2(16, 16) * PX),
			src, Color(1, 1, 1, k))
	# берега: тонкая ледяная кромка с наплывами (у реки из трещин берегов нет — земля сама расходится)
	for side: float in ([] if river else [-1.0, 1.0]):
		ci.draw_rect(Rect2(0, side * half - (PX if side > 0 else 0.0), length, PX), Color(ICE, k))
		var seg := 0.0
		var j := 0
		while seg < length:
			var w := (3 + int(_h(j + id, 8 + int(side)) * 6)) * PX
			var t := int(_h(j + id, 11 + int(side)) * 3) * PX
			if t > 0:
				var y := side * half - (t if side > 0 else 0.0)
				ci.draw_rect(Rect2(seg, y, minf(w, length - seg), t), Color(FOAM if _h(j, 13) > 0.6 else ICE, k))
			seg += w
			j += 1
	# передний край, пока растёт: намерзает — искры инея
	if length < full - 1.0:
		for i in 10:
			var p := Vector2(length - _h(i, 14) * 6 * PX, (_h(i, 15) - 0.5) * half * 2)
			ci.draw_rect(Rect2(_snap(p), Vector2(PX, PX)), Color(SPRAY if i % 2 else FOAM, 0.9))
	ci.draw_set_transform(Vector2.ZERO)


# Гребень: локально фронт смотрит в +x, вдоль гребня — y. Пена бурлит (столбики гребня прыгают и «текут»),
# впереди — брызги и кувыркающиеся куски льда, сзади — пенный след.
func surge(ci: CanvasItem, s: Dictionary, time: float, width: float = 200.0) -> void:
	var pos := Vector2(s["x"], s["y"])        # точка фронта на воде
	var ang := float(s["ang"])
	var id := int(s.get("id", 1))
	var half := width / 2.0
	var ch := float(crest.get_height())                    # глубина гребня (в пикселях спрайта)
	ci.draw_set_transform(pos, ang)
	# пенный след позади
	for i in 18:
		var y := (_h(i + id, 20) - 0.5) * width
		var back := (ch * 0.6 + _h(i, 21) * 22) * PX
		var l := (3 + int(_h(i, 22) * 6)) * PX
		var a := 0.55 * (1.0 - _h(i, 21))
		ci.draw_rect(Rect2(_snap(Vector2(-back - l, y)), Vector2(l, PX)), Color(FOAM, a))
	# тень вала на воде — под поднятой пеной
	ci.draw_rect(Rect2(-ch * PX * 0.9, -half, ch * PX * 0.9, width), Color(0, 0, 0, 0.28))
	ci.draw_set_transform(Vector2.ZERO)
	var dir := Vector2(cos(ang), sin(ang))
	var across := Vector2(-dir.y, dir.x)
	var wall := roundf(WALL * (0.4 + 0.6 * absf(dir.y)))     # вбок стенку видно сбоку — ниже; на камеру — вся
	var lift := Vector2(0, -wall * PX)
	# стенка вала: столбики от воды вверх, дальние — первыми (ближние к камере их перекрывают)
	var posts := []
	var n_posts := int(width / (2 * PX))
	for i in n_posts:
		var y := -half + (i + 0.5) * width / n_posts
		var g := pos + across * y - dir * ch * PX * 0.45
		posts.append([g.y, i, g])
	posts.sort_custom(func(a, b): return a[0] < b[0])
	var wide := maxf(PX, absf(across.x) * width / n_posts) + PX
	for post in posts:
		var g: Vector2 = post[2]
		var col := fposmod(post[1] * 2.0 + time * 6.0 + id * 11.0, face.get_width() - 1.0)
		var bob := roundf(sin(time * 8.0 + post[1] * 0.9) * 1.2)
		ci.draw_texture_rect_region(face, Rect2(_snap(g + lift - Vector2(wide / 2.0, bob * PX)), Vector2(wide, wall * PX + bob * PX)),
			Rect2(int(col), 0, 1, WALL))
	pos += lift                                   # пена, брызги и лёд — наверху вала
	# гребень столбиками: каждый подпрыгивает по-своему, пена «течёт» вдоль гребня (сдвиг окна в спрайте).
	# Ближний к камере конец гребня продлён вниз на высоту стенки: иначе там торчит голый торец стенки
	# (когда волна идёт вбок — вертикальная палочка под гребнем). Идёт на камеру — продлевать нечего.
	var ext := wall * PX * absf(across.y)
	var y0 := -half - (ext if across.y < 0 else 0.0)
	var y1 := half + (ext if across.y >= 0 else 0.0)
	var cols := int((y1 - y0) / (6 * PX))
	var cw := (y1 - y0) / cols
	var scroll := time * 9.0
	for i in cols:
		var bob := roundf(sin(time * 8.0 + i * 1.7) * 1.4 + sin(time * 13.0 + i * 0.6) * 0.8)
		var sx := fposmod(i * 6.0 + scroll + id * 17.0, crest.get_width() - 6.0)
		var src := Rect2(int(sx), 0, cw / PX, ch)
		var y := y0 + i * cw
		# спрайт: верх (пена) — вперёд; в своей системе гребня рисуем повёрнутым на 90°
		var c := pos + across * (y + cw / 2.0) + dir * (bob * PX - ch * PX / 2.0)
		ci.draw_set_transform(c, ang + PI / 2.0)
		ci.draw_texture_rect_region(crest, Rect2(-cw / 2.0, -ch * PX / 2.0, cw, ch * PX), src)
	ci.draw_set_transform(pos, ang)
	# брызги и пузыри впереди гребня
	for i in 26:
		var ph := fposmod(time * (1.2 + _h(i, 23)) + _h(i + id, 24), 1.0)
		if ph > 0.85:
			continue
		var y := (_h(i + id, 25) - 0.5) * width
		var fwd := (2 + ph * 14) * PX
		var up := sin(ph * PI) * 3 * PX
		var col := SPRAY if i % 3 else FOAM
		ci.draw_rect(Rect2(_snap(Vector2(fwd - up * 0.3, y - up)), Vector2(PX, PX) * (2.0 if i % 5 == 0 else 1.0)), col)
	ci.draw_set_transform(Vector2.ZERO)
	# куски льда кувыркаются на гребне
	for i in 6:
		var ph := fposmod(time * 0.9 + _h(i + id, 26), 1.0)
		var y := (_h(i + id, 27) - 0.5) * (width - 30)
		var hop := sin(ph * PI) * 9 * PX
		var p := pos + across * y + dir * (4 * PX + ph * 6 * PX) - Vector2(0, hop)
		var idx := 6 + int(_h(i, 28) * 6)
		ci.draw_set_transform(_snap(p), time * 5.0 + i)
		ci.draw_texture_rect_region(floes, Rect2(-8, -8, 16, 16), Rect2(idx * 16, 0, 16, 16))
	ci.draw_set_transform(Vector2.ZERO)


# В полосе ли точка (для «ног в воде»).
func in_lane(ln: Dictionary, p: Vector2) -> bool:
	var a := float(ln["ang"])
	var d := p - Vector2(ln["x"], ln["y"])
	var along := d.x * cos(a) + d.y * sin(a)
	var across := -d.x * sin(a) + d.y * cos(a)
	return along >= 0 and along <= float(ln["len"]) and absf(across) <= float(ln["w"]) / 2.0


# Вода у ног: кто стоит в полосе — рябь расходится кольцами по линии воды, у самых ног — пена.
func wade(ci: CanvasItem, at: Vector2, w: float, time: float, seed: int = 0) -> void:
	for i in 2:
		var ph := fposmod(time * 0.9 + i * 0.5 + seed * 0.37, 1.0)
		var rx := w * (0.55 + ph * 0.6)
		ci.draw_set_transform(at, 0.0, Vector2(1.0, 0.38))
		ci.draw_arc(Vector2.ZERO, rx, 0, TAU, 28, Color(FOAM, 0.55 * (1.0 - ph)), PX / 0.38 * 0.5)
	ci.draw_set_transform(at, 0.0, Vector2(1.0, 0.38))
	ci.draw_arc(Vector2.ZERO, w * 0.5, PI * 0.05, PI * 0.95, 12, Color(SPRAY, 0.9), PX * 1.4)
	ci.draw_set_transform(Vector2.ZERO)
