# «Как играть» — раскладка и поведение старого клиента (duel/ui/menus.py: draw_help и соседи):
#   вкладки сверху («Об игре», «Маги», «Артефакты», «Правила»), «←» в углу;
#   «Маги» и земля в «Артефактах» — слева список, справа сценка (окошко 2:1), название, описание, «More»;
#   «Артефакты» начинаются с квадратиков земель: центральный магазин и шесть фракций, на квадратике —
#   текстура земли, название и значки её артефактов;
#   «More» (или щелчок по сценке, Enter) — сценка во весь экран.
# Сценки — записи настоящей игры по сценариям assets/demos/<артефакт>.json, идут по кругу со звуком
# (scene/scene_player.gd). Экран рисуется сам (_draw), щелчки — по прямоугольникам (hits), как в старом клиенте.
# Клавиши: A/D — вкладка (в земле — соседняя земля), W/S — строка, Enter — подробнее, Esc — назад.
extends Control

const UI = preload("res://scripts/ui/ui.gd")
const Settings = preload("res://scripts/settings.gd")
const ScenePlayer = preload("res://scripts/scene/scene_player.gd")
const Hud = preload("res://scripts/ui/hud.gd")
const Fx = preload("res://scripts/render/fx.gd")
const Units = preload("res://scripts/render/units.gd")

const TABS := ["about", "mages", "artifacts", "mobs", "rules"]
# Мобы (вкладка «Мобы»): вид = лист mob_<вид> и сценка demos/mob_<вид>; числа описания — из конфига
const MOBS := ["mob_weak_melee", "mob_weak_ranged", "mob_medium_melee", "mob_medium_ranged",
	"mob_strong_melee", "mob_strong_ranged", "mob_roll", "mob_bomb"]
const MOB_FROM := {"weak": 0, "medium": 1, "strong": 2}      # с какой строки MOB_PACE выходит тир
const BASICS := ["hud", "walk", "shoot", "melee", "foe_land"]
const LANDS := ["arena", "fire", "light", "wind", "frost", "dark", "earth"]   # центральный магазин и 6 фракций
const BASIC_FRAME := {"hud": "idle", "walk": "dir0_walk1", "shoot": "idle", "melee": "idle", "foe_land": "idle"}
const W := 1000.0
const H := 724.0

const WHITE := Color8(235, 235, 235)
const GREY := Color8(120, 120, 130)
const LIGHT_GREY := Color8(200, 205, 220)
const SPELL_TEXT := Color8(255, 222, 140)
const ROW_BG := Color8(22, 25, 34)
const ROW_SEL := Color8(40, 46, 66)
const EDGE := Color8(60, 64, 80)

var app
var tab := "about"
var land := ""                 # открытая земля «Артефактов» (полоса квадратиков сверху; "" — ещё не открывали)
var sel := 0                   # строка списка
var land_index := 0            # последняя открытая земля (вернуться на вкладку — к ней)
var about_row := 0             # «Об игре»: 0 — ролик, 1 — галка
var full := false              # сценка во весь экран
var hits: Array = []           # [Rect2, щелчок, наведение] — собираются заново при каждом рисовании
var fx: Fx
var units: Units
var demo: ScenePlayer
var demo_kind := ""
var demo_rect := Rect2()


