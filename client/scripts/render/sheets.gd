# Листы спрайтов поля — собирает сам клиент из исходных картинок пакета (sprites/*.png и их .json), как
# старый клиент (duel/sprites.py): маг — общая модель mage3d, глаза (mage3d_eyes.json) и перекраска под героя
# (mage3d_palettes.json); у магов — тёмный контур в пиксель, у всех — белый силуэт (вспышка от попадания);
# деревья и камни — приглушённые; магазин — навес в цвет героя. Готовых листов в пакете нет.
#
#   var sh = Sheets.of(assets)        # один на пакет
#   sh.info[name]                     # {"cell", "cols", "frames": {кадр: номер}, "scale", "walk_fps",
#                                     #  "edge_cell" (у магов), "h", "base" (у деревьев)}
#   sh.texture(name, "")              # лист: "" — как есть, "_edge" — с контуром, "_white" — силуэт
#
# Лист строится при первом запросе (у партии — только её герои), дальше берётся из памяти.
# Кадры в листе — по строкам, не больше COLS в строке, клетка cell×cell (с контуром — на 2 пикселя шире).
extends RefCounted

const COLS := 8
const MODEL := "mage3d"                     # общая модель мага: 16 направлений, шаг
const UNIT_EDGE := Color8(12, 12, 18)       # контур мага (sprites.UNIT_EDGE); у иных героев свой — SPRITE_GLOW
const EDGE_ALPHA := 200
const MOBS := ["mob_weak_melee", "mob_weak_ranged", "mob_medium_melee", "mob_medium_ranged",
	"mob_strong_melee", "mob_strong_ranged"]
const GROUNDS := ["air", "ash", "grass", "ice", "lava", "light", "neutral"]
const TREE_SATURATION := 0.85              # деревья и камни приглушены (sprites.TREE_SATURATION, TREE_BRIGHTNESS)
const TREE_BRIGHTNESS := 0.95
const SHOP_AWNING := "#983e34"             # навес магазина в shop_building.png — перекрашивается в цвет героя
const SHOP_NEUTRAL := "#6a6a76"
const SINGLES := ["eagle", "blackhole", "treant"]

var _assets_ref: WeakRef                    # пакет держит листы (метаданные) — листы держат его слабо, без круга ссылок
var assets:
	get:
		return _assets_ref.get_ref() if _assets_ref != null else null
var info := {}
var _src := {}                              # имя -> как строить: {"kind", ...}
var _tex := {}                              # "имя+вариант" -> Texture2D


static func of(a) -> RefCounted:
	if a == null:
		return null
	if not a.has_meta("sheets"):
		a.set_meta("sheets", load("res://scripts/render/sheets.gd").new(a))
	return a.get_meta("sheets")


func _init(a) -> void:
	_assets_ref = weakref(a)
	var cfg: Dictionary = a.content.get("config", {})
	var heroes: Dictionary = cfg.get("HERO_SPRITE", {})
	var glow: Dictionary = cfg.get("SPRITE_GLOW", {})
	var model := _json("sprites/%s.json" % MODEL)
	var palettes := _json("sprites/%s_palettes.json" % MODEL)
	for hero in heroes:
		var name := str(heroes[hero])
		var g = glow.get(name)
		var edge := Color8(int(g[0]), int(g[1]), int(g[2])) if g is Array else UNIT_EDGE
		if not model.is_empty():
			_sheet(name, MODEL, model, {"palette": palettes.get(hero, {}), "eyes": true, "edge": edge})
		var bear := "bear_" + str(hero)
		var bm := _json("sprites/%s.json" % bear)
		if not bm.is_empty():
			_sheet(bear, bear, bm, {})
	for m in MOBS:
		var mm := _json("sprites/%s.json" % m)
		if not mm.is_empty():
			_sheet(m, m, mm, {})
	# мобы-варианты без своего листа (MOB_VARIANTS): модель другого моба, оттенок повёрнут, размер свой
	var variants: Dictionary = cfg.get("MOB_VARIANTS", {})
	for m in variants:
		if info.has(m) or not variants[m] is Array:
			continue
		var model_name := str(variants[m][0])
		var look: Dictionary = variants[m][1]
		var vm := _json("sprites/%s.json" % model_name)
		if not vm.is_empty():
			var meta := vm.duplicate()
			meta["scale"] = float(vm.get("scale", 1.0)) * float(look.get("scale", 1.0))
			_sheet(m, model_name, meta, {"hue": float(look.get("hue", 0))})
	for s in SINGLES:
		_single(s, {"kind": "plain", "file": s})
	_single("treant_white", {"kind": "plain", "file": "treant", "white": true})
	for ground in GROUNDS:
		for prefix in ["tree", "tree2", "rock"]:
			var file := "%s_%s" % [prefix, ground]
			if assets.texture("sprites/%s.png" % file) == null:
				file = "%s_neutral" % prefix
			_single("%s_%s" % [prefix, ground], {"kind": "tree", "file": file})
	var edges: Dictionary = cfg.get("HERO_EDGE", {})
	for hero in heroes:
		var e = edges.get(hero)
		_single("shop_" + str(hero), {"kind": "shop", "file": "shop_building", "to": str(e[0]) if e is Array else SHOP_NEUTRAL})
	_single("shop_neutral", {"kind": "shop", "file": "shop_building", "to": SHOP_NEUTRAL})