func setup(a) -> void:
	app = a
	set_anchors_preset(PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_STOP


var _jump_kind := ""


# Сразу на место (проверки, dev_driver.gd): вкладка, земля, строка списка, или артефакт по имени.
func jump(to_tab := "", to_land := "", to_sel := -1, kind := "") -> void:
	if to_tab != "":
		tab = to_tab
	if to_land != "":
		land = to_land
	if to_sel >= 0:
		sel = to_sel
	_jump_kind = kind


func build() -> void:
	if app.assets != null and (fx == null or fx.assets != app.assets):
		fx = Fx.new(app.assets)
		units = Units.new(app.assets)
	if _jump_kind != "" and app.assets != null:
		for l in LANDS:
			if _jump_kind in _land_items(l):
				tab = "artifacts"
				land = l
				sel = _land_items(l).find(_jump_kind)
		_jump_kind = ""
	full = false
	_sync_demo()
	queue_redraw()


func _process(_dt: float) -> void:
	if is_visible_in_tree():
		queue_redraw()


# ------------------------------------------------------------------ данные

func kinds() -> Array:
	if tab == "mages":
		return BASICS
	if tab == "mobs":
		return MOBS
	if tab == "artifacts":
		return _land_items(_land())
	return []


# Открытая земля «Артефактов»: не выбирали — последняя (сначала центральный магазин).
func _land() -> String:
	return land if land != "" else LANDS[land_index]


func kind() -> String:
	var k := kinds()
	return str(k[clampi(sel, 0, k.size() - 1)]) if not k.is_empty() else ""


func _land_items(shop: String) -> Array:
	if shop == "":
		return []
	if shop == "arena":
		return _strings(_first_shop().get("stock", {}).get("mob", []))
	if shop == "neutral":
		return _strings(_first_shop().get("stock", {}).get("neutral", []))
	var data := _shop(shop)
	var casts := _strings(data.get("casts", []))
	if not casts.is_empty():
		return casts
	var stock: Dictionary = data.get("stock", {})
	var out := _strings(stock.get("land", []))
	if not out.is_empty():
		return out
	for k in _items():
		var info = _items()[k]
		if info is Dictionary and str(info.get("hero", "")) == shop:
			out.append(str(k))
	return out


func _first_shop() -> Dictionary:
	var shops := _shops()
	for key in shops:
		if shops[key] is Dictionary:
			return shops[key]
	return {}


func _shop(hero: String) -> Dictionary:
	var data = _shops().get(hero, {})
	return data if data is Dictionary else {}


func _strings(raw) -> Array:
	var out := []
	if raw is Array:
		for item in raw:
			out.append(str(item))
	return out


func _items() -> Dictionary:
	return _content().get("items", {})


func _shops() -> Dictionary:
	return _content().get("shops", {})


func _content() -> Dictionary:
	return app.assets.content if app != null and app.assets != null else {}


func _config() -> Dictionary:
	return _content().get("config", {})


func _t(key: String, fallback: String) -> String:
	return app.assets.text_or(key, fallback) if app.assets != null else fallback


func _name(k: String) -> String:
	if k in MOBS:
		return _t("mobkind." + k, k.trim_prefix("mob_").capitalize())
	return _t("basic." + k, k.capitalize()) if k in BASICS else app.assets.item_name(k)


func _text(k: String) -> String:
	if k in BASICS:
		var cfg := _config()
		var args := {}
		_add_num(args, "cd", cfg, "SHOT_COOLDOWN")
		_add_num(args, "melee", cfg, "MELEE_DAMAGE")
		_add_num(args, "melee_cd", cfg, "MELEE_COOLDOWN")
		_add_num(args, "dps", cfg, "FOE_LAND_DPS")
		_add_num(args, "arena_dps", cfg, "ARENA_DPS")
		return _t("basic.%s_help" % k, "").format(args)
	if k in MOBS:
		return _t("mobkind.%s_help" % k, "").format(_mob_args(k))
	return app.assets.item_help(k)


# Числа описания моба — из конфига партии (меняются там — меняется и текст): жизни, урон, с какой минуты, особенность.
func _mob_args(k: String) -> Dictionary:
	var cfg := _config()
	var kind := k.trim_prefix("mob_")
	var roll := kind in ["roll", "bomb"]
	var tier := "strong" if roll else kind.get_slice("_", 0)
	var data: Dictionary = cfg.get("MOB_TIERS", {}).get(tier, {})
	var hp := float(data.get("hp", 0))
	var dmg := float(data.get("damage", 0))
	if kind.ends_with("_ranged"):
		hp *= float(cfg.get("MOB_RANGED_HP", 1))
	elif kind == "roll":
		hp *= float(cfg.get("MOB_BALL_HP", 1))
		dmg *= float(cfg.get("MOB_BALL_DAMAGE", 1))
	elif kind == "bomb":
		hp *= float(cfg.get("MOB_BOMB_HP", 1))
		dmg *= float(cfg.get("MOB_BOMB_DAMAGE", 1))
	var start := float(cfg.get("MOB_ROLL_FROM", 360)) if roll else 0.0
	var pace = cfg.get("MOB_PACE", [])
	if not roll and pace is Array and pace.size() > int(MOB_FROM[tier]):
		start = float(pace[MOB_FROM[tier]][0])
	var args := {"hp": str(roundi(hp)), "damage": str(roundi(dmg)), "from": str(roundi(start / 60.0))}
	for key in ["MOB_DASH_EVERY", "MOB_BURST", "MOB_STUN_EVERY", "MOB_STUN_TIME", "MOB_SLOW_TIME", "MOB_POISON_TIME",
			"MOB_ROLL_EVERY", "MOB_BOMB_FUSE"]:
		_add_num(args, key.to_lower().trim_prefix("mob_"), cfg, key)
	args["slow"] = str(roundi(float(cfg.get("MOB_SLOW", 0)) * 100))
	args["speed"] = str(roundi(float(cfg.get("MOB_BALL_SPEED", 1)) * 100 - 100))
	return args


func _color(k: String) -> Color:
	if k in MOBS:
		return Color8(240, 150, 120) if k in ["mob_bomb", "mob_strong_melee", "mob_strong_ranged"] else Color8(210, 220, 150)
	return Color8(225, 230, 245) if k in BASICS else SPELL_TEXT


func _land_title(shop: String) -> String:
	if shop in ["arena", "neutral"]:
		return _t("helpshop." + shop, shop.capitalize())
	return _t("helpshop.hero", "{hero} shop").replace("{hero}", _t("hero." + shop, shop.capitalize()))


func _land_color(shop: String) -> Color:
	return app.assets.hero_color(shop, Color8(230, 205, 120) if shop == "arena" else LIGHT_GREY)


func _tab_label(t: String) -> Array:
	match t:
		"about":
			return [_t("help.tab_about", "About"), Color8(255, 230, 140)]
		"mages":
			return [_t("help.tab_mages", "Basics"), Color8(225, 230, 245)]
		"artifacts":
			return [_t("help.tab_artifacts", "Artifacts"), Color8(230, 205, 120)]
		"mobs":
			return [_t("help.tab_mobs", "Mobs"), Color8(210, 220, 150)]
	return [_t("help.rules", "Rules"), Color8(200, 205, 220)]


func _has_demo(k: String) -> bool:
	return app.pack != null and FileAccess.file_exists(app.pack.files_dir() + "records/demos/%s.rec.gz" % k)


func _add_num(args: Dictionary, name: String, cfg: Dictionary, key: String) -> void:
	if cfg.has(key) and cfg[key] != null:
		var f := float(cfg[key])
		var s := str(int(f)) if f == int(f) else str(snappedf(f, 0.01))
		args[name] = s.replace(".", _t("decimal", "."))


# ------------------------------------------------------------------ сценка

# Окошко сценки: по выбранному артефакту и режиму (во весь экран — крупнее). Выбрали другой — с начала.
func _sync_demo() -> void:
	var k := kind() if tab in ["mages", "artifacts", "mobs"] else ""
	if k != "" and not _has_demo(k):
		k = ""
	var rect := _full_box(k) if full else _demo_box()
	if k == demo_kind and demo != null and rect == demo_rect:
		return
	if demo != null:
		demo.queue_free()
		demo = null
	demo_kind = k
	demo_rect = rect
	if k == "":
		return
	demo = ScenePlayer.new()
	app.music.hush_while(demo)               # идёт сценка — музыки нет, слышны её звуки
	demo.setup_demo(app, k, rect.size)
	demo.position = rect.position
	add_child(demo)
	demo.propagate_call("set_mouse_filter", [Control.MOUSE_FILTER_IGNORE])   # щелчок по сценке — экрану справки


const CHIPS_Y := 92.0              # полоса квадратиков земель (вкладка «Артефакты»)
const CHIP_H := 58.0


# Верх списка и сценки: на «Артефактах» — под полосой земель.
func _top() -> float:
	return CHIPS_Y + CHIP_H + 12 if tab == "artifacts" else 100.0


func _demo_box() -> Rect2:
	var x0 := 344.0
	var w := W - 24 - x0
	if tab == "artifacts":
		w -= 60                           # сценка чуть меньше: сверху полоса земель, снизу — описание
		x0 += 30
	return Rect2(x0, _top(), w, floorf(w / 2))


func _full_box(k: String) -> Rect2:
	var n := _wrap(_small(), _text(k), W - 80, 14).size() if k != "" else 0
	var bottom := H - 60 - 32 - 20 * n
	var w := minf(W - 40, (bottom - 20) * 2)
	return Rect2((W - w) / 2, 16, w, floorf(w / 2))


# ------------------------------------------------------------------ рисование

func _bold() -> Font:
	var f: Font = app.assets.font("fonts/DejaVuSansCondensed-Bold.ttf") if app.assets != null else null
	return f if f != null else get_theme_default_font()


func _small() -> Font:
	var f: Font = app.assets.font("fonts/DejaVuSansCondensed.ttf") if app.assets != null else null
	return f if f != null else get_theme_default_font()


func _text_at(font: Font, text: String, pos: Vector2, fs: int, color: Color, align := "left") -> void:
	var w := font.get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var x := pos.x - (w / 2 if align == "center" else 0.0)
	draw_string(font, Vector2(x, pos.y + fs * 0.36), text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, color)


func _box(r: Rect2, bg: Color, edge: Color, width := 1, radius := 8) -> void:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = edge
	sb.set_border_width_all(width)
	sb.set_corner_radius_all(radius)
	draw_style_box(sb, r)


func _hovered(r: Rect2) -> bool:
	return r.has_point(get_local_mouse_position())


func _hit(r: Rect2, click: Callable, hover := Callable()) -> void:
	hits.append([r, click, hover])


# Кнопка как в старом клиенте (ui.button): центр, надпись, ширина.
func _button(center: Vector2, text: String, click: Callable, w := 180.0, color = null) -> void:
	var r := Rect2(center.x - w / 2, center.y - 19, w, 38)
	var on: bool = _hovered(r) or color != null
	var edge: Color = color if color != null else (Color8(130, 200, 255) if on else GREY)
	_box(r, ROW_SEL if on else Color8(26, 29, 40), edge, 2, 10)
	_text_at(_bold(), text, r.get_center(), 18, WHITE, "center")
	_hit(r, click)


func _wrap(font: Font, text: String, width: float, fs: int) -> Array:
	var out := []
	if text == "":
		return out
	for para in text.split("\n"):
		var line := ""
		for word in para.split(" "):
			var test := word if line == "" else line + " " + word
			if font.get_string_size(test, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width and line != "":
				out.append(line)
				line = word
			else:
				line = test
		out.append(line)
	return out


func _draw() -> void:
	if _hud_clip != null:
		_hud_clip.visible = false            # показывается только на пункте «Status bar» (_draw_hud_sections)
	hits.clear()
	draw_rect(Rect2(0, 0, W, H), UI.BG)
	if app.assets == null:
		return
	var k := kind()
	if full and k != "":
		_draw_full(k)
		return
	_text_at(_bold(), _t("help.title", "How to play"), Vector2(W / 2, 24), 18, WHITE, "center")
	_draw_tabs()
	match tab:
		"rules":
			_draw_rules()
		"about":
			_draw_about()
		_:
			if tab == "artifacts":
				_draw_land_chips()
			_draw_list()
			_draw_focus(k)
			var note := "" if tab == "mages" else _t("help.mobs_note", "") if tab == "mobs" \
				else (_t("help.gear_note", "") if _land() == "arena" else _t("help.hero_note", ""))
			var y := H - 58
			for line in _wrap(_small(), note, W - 80, 14):
				_text_at(_small(), line, Vector2(W / 2, y), 14, GREY, "center")
				y += 19
	_text_at(_small(), _t("help.keys_land" if tab == "artifacts" else "help.keys", ""), Vector2(W / 2, H - 16), 14, GREY, "center")
	_button(UI.BACK_RECT.get_center(), "←", func(): _escape(), UI.BACK_RECT.size.x)    # там же, где UI.back_button


func _draw_tabs() -> void:
	var gap := 6.0
	var x0 := 90.0
	var widths := []
	var total := 0.0
	for t in TABS:
		var wd: float = _small().get_string_size(_tab_label(t)[0], HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x + 14
		widths.append(wd)
		total += wd
	var room := W - 24 - x0 - gap * (TABS.size() - 1)
	var x := x0
	for i in TABS.size():
		var wd: float = widths[i] * room / total
		var r := Rect2(roundf(x), 48, roundf(wd), 34)
		x += wd + gap
		var lab: Array = _tab_label(TABS[i])
		var is_sel: bool = TABS[i] == tab
		var on := is_sel or _hovered(r)
		_box(r, ROW_SEL if on else Color8(26, 29, 40), lab[1] if is_sel else EDGE, 3 if is_sel else 1, 8)
		_text_at(_small(), lab[0], r.get_center(), 14, lab[1] if on else GREY, "center")
		_hit(r, _open_tab.bind(TABS[i]))


func _draw_list() -> void:
	var ks := kinds()
	var x0 := 24.0
	var y0 := _top()
	var w := 300.0
	var row := minf(44.0, floorf((H - 80 - y0) / maxf(1, ks.size())))
	for i in ks.size():
		var k := str(ks[i])
		var r := Rect2(x0, y0 + i * row, w, row - 4)
		var is_sel := i == clampi(sel, 0, ks.size() - 1)
		if is_sel:
			_box(r, ROW_SEL, _color(k), 2, 8)
		else:
			_box(r, ROW_BG, ROW_BG, 0, 8)
		_icon(k, Vector2(r.position.x + 22, r.get_center().y), minf(15, floorf(row / 2) - 5))
		var nm := _name(k)
		var big := _bold().get_string_size(nm, HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x <= w - 52
		_text_at(_bold() if big else _small(), nm, Vector2(r.position.x + 46, r.get_center().y), 18 if big else 14,
			_color(k) if is_sel else LIGHT_GREY)
		_hit(r, _click_row.bind(i), _hover_row.bind(i))


func _click_row(i: int) -> void:
	sel = i
	full = true
	_sync_demo()


func _hover_row(i: int) -> void:
	if sel != i:
		sel = i
		_sync_demo()


# Значок: артефакт — его картинка, умение мага — сам маг (Мороз) в нужном кадре.
func _icon(k: String, c: Vector2, r: float) -> void:
	if k in BASICS:
		units.draw_unit(self, "mage_frost", c, r * 0.9, BASIC_FRAME.get(k, "idle"))
	elif k in MOBS:
		units.draw_unit(self, k, c, r * (0.6 if k in ["mob_roll", "mob_bomb"] else 0.9), "dir0")
	else:
		fx.icon(self, k, c, r)


func _draw_focus(k: String) -> void:
	if k == "":
		return
	var box := _demo_box()
	if k == "hud":
		_draw_hud_sections(box)
		return
	if demo == null:                          # сценки нет — крупный значок
		_box(box, ROW_BG, EDGE, 1, 8)
		_icon(k, box.get_center() - Vector2(0, 14), 54)
		_text_at(_small(), _t("help.no_demo", "no scene yet"), Vector2(box.get_center().x, box.end.y - 26), 14, GREY, "center")
	else:
		_box(box.grow(2), Color(0, 0, 0, 0), Color8(90, 96, 120), 2, 6)
	_hit(box, _open_full)
	var y := box.end.y + 14
	_text_at(_bold(), _name(k), Vector2(box.position.x, y + 10), 18, _color(k))
	y += 32
	for line in _wrap(_small(), _text(k), box.size.x, 14):
		_text_at(_small(), line, Vector2(box.position.x, y + 8), 14, WHITE)
		y += 20
	_button(Vector2(box.end.x - 90, y + 26), _t("help.more", "More"), _open_full)


# «Status bar»: полоса сверху синего мага (как в партии, на примере) и подписи к её секциям.
const HUD_PARTS := [["name", "Name"], ["ammo", "Money · ammo"], ["gear", "Gear"], ["effects", "Effects"],
	["potions", "Potions"], ["casts", "Spells"], ["burn", "Land burn"]]
var _hud_demo = null
var _hud_clip: Control                   # рамка: полоса шире окошка — видна только левая половина


func _hud_sample() -> Dictionary:
	return {"mode": "1v1", "players": [
		{"id": "blue", "team": "blue", "money": 140, "ammo": 36, "gear": ["boots"], "items": ["splash", "shield", "icewalk", null],
			"potions": [2, 1], "effects": {"shield": 5.0, "hexed": 2.0}, "effects_full": {"shield": 8.0, "hexed": 4.0}},
		{"id": "red", "team": "red", "money": 0, "ammo": 0, "items": [null, null, null, null]}]}


func _draw_hud_sections(box: Rect2) -> void:
	_box(box, ROW_BG, EDGE, 1, 8)
	if _hud_demo == null:
		_hud_clip = Control.new()
		_hud_clip.clip_contents = true
		_hud_clip.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(_hud_clip)
		_hud_demo = Hud.new()
		_hud_demo.assets = app.assets
		_hud_demo.W = 1200
		_hud_demo.names = {"blue": "You"}
		_hud_clip.add_child(_hud_demo)
	var hd = _hud_demo
	hd.visible = true
	_hud_clip.visible = true
	hd.state = _hud_sample()
	var half := 600.0                        # левая половина полосы — синий маг
	var k := (box.size.x - 16) / half
	_hud_clip.position = Vector2(box.position.x + 8, box.position.y + 16)
	_hud_clip.size = Vector2(box.size.x - 16, 42 * k + 2)
	hd.scale = Vector2(k, k)
	hd.position = Vector2.ZERO
	hd.queue_redraw()
	var secs: Dictionary = hd.sections.get("blue", {})
	if secs.is_empty():                      # полоса ещё не нарисовалась — подписи в следующем кадре
		queue_redraw.call_deferred()
	var y0 := box.position.y + 16 + 42 * k
	var row := 0
	for part in HUD_PARTS:
		if not secs.has(part[0]):
			continue
		var r: Rect2 = secs[part[0]]
		var cx: float = _hud_clip.position.x + r.get_center().x * k
		var ly := y0 + 18 + (row % 2) * 30
		draw_line(Vector2(cx, _hud_clip.position.y + r.end.y * k), Vector2(cx, ly - 12), Color8(150, 160, 190), 1)
		_text_at(_small(), _t("hudpart." + part[0], part[1]), Vector2(cx, ly + 4), 14, WHITE, "center")
		row += 1
	var y := box.end.y + 14
	_text_at(_bold(), _name("hud"), Vector2(box.position.x, y + 10), 18, _color("hud"))
	y += 32
	for line in _wrap(_small(), _text("hud"), box.size.x, 14):
		_text_at(_small(), line, Vector2(box.position.x, y + 8), 14, WHITE)
		y += 20


func _open_full() -> void:
	full = true
	_sync_demo()


func _draw_full(k: String) -> void:
	var box := _full_box(k)
	if demo == null:
		_icon(k, box.get_center(), 120)
	var y := box.end.y + 14
	_text_at(_bold(), _name(k), Vector2(W / 2, y + 10), 18, _color(k), "center")
	y += 32
	for line in _wrap(_small(), _text(k), W - 80, 14):
		_text_at(_small(), line, Vector2(W / 2, y + 8), 14, WHITE, "center")
		y += 20
	_text_at(_small(), _t("help.keys_full", "Esc, Enter — back"), Vector2(W / 2, H - 16), 14, GREY, "center")
	_hit(Rect2(0, 0, W, H), _close_full)


func _close_full() -> void:
	full = false
	_sync_demo()


# Полоса земель над списком «Артефактов» (как выбор героя): квадратик — тайл земли и название; у центрального
# магазина — сам магазин. Щелчок — список этой земли ниже, глубже в меню не уходим.
func _draw_land_chips() -> void:
	var gap := 8.0
	var w := floorf((W - 48 - gap * (LANDS.size() - 1)) / LANDS.size())
	for i in LANDS.size():
		var l: String = LANDS[i]
		var r := Rect2(24 + i * (w + gap), CHIPS_Y, w, CHIP_H)
		var is_sel := l == _land()
		_land_picture(l, r)
		var color := _land_color(l)
		draw_rect(Rect2(r.position.x, r.end.y - 22, w, 22), Color8(10, 10, 16, 200 if is_sel else 170))
		var nm := _land_title(l)
		var fs := 14 if _small().get_string_size(nm, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x <= w - 8 else 12
		_text_at(_small(), nm, Vector2(r.get_center().x, r.end.y - 11), fs, color if is_sel or _hovered(r) else LIGHT_GREY, "center")
		if not is_sel:
			draw_rect(r, Color(0, 0, 0, 0.25))
		var frame := StyleBoxFlat.new()
		frame.draw_center = false
		frame.border_color = color if is_sel else (LIGHT_GREY if _hovered(r) else EDGE)
		frame.set_border_width_all(3 if is_sel else 1)
		frame.set_corner_radius_all(6)
		draw_style_box(frame, r)
		_hit(r, _open_land.bind(l))


# Земля на квадратике: её бесшовный тайл, как на поле (128 пикс); у центрального магазина — плитка арены и магазин.
func _land_picture(l: String, r: Rect2) -> void:
	var ground := "arena"
	if l != "arena":
		ground = app.assets.hero_ground(l)
		if ground == "":
			ground = "neutral"
	var tile: Texture2D = app.assets.texture("sprites/tile_%s.png" % ground)
	if tile == null:
		draw_rect(r, Color8(40, 42, 50))
	else:
		var ts := 128.0
		var y := 0.0
		while y < r.size.y:
			var x := 0.0
			while x < r.size.x:
				var part := Vector2(minf(ts, r.size.x - x), minf(ts, r.size.y - y))
				var src := Rect2(Vector2.ZERO, part / ts * Vector2(tile.get_size()))
				draw_texture_rect_region(tile, Rect2(r.position + Vector2(x, y), part), src)
				x += ts
			y += ts
	if l == "arena":                          # центральный магазин — сам магазин над полосой названия
		var shop: Texture2D = app.assets.texture("sprites/shop_building.png")
		if shop != null:
			var side := r.size.y - 22
			draw_texture_rect(shop, Rect2(r.get_center().x - side / 2, r.position.y, side, side), false)


func _draw_about() -> void:
	_text_at(_bold(), _t("title", "Spellgunners"), Vector2(W / 2, 190), 56, Color8(255, 230, 140), "center")
	var y := 260.0
	for line in _wrap(_bold(), _t("help.about_text", ""), W - 260, 18):
		_text_at(_bold(), line, Vector2(W / 2, y), 18, WHITE, "center")
		y += 30
	_button(Vector2(W / 2, y + 50), _t("help.watch_intro", "Watch the intro"), _watch_intro, 320,
		Color8(255, 230, 140) if about_row == 0 else null)
	var on := bool(Settings.get_value("ui", "intro_on_start", true))
	var label := _t("help.intro_on_start", "Show at startup")
	var lw := _bold().get_string_size(label, HORIZONTAL_ALIGNMENT_LEFT, -1, 18).x
	var total := 24 + 12 + lw
	var box := Rect2(W / 2 - total / 2, y + 100, 24, 24)
	var area := Rect2(box.position.x - 10, box.position.y - 8, total + 20, box.size.y + 16)
	_hit(area, _toggle_intro, _hover_about.bind(1))
	if about_row == 1 or _hovered(area):
		_box(area, ROW_SEL, Color8(255, 230, 140), 2, 8)
	_box(box, Color8(20, 22, 30), LIGHT_GREY, 2, 4)
	if on:
		draw_polyline(PackedVector2Array([box.position + Vector2(5, 12), box.position + Vector2(10, 18),
			box.position + Vector2(19, 5)]), Color8(120, 220, 140), 4)
	_text_at(_bold(), label, Vector2(box.end.x + 12, box.get_center().y), 18, WHITE if about_row == 1 else LIGHT_GREY)


func _hover_about(row: int) -> void:
	about_row = row


func _draw_rules() -> void:
	var cfg := _config()
	var args := {}
	for pair in [["art_life", "ARTIFACT_LIFETIME"], ["queue", "QUEUE_SHOWN"], ["weapon", "WEAPON_TIME"],
			["wmax", "WEAPON_MAX"], ["ammo", "START_AMMO"], ["pack", "AMMO_PACK"], ["every", "MOB_EVERY"],
			["mmax", "MOB_TOTAL_SLOTS"], ["ranged", "MOB_RANGED_EVERY"], ["range", "MOB_RANGE"],
			["melee", "MELEE_DAMAGE"], ["melee_cd", "MELEE_COOLDOWN"], ["dps", "FOE_LAND_DPS"], ["arena_dps", "ARENA_DPS"]]:
		_add_num(args, pair[0], cfg, pair[1])
	var y := 100.0
	for i in range(1, 11):
		var lines := _wrap(_small(), _t("note.%d" % i, "").format(args), W - 160, 14)
		for j in lines.size():
			_text_at(_small(), ("•  " if j == 0 else "    ") + str(lines[j]), Vector2(80, y + 8), 14, WHITE)
			y += 22
		y += 14


# ------------------------------------------------------------------ действия

func _open_tab(t: String) -> void:
	tab = t
	sel = 0
	full = false
	about_row = 0
	_sync_demo()


func _open_land(l: String) -> void:
	land = l
	land_index = LANDS.find(l)
	sel = 0
	full = false
	_sync_demo()


func _watch_intro() -> void:
	_drop_demo()
	app.open_movie("intro")                # кончился — назад в справку (она открыла ролик)


func _toggle_intro() -> void:
	Settings.set_value("ui", "intro_on_start", not bool(Settings.get_value("ui", "intro_on_start", true)))


func _drop_demo() -> void:
	if demo != null:
		demo.queue_free()
		demo = null
		demo_kind = ""


func _escape() -> void:
	if full:
		full = false
		_sync_demo()
	else:
		_drop_demo()
		app.nav.back()


func _gui_input(e: InputEvent) -> void:
	if e is InputEventMouseMotion:
		for h in hits:
			if h[0].has_point(e.position) and h[2].is_valid():
				h[2].call()
	elif e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		for i in range(hits.size() - 1, -1, -1):   # верхний (нарисованный последним) — первым
			if hits[i][0].has_point(e.position):
				hits[i][1].call()
				accept_event()
				return


func _unhandled_key_input(e: InputEvent) -> void:
	if not (e is InputEventKey and e.pressed) or not is_visible_in_tree():
		return
	var k: Key = e.keycode
	var vp := get_viewport()
	var left := k in [KEY_A, KEY_LEFT]
	var right := k in [KEY_D, KEY_RIGHT]
	var up := k in [KEY_W, KEY_UP]
	var down := k in [KEY_S, KEY_DOWN]
	var enter := k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]
	var n := kinds().size()
	if full:
		if k in [KEY_ESCAPE, KEY_BACKSPACE] or enter:
			_close_full()
	elif tab == "artifacts" and (left or right) and not (left and _land() == LANDS[0]) \
			and not (right and _land() == LANDS[-1]):
		_open_land(LANDS[LANDS.find(_land()) + (-1 if left else 1)])   # с краёв полосы — на соседнюю вкладку
	elif k in [KEY_ESCAPE, KEY_BACKSPACE]:
		_escape()
	elif tab == "about" and enter:
		if about_row == 1:
			_toggle_intro()
		else:
			_watch_intro()
	elif tab == "about" and (up or down):
		about_row = 0 if up else 1
	elif enter and n > 0:
		_open_full()
	elif (up or down) and n > 0:
		sel = posmod(sel + (-1 if up else 1), n)
		_sync_demo()
	elif left or right:
		_open_tab(TABS[posmod(TABS.find(tab) + (-1 if left else 1), TABS.size())])
	else:
		return
	if vp != null:
		vp.set_input_as_handled()