func has(name: String) -> bool:
	return info.has(name)


func texture(name: String, variant := "") -> Texture2D:
	var key := name + variant
	if not _tex.has(key):
		_tex[key] = _build(name, variant)
	return _tex[key]


# --- описание листов (без пикселей) ---

func _sheet(name: String, file: String, meta: Dictionary, how: Dictionary) -> void:
	var frames: Dictionary = meta.get("frames", {})
	var cell := int(meta.get("size", 32))
	var index := {}
	var i := 0
	for f in frames:
		index[f] = i
		i += 1
	var e := {"cell": cell, "cols": mini(frames.size(), COLS), "frames": index,
		"scale": snappedf(cell / 32.0 * float(meta.get("scale", 1.0)), 0.0001),
		"walk_fps": float(meta.get("walk_fps", 10))}
	if how.has("edge"):
		e["edge_cell"] = cell + 2
	info[name] = e
	_src[name] = how.merged({"kind": "sheet", "file": file, "meta": meta})


func _single(name: String, how: Dictionary) -> void:
	var tex: Texture2D = assets.texture("sprites/%s.png" % how["file"])
	if tex == null:
		return
	var e := {"cell": int(tex.get_width()), "h": int(tex.get_height()), "cols": 1, "frames": {"idle": 0}}
	if how["kind"] == "tree":                  # строка основания (низ непрозрачного) — для сортировки и тени
		var img := _image("sprites/%s.png" % how["file"])
		e["base"] = img.get_used_rect().end.y if img != null else tex.get_height()
	info[name] = e
	_src[name] = how


# --- пиксели ---

func _build(name: String, variant: String) -> Texture2D:
	var how: Dictionary = _src.get(name, {})
	if how.is_empty():
		return null
	var img: Image
	match how["kind"]:
		"sheet":
			img = _sheet_image(how, variant)
		"plain":
			img = _image("sprites/%s.png" % how["file"])
			if img != null and (how.get("white") == true or variant == "_white"):
				img = _white(img)
		"tree":
			img = _image("sprites/%s.png" % how["file"])
			if img != null:
				_noir(img)
		"shop":
			img = _image("sprites/%s.png" % how["file"])
			if img != null:
				_recolor(img, {SHOP_AWNING: how["to"]})
	return ImageTexture.create_from_image(img) if img != null else null


# Лист кадров по строкам из клеток источника (кадр — [столбец, строка] в .json): глаза, перекраска,
# потом контур или силуэт.
func _sheet_image(how: Dictionary, variant: String) -> Image:
	var src := _image("sprites/%s.png" % how["file"])
	if src == null:
		return null
	var meta: Dictionary = how["meta"]
	var n := int(meta.get("size", 32))
	if how.get("eyes") == true:
		_eyes(src, how["file"])
	if float(how.get("hue", 0)) != 0:
		_hue(src, float(how["hue"]))
	var pal: Dictionary = how.get("palette", {})
	if not pal.is_empty():
		_recolor(src, pal)
	var frames: Dictionary = meta.get("frames", {})
	var cols := mini(frames.size(), COLS)
	var rows := (frames.size() + cols - 1) / cols
	var cell := n + 2 if variant == "_edge" else n
	var out := Image.create_empty(cols * cell, rows * cell, false, Image.FORMAT_RGBA8)
	var i := 0
	for f in frames:
		var cr: Array = frames[f]
		var frame := src.get_region(Rect2i(int(cr[0]) * n, int(cr[1]) * n, n, n))
		if variant == "_edge":
			frame = _edged(frame, how.get("edge", UNIT_EDGE))
		elif variant == "_white":
			frame = _white(frame)
		out.blit_rect(frame, Rect2i(Vector2i.ZERO, frame.get_size()), Vector2i((i % cols) * cell, (i / cols) * cell))
		i += 1
	return out


# Глаза модели (tools/mage_eyes.py): пиксели [x, y, "#цвет"] по всему листу; ставятся до перекраски.
func _eyes(img: Image, file: String) -> void:
	for px in _json("sprites/%s_eyes.json" % file).get("pixels", []):
		var c := img.get_pixel(int(px[0]), int(px[1]))
		if c.a > 0:
			var rgb := Color.html(str(px[2]))
			img.set_pixel(int(px[0]), int(px[1]), Color(rgb.r, rgb.g, rgb.b, c.a))


# Замена цветов {"#было": "#стало"} у непрозрачных пикселей (sprites.recolor); прозрачность сохраняется.
static func _recolor(img: Image, palette: Dictionary) -> void:
	var swap := {}
	for k in palette:
		var a := Color.html(str(k))
		var b := Color.html(str(palette[k]))
		swap[(a.r8 << 16) | (a.g8 << 8) | a.b8] = PackedByteArray([b.r8, b.g8, b.b8])
	var d := img.get_data()
	for i in range(0, d.size(), 4):
		if d[i + 3] == 0:
			continue
		var to = swap.get((d[i] << 16) | (d[i + 1] << 8) | d[i + 2])
		if to != null:
			d[i] = to[0]
			d[i + 1] = to[1]
			d[i + 2] = to[2]
	img.set_data(img.get_width(), img.get_height(), false, Image.FORMAT_RGBA8, d)


# Поворот оттенка непрозрачных пикселей на deg градусов (sprites.recolor с ключом "hue").
static func _hue(img: Image, deg: float) -> void:
	for y in img.get_height():
		for x in img.get_width():
			var c := img.get_pixel(x, y)
			if c.a > 0:
				img.set_pixel(x, y, Color.from_hsv(fposmod(c.h + deg / 360.0, 1.0), c.s, c.v, c.a))


# Нуар деревьев и камней: меньше цвета, чуть темнее (sprites.noir).
static func _noir(img: Image) -> void:
	var d := img.get_data()
	for i in range(0, d.size(), 4):
		var grey := 0.3 * d[i] + 0.59 * d[i + 1] + 0.11 * d[i + 2]
		for k in 3:
			d[i + k] = clampi(roundi((grey + (d[i + k] - grey) * TREE_SATURATION) * TREE_BRIGHTNESS), 0, 255)
	img.set_data(img.get_width(), img.get_height(), false, Image.FORMAT_RGBA8, d)


# Маска как в pygame.mask.from_surface: пиксель «есть», если непрозрачность больше 127.
static func _mask(img: Image, color: Color) -> Image:
	var d := img.get_data()
	var c := PackedByteArray([color.r8, color.g8, color.b8, color.a8])
	for i in range(0, d.size(), 4):
		var on := d[i + 3] > 127
		for k in 4:
			d[i + k] = c[k] if on else 0
	return Image.create_from_data(img.get_width(), img.get_height(), false, Image.FORMAT_RGBA8, d)


static func _white(img: Image) -> Image:
	return _mask(img, Color.WHITE)


# Кадр с контуром в пиксель вокруг (клетка шире на 2): маска цветом контура, сдвинутая на 1 в четыре стороны,
# поверх — сам кадр.
static func _edged(img: Image, color: Color) -> Image:
	var m := _mask(img, Color(color, EDGE_ALPHA / 255.0))
	var out := Image.create_empty(img.get_width() + 2, img.get_height() + 2, false, Image.FORMAT_RGBA8)
	var r := Rect2i(Vector2i.ZERO, img.get_size())
	for off in [Vector2i(0, 1), Vector2i(2, 1), Vector2i(1, 0), Vector2i(1, 2)]:
		out.blend_rect(m, r, off)
	out.blend_rect(img, r, Vector2i(1, 1))
	return out


func _image(path: String) -> Image:
	var tex: Texture2D = assets.texture(path)
	if tex == null:
		return null
	var img: Image = tex.get_image().duplicate()
	if img.is_compressed():
		img.decompress()
	img.convert(Image.FORMAT_RGBA8)
	return img


func _json(path: String) -> Dictionary:
	var raw: PackedByteArray = assets.bytes(path)
	if raw.is_empty():
		return {}
	var d = JSON.parse_string(raw.get_string_from_utf8())
	return d if d is Dictionary else {}
