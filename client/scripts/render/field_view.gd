# Поле партии. Фон, маги, мобы, деревья, камни, магазины — картинками как у pygame-клиента (группа 4);
# остальные виды снимка пока простыми фигурами: свой цвет, неизвестные — серые точки.
extends Node2D

const SightShade = preload("res://scripts/render/sight_shade.gd")
const Perf = preload("res://scripts/app/perf.gd")
const Units = preload("res://scripts/render/units.gd")
const Fx = preload("res://scripts/render/fx.gd")
const Settings = preload("res://scripts/settings.gd")
const Auras = preload("res://scripts/render/auras.gd")
const Wind = preload("res://scripts/render/wind.gd")
const Water = preload("res://scripts/render/water.gd")
const WaveFx = preload("res://scripts/render/wave_fx.gd")
const MeleeFx = preload("res://scripts/render/melee_fx.gd")
const Dark = preload("res://scripts/render/dark.gd")
const Earth = preload("res://scripts/render/earth.gd")
const Poison = preload("res://scripts/render/poison.gd")
const Sheets = preload("res://scripts/render/sheets.gd")
const Props = preload("res://scripts/render/props.gd")
const Dungeon = preload("res://scripts/render/dungeon.gd")
const ShotStyles = preload("res://scripts/render/shot_styles.gd")
const GlowLayer = preload("res://scripts/render/glow_layer.gd")
const GroundLayer = preload("res://scripts/render/ground_layer.gd")
const FieldBg = preload("res://scripts/render/field_bg.gd")
# Виды снимка со своей отрисовкой; остальные пока — простыми фигурами (KINDS).
const DRAWN := ["players", "obstacles", "mobs", "shops", "fountains", "bullets", "hits", "ammo_packs",
	"artifacts", "supply", "mob_shots", "smokes", "rockets", "blasts", "rings", "fire_trail", "winds", "summons",
	"ice", "water", "acid", "lanes", "surges", "holes", "hands", "sentries", "clones", "walls", "beams", "zones",
	"pulls", "stumps", "flasks"]
const TREE_SEE_THROUGH := 110.0 / 255.0   # крона над кем-то — полупрозрачная
const SHOP_SIZE := 40.0                   # SHOP_SPRITE_SIZE

const TEAM := {"blue": Color(0.51, 0.78, 1.0), "red": Color(1.0, 0.31, 0.31)}
# Цвет и радиус по умолчанию для видов без своего рисования (r из объекта важнее).
const KINDS := {
	"mobs": [Color(0.55, 0.8, 0.35), 12.0],
	"bullets": [Color(1, 1, 0.6), 4.0],
	"mob_shots": [Color(0.7, 1, 0.4), 4.0],
	"rockets": [Color(1, 0.6, 0.2), 6.0],
	"shops": [Color(0.85, 0.7, 0.3), 22.0],
	"fountains": [Color(0.4, 0.7, 1.0), 26.0],
	"supply": [Color(0.9, 0.9, 0.9), 8.0],
	"ammo_packs": [Color(1, 0.85, 0.2), 7.0],
	"artifacts": [Color(0.9, 0.5, 1.0), 8.0],
	"zones": [Color(1, 0.4, 0.2, 0.25), 40.0],
	"smokes": [Color(0.6, 0.6, 0.6, 0.35), 50.0],
	"water": [Color(0.2, 0.4, 1, 0.3), 40.0],
	"ice": [Color(0.7, 0.9, 1, 0.35), 40.0],
	"fire_trail": [Color(1, 0.45, 0.1, 0.5), 8.0],
	"acid": [Color(0.5, 1, 0.2, 0.35), 30.0],
	"summons": [Color(0.8, 0.8, 1.0), 10.0],
	"sentries": [Color(0.9, 0.9, 0.5), 10.0],
	"clones": [Color(0.7, 0.7, 1.0, 0.6), 14.0],
	"stumps": [Color(0.45, 0.3, 0.15), 10.0],
	"holes": [Color(0.05, 0.05, 0.1, 0.8), 20.0],
}

const HUD_H := 84

var state = null:
	set(v):
		_track_damage(v)
		state = v
var me = null
var shade                          # тень за стенами (render/sight_shade.gd), когда снимок с "sight"
var pins: Node2D                   # поверх тумана: выход, магазины, где встанет кемп погони (приключение)
var level: Dictionary = {}         # мета приключения (room.adventure): факелы, сетка света, темнота; иначе {}
var armed_kind = null
var hover_kind = null                 # артефакт под мышью в полосе сверху (hud.gd)
var shop_key := ""                    # клавиша магазина для подписи на постройке ("" — без подписи)
var shop_open := false
var aim_pos := Vector2.ZERO
var font: Font = ThemeDB.fallback_font
var assets                        # ресурсы пакета (null — только простые фигуры)
var plain := false                # сценка эффектов (tools/fx_sheet): без фона поля
var bg                            # фон поля (field_bg.gd)
var _bg_mode := ""
var margin := 0.0                 # фон продолжается за края поля на столько (широкое окно)
var _asked := {}
var _bear_side := {}               # медведь -> влево (-1) или вправо (1) бежал последним (стоит — так смотрит)
var units                         # спрайты (units.gd), появляются вместе с assets
var fx                            # эффекты (fx.gd)
var auras                         # ауры эффектов (auras.gd)
var wind                          # Ветер: касты, потоки, петля, орёл (wind.gd)
var water                         # Холод и вода: льдинки, лужи, дождь, «Волна» (water.gd)
var wave                          # «Волна» на спрайтах (wave_fx.gd) или null — тогда water.gd
var melee_fx                      # свои удары оружием у героев (melee_fx.gd)
var dark                          # Тьма: дыра, руки, призрак, зомби, обмен мобов (dark.gd)
var earth                         # Земля: плита, толчки, кража скорости, терновник, часовой (earth.gd)
var props                         # стены, лучи, зоны, воронки, пни (props.gd)
var dungeon                       # подземелье: объёмные стены, лава, ловушки, факелы (dungeon.gd)
var shot_styles                   # снаряды стилей: копьё, камень, серп, сгусток (shot_styles.gd)
var ground := GroundLayer.new(self)   # неподвижное (фонтаны, магазины, камни), пока нет готовой картинки фона
var _stamped                           # оно же, впечатанное в картинку фона (field_bg.gd)
var glow := GlowLayer.new()       # свечение: цвета складываются с тем, что под ним
var wall_layer: Node2D            # подземелье: все куски стен, записаны раз (Godot хранит команды), пока стены те же


func _init() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST     # пиксель-арт: без размытия при увеличении
	add_child(ground)
	add_child(glow)                                        # сразу ребёнком: освободится вместе с полем


# Доля опыта до следующего уровня (config XP_LEVELS — порог каждого уровня; xp_next нет — уровень последний).
func _xp_share(p: Dictionary) -> float:
	var levels: Array = assets.content.get("config", {}).get("XP_LEVELS", [0])
	var lv := int(p.get("level", 1))
	var start: float = float(levels[lv - 1]) if lv > 0 and lv <= levels.size() else 0.0
	var nxt = p.get("xp_next")
	return 1.0 if nxt == null else clampf((float(p.get("xp", 0)) - start) / maxf(1.0, float(nxt) - start), 0, 1)


func _ground(hero) -> String:
	return assets.hero_ground(str(hero))


# Фон поля рисует узел FieldBg (field_bg.gd) — шейдером по геометрии поля из пакета (content "fields")
# Слой стен подземелья: узел под полем (show_behind_parent, после фона); перерисовка — только когда стены
# изменились (сломали, новая партия). Каждый кадр отдавать сотни многоугольников из GDScript — ~6 мс кадра.
func _update_wall_layer() -> void:
	var pcs: Array = dungeon.all_pieces()
	if wall_layer == null:
		if pcs.is_empty():
			return
		wall_layer = Node2D.new()
		wall_layer.show_behind_parent = true
		wall_layer.draw.connect(func(): dungeon.draw_pieces(wall_layer, dungeon.all_pieces()))
		add_child(wall_layer)
		wall_layer.queue_redraw()
	if bg != null and bg.get_index() > wall_layer.get_index():
		move_child(wall_layer, bg.get_index())     # фон пересоздали — стены снова над ним
	if dungeon.changed:
		wall_layer.queue_redraw()

# и тайлам земель. Узел — под всем остальным (show_behind_parent). Вернёт false, если геометрии нет.
func _draw_background() -> bool:
	if assets == null:
		return false
	var mode: String = str(state.get("geom", state.get("mode", "1v1")))    # приключение — своя геометрия
	var geom = assets.content.get("fields", {}).get(mode)
	if not geom is Dictionary:
		return false
	if bg == null or _bg_mode != mode:
		if bg != null:
			bg.queue_free()
		bg = FieldBg.new()
		add_child(bg)
		move_child(bg, 0)
		bg.setup(assets, geom)
		_stamped = GroundLayer.new(self)
		bg.add_ground(_stamped)
		_bg_mode = mode
	var heroes: Dictionary = state.get("heroes", {}).duplicate() if state.get("heroes") is Dictionary else {}
	for p in state.get("players", []):        # герои сторон; в сценке с одним магом — из heroes состояния
		if p["id"] in ["blue", "red"]:
			heroes[p["id"]] = p.get("hero")
	bg.set_grounds(_ground(heroes.get("blue")), _ground(heroes.get("red")))
	if level.get("own") is Array:             # приключение: своя земля — клетки уровня (cell пикс), земля мобов поверх
		var cs := float(level.get("cell", 1))
		var cols := int(round((float(geom["right"]) - float(geom["left"])) / cs))
		var rows := int(round((float(geom["bottom"]) - float(geom["top"])) / cs))
		var owners := []
		owners.resize(cols * rows)
		owners.fill("neutral")
		for c in level["own"]:
			owners[int(c[1]) * cols + int(c[0])] = "blue"
		bg.set_cells(cols, rows, owners)
	bg.swap = _landswap_alpha()
	var ml = state.get("mobland")
	bg.set_mob_land(ml.get("blobs", []) if ml is Dictionary else [])
	bg.set_lanes(state.get("lanes", []) if wave != null else [])   # «Волна»: река из трещин земли
	bg.margin = margin
	bg.visible = true
	return true


# Клетки, на которых сейчас появятся мобы (снимок: mobland.next — [клетка, когда]): мигает круг, как под пачками
# оружия и маны, только больше.
func _draw_next_mob_land(now: float) -> void:
	var ml = state.get("mobland")
	if bg == null or not ml is Dictionary:
		return
	var g: Dictionary = bg.geom
	var cols := int(g.get("cols", 7))
	var cell := Vector2((float(g["right"]) - float(g["left"])) / cols, (float(g["bottom"]) - float(g["top"])) / float(g.get("rows", 5)))
	for it in ml.get("next", []):
		var n := int(it[0]) - 1
		var c := Vector2(g["left"], g["top"]) + cell * (Vector2(n % cols, n / cols) + Vector2(0.5, 0.5))
		fx.mob_cell_soon(self, c, minf(cell.x, cell.y) / 2 - 6, now, bg.MOB_RIM)


# «Смена земель»: земли наоборот; перетекают в начале и в конце (duel/ui/play.py blit_field,
# duel/fx/earth.py landswap_alpha). Огонь на земле потом горит уже на поменявшейся земле.
func _landswap_alpha() -> float:
	var left := 0.0
	for p in state.get("players", []):
		left = maxf(left, float(p.get("effects", {}).get("landswap", 0)))
	if left <= 0 or fx == null:
		return 0.0
	var total := float(fx.cfg("DURATION").get("landswap", 8))
	var fade := float(fx.cfg("LANDSWAP_FADE"))
	var since := total - left if left <= total else total
	return clampf(minf(maxf(0.0, since) / fade, left / fade), 0.0, 1.0)


var draw_us := 0                  # сколько заняла последняя отрисовка, мкс (замер --fps)


var _lap_t := 0                    # замер разделов поля (Perf.FIELD_PARTS): когда кончился прошлый раздел


# Раздел отрисовки поля кончился: его время — в Perf под именем part.
func _lap(part: String) -> void:
	var now := Time.get_ticks_usec()
	Perf.add(part, now - _lap_t)
	_lap_t = now


func _draw() -> void:
	if state == null:
		return
	var t0 := Time.get_ticks_usec()
	_lap_t = t0
	_draw_all()
	_lap("f.top")                           # всё после магов: лучи, двойники, надписи, подсказки
	draw_us = Time.get_ticks_usec() - t0
	Perf.add("field", draw_us)


# Герой мага, который сейчас жжёт землю («Жжение земли»), — стихия пламени на горящих мобах; нет — первый маг.
func _land_burner_hero():
	var first = null
	for p in state.get("players", []):
		if first == null:
			first = p.get("hero")
		if float(p.get("land_burn", 0)) > 0:
			return p.get("hero")
	return first


# «Волна» на спрайтах (wave_fx.gd); в пакете нет листов — null, рисуется по-старому (water.gd).
func _chest_at(id):
	for c in state.get("chests", []) if state is Dictionary else []:
		if str(c["id"]) == str(id):
			return Vector2(c["x"], c["y"])
	return null


func _make_wave():
	var w := WaveFx.new()
	w.floes = assets.texture("sprites/wave_floes.png")
	w.crest = assets.texture("sprites/wave_crest.png")
	w.face = assets.texture("sprites/wave_face.png")
	return w if w.floes != null and w.crest != null and w.face != null else null


# Стоит ли точка в полосе воды «Волны» (ноги срезаны, у линии воды рябь).
func _wet(pos: Vector2) -> bool:
	for ln in state.get("lanes", []):
		var a := float(ln["ang"])
		var d := pos - Vector2(ln["x"], ln["y"])
		var along := d.x * cos(a) + d.y * sin(a)
		var across := -d.x * sin(a) + d.y * cos(a)
		if along >= 0 and along <= float(ln["len"]) and absf(across) <= float(ln["w"]) / 2.0:
			return true
	return false


# Рябь у ног того, кто стоит в воде.
func _wade(pos: Vector2, r: float, now: float, seed: int) -> void:
	if wave != null:
		wave.wade(self, Vector2(pos.x, units.waterline(pos, r)), r * 1.6, now, seed)


func _update_shade() -> void:
	var sight: bool = state is Dictionary and state.get("sight") == true
	if shade == null:
		if not sight:
			return
		shade = SightShade.new()
		shade.cfg = fx.cfg
		add_child(shade)
		pins = Node2D.new()
		pins.draw.connect(_draw_pins)
		add_child(pins)                    # после тумана — поверх него
	var pos = null
	if sight:
		for p in state.get("players", []):
			if str(p["id"]) == str(me) and p.get("dead") == null:
				pos = Vector2(p["x"], p["y"])
	var on_screen := Rect2()
	if level.get("dark") != null:          # приключение: уровень больше экрана — тени и открытие только в кадре
		on_screen = (get_global_transform_with_canvas().affine_inverse() * get_viewport_rect()).grow(40.0)
	shade.update(state if sight else {}, pos, HUD_H, level, on_screen)
	pins.visible = sight
	if sight:
		pins.queue_redraw()


# Видно всегда, и в темноте: выход, магазины (стоят на чёрном, пока не открыл), мигающая клетка погони.
func _draw_pins() -> void:
	var t: float = Time.get_ticks_msec() / 1000.0
	for s in state.get("shops", []):
		if not shade.sees(Vector2(s["x"], s["y"])):   # на виду — его рисует слой земли, под магом
			_draw_shop(pins, s)
	var ex = state.get("exit")
	if ex is Array and ex.size() >= 3:
		var ec := Vector2(ex[0], ex[1])
		var pulse := 0.5 + 0.5 * sin(t * 3.0)
		pins.draw_circle(ec, float(ex[2]), Color(0.3, 1.0, 0.45, 0.18 + 0.12 * pulse))
		pins.draw_arc(ec, float(ex[2]), 0, TAU, 48, Color(0.45, 1.0, 0.55), 3.0)
		pins.draw_string(font, ec + Vector2(-20, 6), "EXIT", HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color(0.85, 1.0, 0.88))
	var cn = state.get("chase_next")
	if cn is Array and cn.size() >= 4:
		var cc := Vector2(cn[0], cn[1])
		var left := float(cn[3])
		var blink := 0.5 + 0.5 * sin(t * (6.0 + 10.0 / maxf(1.0, left)))   # чем ближе — тем чаще
		pins.draw_circle(cc, float(cn[2]) * 0.8, Color(0.9, 0.1, 0.1, 0.15 + 0.25 * blink))
		pins.draw_arc(cc, float(cn[2]) * 0.8, 0, TAU, 48, Color(1.0, 0.25, 0.2, 0.5 + 0.5 * blink), 4.0)
		var txt := "%d" % ceili(left)
		pins.draw_string_outline(font, cc + Vector2(-10, 10), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 28, 4, Fx.INK)
		pins.draw_string(font, cc + Vector2(-10, 10), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 28, Color(1.0, 0.75, 0.7))


func _draw_all() -> void:
	var field: Array = state.get("field", [1000, 640])     # размер поля; координаты — экранные (поле с y=HUD_H)
	if plain or not _draw_background():
		if bg != null:
			bg.visible = false
		draw_rect(Rect2(0, HUD_H, field[0], field[1]), Color(0.16, 0.2, 0.14))
	if units == null and assets != null:
		units = Units.new(assets)
		fx = Fx.new(assets)
		auras = Auras.new(fx)
		wind = Wind.new(fx, assets)
		water = Water.new(fx, assets)
		wave = _make_wave()
		melee_fx = MeleeFx.new(fx, assets)
		dark = Dark.new(fx, assets)
		earth = Earth.new(fx, assets)
		props = Props.new(fx, assets)
		dungeon = Dungeon.new(fx)
		shot_styles = ShotStyles.new(fx)
	if units == null:
		return
	glow.begin()
	var heroes := {}                       # сторона -> герой (земли под деревьями и камнями)
	var by_id := {}                        # игрок -> его герой (пули, попадания — в стихии героя)
	for p in state.get("players", []):
		heroes[str(p.get("team", p["id"]))] = p.get("hero")
		by_id[str(p["id"])] = p.get("hero")
	var t: float = Time.get_ticks_msec() / 1000.0
	var now: float = float(state.get("time", t))
	for kind in state:                     # виды без своей отрисовки — простыми фигурами (пока)
		if kind in DRAWN:
			continue
		var objs = state[kind]
		if typeof(objs) != TYPE_ARRAY:
			continue
		var look: Array = KINDS.get(kind, [Color(0.6, 0.6, 0.6), 4.0])
		for o in objs:
			if typeof(o) != TYPE_DICTIONARY or not o.has("x") or not o.has("y"):
				continue
			var c: Color = look[0]
			if o.get("team") in TEAM and kind != "zones":
				c = TEAM[o["team"]].darkened(0.2)
			var r: float = o["r"] if o.get("r") is float else look[1]
			draw_circle(Vector2(o["x"], o["y"]), r, c)
	ground.update(state, heroes)
	var made: bool = bg != null and bg.visible
	if made and _stamped.update(state, heroes):
		bg.restamp()
	# пятна земли мобов лежат поверх готовой картинки фона — камни, магазины и фонтаны тогда рисуются ещё раз поверх них
	var ml = state.get("mobland")
	var blobs: bool = ml is Dictionary and not ml.get("blobs", []).is_empty()
	ground.visible = blobs or not (made and bg.ready_made())
	_draw_next_mob_land(now)
	_lap("f.ground")
	for f in state.get("fountains", []):   # вода фонтанов мерцает — поверх колец, каждый кадр
		fx.fountain_water(self, f, now)
	for rk in state.get("rockets", []):    # куда упадёт ракета — метка на земле
		fx.rocket_mark(self, rk, now)
	for a in state.get("artifacts", []):
		fx.artifact(self, font, a)
	for sp in state.get("supply", []):
		fx.supply(self, sp, now)
	for a in state.get("ammo_packs", []):
		fx.ammo_pack(self, font, a)
	for c in state.get("chests", []):      # сундуки приключения: закрыт, открывается, открыт — пустой
		var k := 1.0 if c.get("opened") == true else 0.0
		if c.get("opened") == true and chest_open.has(str(c["id"])):
			k = clampf(float(chest_open[str(c["id"])]) / float(fx.cfg("CHEST_OPEN_TIME")), 0.0, 1.0)
		fx.chest(self, Vector2(c["x"], c["y"]), k)
	for o in state.get("obstacles", []):
		if o.get("hidden") or o["kind"] == "tree" or o["kind"] in GroundLayer.KINDS:
			continue
		if o["kind"] == "trees":           # терновник Земли
			earth.thorns(self, o, now, _thicket_bodies(o))
			continue
		if o["kind"] == "wall_block":      # каменная стенка поперёк прицела
			_draw_wall_block(o)
			continue
		if Dungeon.is_wall(o) or o["kind"] == "turret":   # подземелье — объёмом, вместе с существами (ниже)
			continue
		var p := Vector2(o["x"], o["y"])
		if o.get("len", 0.0) > 0.0:         # стена-отрезок: от start длиной len под углом angle
			var an: float = o["angle"]
			var d := Vector2(cos(an), sin(an))
			draw_line(p + d * o["start"], p + d * (o["start"] + o["len"]), Color(0.55, 0.5, 0.45), o["r"] * 2.0)
		else:
			draw_circle(p, o["r"], Color(0.5, 0.47, 0.42))
	for lv in state.get("lava", []):       # ручьи лавы — на полу
		dungeon.lava(self, lv, now)
	for tr in state.get("traps", []):      # ловушки — на полу (турель — ещё и тумбой ниже)
		dungeon.trap(self, tr, now)
	for piece in state.get("ice", []):      # льдинки «Ледяной тропы» — под магами
		water.ice_piece(self, piece["x"], piece["y"], float(piece["life"]), int(piece.get("id") or 0),
			_owner_color(piece.get("owner")), float(fx.cfg("ICE_LIFE")), float(piece.get("r", fx.cfg("ICE_R"))))
	for w in state.get("water", []):       # лужи: вода и земля после обмена
		water.puddle(self, w, now)
	for ln in state.get("lanes", []):      # «Волна» — полоса воды под всеми, кто в ней стоит
		if wave != null:
			wave.lane(self, ln, now, bg != null and bg.visible)
		else:
			water.lane(self, ln, now)
	for z in state.get("zones", []):       # области на земле: святая земля, котёл, огонь
		props.zone(self, z, _owner_color(z.get("owner")), now)
	for z in state.get("pulls", []):       # воронки притяжения и толчка
		props.pull(self, z, _owner_color(z.get("owner")), now)
	for w in state.get("walls", []):       # стены-зеркала
		props.wall(self, w, _owner_color(w.get("owner")), now)
	for sm in state.get("stumps", []):     # пни срубленных деревьев
		props.stump(self, sm)
	for h in state.get("holes", []):       # «Чёрная дыра»: вихрь и пунктир притяжения
		dark.hole(self, h, now)
	for f in state.get("hands", []):       # «Костяные руки»: поле рук из земли
		dark.hands(self, f, now)
	_lap("f.items")
	var seen_rect := get_global_transform_with_canvas().affine_inverse() * get_viewport_rect()   # что на экране
	var wall_pieces: Array = dungeon.pieces(state.get("obstacles", []), seen_rect.grow(80.0))
	_update_wall_layer()                       # объёмные стены — слоем под существами; за стеной стоящих — ещё раз после
	for o in state.get("obstacles", []):
		if o["kind"] == "turret" and not o.get("hidden"):
			dungeon.turret(self, o)
	_lap("f.walls")
	for m in state.get("mobs", []):
		_draw_mob(m, t, now)
		fx.zap(self, glow.rec, m, now)    # «Статика»: моб выстрелил в мага — молния в моба
	_lap("f.mobs")
	var shot_r := float(fx.cfg("MOB_SHOT_R"))
	for sh in state.get("mob_shots", []):
		var c := Vector2(sh["x"], sh["y"])
		if sh.get("look") == "rock":          # камень трента
			earth.rock(self, c, int(sh.get("id") if sh.get("id") != null else 0), now)
			continue
		draw_circle(c, shot_r + 1, Fx.INK)
		draw_circle(c, shot_r, Fx.rgb(fx.cfg("SEED_COLOR" if sh.get("owner") else "MOB_SHOT_COLOR"), Color8(170, 230, 90)))
		draw_circle(c, int(shot_r / 2), Color8(250, 255, 230))
	var br := float(fx.cfg("BULLET_R"))
	for bl in state.get("bullets", []):
		var ang: float = bl["a"] if bl.get("a") != null else (0.0 if str(bl.get("owner", "")).begins_with("blue") else PI)
		if bl.get("drop"):
			fx.drop(self, bl["x"], bl["y"], ang)
		elif bl.get("style") != null:        # копьё, камень, серп, сгусток — свой вид
			shot_styles.shot(self, bl, ang, now)
		else:
			var r := br * float(fx.params("bullets")["pellet_scale"]) if bl.get("pellet") else br   # дробинки картечи мельче
			fx.bullet(self, glow.rec, bl["x"], bl["y"], ang, by_id.get(str(bl.get("owner"))), now, int(bl.get("id") if bl.get("id") != null else 0), r)
	for ring in state.get("rings", []):
		fx.fire_ring(self, ring, now)
	_lap("f.shots")
	var players: Array = state.get("players", [])
	for st in state.get("sentries", []):   # трент-часовой Земли
		earth.sentry(self, st, _owner_color(st.get("owner")), now)
	for sm in state.get("summons", []):    # ястреб Ветра — со зоной, путём и молнией; прочие — пока кружком
		if sm.get("kind") == "hawk":
			wind.hawk(self, glow.rec, sm, now)
		elif sm.get("kind") == "avatar":
			_draw_avatar(sm, now)
		else:
			_draw_summon_simple(sm)
	for p in players:                      # лассо — под магами: от того, кто тянет, к пойманному
		if p.get("effects") is Dictionary and p["effects"].has("lassoed"):
			var puller = _player(p.get("lasso_by"))
			if puller == null:
				puller = _nearest_foe(p, players)
			if puller != null:
				fx.lasso(self, p, puller, TEAM.get(str(puller.get("team", puller["id"])), Color.WHITE), now)
	for ft in state.get("fire_trail", []):
		fx.wings_trail(self, ft, now)
	for sm in state.get("smokes", []):     # дым — под магами
		fx.smoke(self, sm, now)
	for p in players:
		if p.get("hidden"):
			continue
		var pr := float(p.get("r", 12))
		if float(p.get("ash", 0)) > 0 and p.get("dead") == null:       # «Из пепла»: свечение за магом
			fx.ash_ward_back(self, Vector2(p["x"], p["y"]), pr, now)
		if p.get("ash_rise") != null:                                  # возрождение: взрыв, костёр, крылья
			fx.ash_rise(self, Vector2(p["x"], p["y"]), pr, float(p["ash_rise"]))
			if float(p["ash_rise"]) < Fx.ASH_APPEAR:                   # ещё в огне — мага не видно
				continue
		if p.get("wings") != null and p.get("dead") == null:           # «Огненные крылья»: крылья за магом
			fx.wings_flight(self, Vector2(p["x"], p["y"]), pr, float(p["wings"]), now)
		_draw_player(p, players, t, now)
	if not wall_pieces.is_empty():
		var feet := []
		for p in players:
			if p.get("dead") == null:
				feet.append([p["x"], p["y"], p.get("r", 12)])
		for m in state.get("mobs", []):
			feet.append([m["x"], m["y"], m["r"]])
		dungeon.draw_pieces(self, dungeon.pieces_over(wall_pieces, feet))
	var torches = level.get("torches", [])
	for i in torches.size():                # факелы — на гранях стен (мета уровня)
		dungeon.torch(self, Vector2(torches[i][0], torches[i][1]), i, now)
	_lap("f.units")
	for b in state.get("beams", []):       # лучи — поверх магов
		props.beam(self, b, _owner_color(b.get("owner")), now)
	for p in players:                      # луч Света (основная атака): от мага до конца из снимка
		if p.get("ray") is Array and p.get("dead") == null:
			props.hero_ray(self, p, _hero_color(p), now)
	for c in state.get("clones", []):      # двойники — как маги, с полоской хозяина
		_draw_clone(c, players, t, now)
	for p in players:                      # «Воздушная петля»: поводок поверх магов, цвет — героя соперника
		if p.get("tether") is Array:
			var foe = _nearest_foe(p, players)
			wind.tether(self, p, _hero_color(foe if foe != null else p), now)
	for p in players:                      # «Кража скорости»: искорки от соперника к Земле
		var qs = p.get("effects", {}).get("quickstep") if p.get("effects") is Dictionary else null
		if qs != null and fx.since_start("quickstep", float(qs)) < 0.8:
			var src = _nearest_foe(p, players)
			if src != null:
				earth.steal_stream(self, Vector2(src["x"], src["y"]), Vector2(p["x"], p["y"]),
					fx.since_start("quickstep", float(qs)) / 0.8,
					Fx.rgb(fx.params("earth").get("steal"), Color8(130, 220, 120)))
	for p in players:                      # «Откат»: куда маг вернётся — только свой и пока мышь на ячейке «Отката»
		if p.get("ghost") is Array and me != null and str(p["id"]) == str(me) and hover_kind == "rewind":
			dark.ghost(self, p, _hero_color(p), now)
	for f in state.get("hands", []):       # схватившие руки — пальцы поверх мага
		dark.grips(self, f, now)
	var under := []                        # кроны — поверх всех; над кем-то — полупрозрачные
	for p in players:
		if p.get("dead") == null:
			under.append([p["x"], p["y"], p.get("r", 12)])
	for m in state.get("mobs", []):
		under.append([m["x"], m["y"], m["r"]])
	var trees := []
	for o in state.get("obstacles", []):
		if o["kind"] == "tree" and not o.get("hidden"):
			trees.append(o)
	trees.sort_custom(func(x, y): return x["y"] < y["y"])
	for o in trees:
		_draw_tree(o, heroes, under)
	for p in players:                      # касты Ветра: телепорт, порыв, кража из магазина
		var cast = p.get("cast")
		if not cast is Dictionary:
			continue
		var is_me := me == null or str(p["id"]) == str(me)
		if _hidden_now(p) and not is_me:
			continue
		var cdt: Dictionary = cast
		var ck := clampf(float(cdt.get("p", 0)), 0.0, 1.0)
		var cpos := Vector2(p["x"], p["y"])
		var ccol := _hero_color(p)
		var ckind := str(cdt.get("kind", ""))
		if ckind == "teleport":
			wind.teleport_cast(self, cpos, float(p["r"]), ck, p.get("aim"), now, ccol,
				float(fx.cfg("TELEPORT_DIST")))
		elif ckind == "gust":
			wind.gust_cast(self, cpos, float(p["r"]), ck, now, ccol)
		elif ckind == "shopsteal":
			wind.shopsteal_cast(self, cpos, _foe_shop(p), float(p["r"]), ck, now, ccol)
	for p in players:                      # вспышки срабатывания артефактов поверх деревьев
		var fire = p.get("fire_fx")
		if not fire is Dictionary:
			continue
		var is_me := me == null or str(p["id"]) == str(me)
		if _hidden_now(p) and not is_me:
			continue
		var f: Dictionary = fire
		var k := clampf(float(f.get("age", 0)) / float(fx.cfg("FIRE_FX_TIME")), 0.0, 1.0)
		var origin := Vector2(f["x"], f["y"])
		var kind := str(f.get("kind", ""))
		if kind == "trial":               # «Испытание»: рывок и удар мечом
			fx.release_trial(self, glow.rec, k, origin, Vector2(p["x"], p["y"]), float(p["r"]))
		elif kind == "mirage":            # каст «Миража»: два золотых кольца
			fx.release_mirage(self, glow.rec, k, origin)
		elif kind == "nullified":         # обнулённый каст: иконка, перечёркнутая, серый дымок
			fx.fizzle(self, k, origin, str(f.get("item", "")))
		elif kind == "avatar_jump":       # прыжок в «Ледяной аватар»: как телепорт, только ледяной
			wind.teleport_release(self, origin, Vector2(p["x"], p["y"]), float(p["r"]), float(f.get("age", 0)),
				Color(0.62, 0.88, 1.0))
		elif kind == "teleport":          # телепорт: хлопки на месте и в цели, полоса ветра
			wind.teleport_release(self, origin, Vector2(p["x"], p["y"]), float(p["r"]), float(f.get("age", 0)),
				_hero_color(p))
		elif kind == "gust":              # порыв: кольцо дуг до радиуса порыва
			wind.gust_release(self, origin, float(fx.cfg("GUST_R")), float(f.get("age", 0)), _hero_color(p))
		elif kind in ["spellsteal", "evil_eye"]:   # что-то летит между магами (duel/fx/arts.py); мана — _draw_drains
			_release_stream(kind, k, p, _nearest_foe(p, players), str(f.get("item", "")))
		elif kind == "shopsteal":         # украденное летит из магазина к магу
			wind.shopsteal_release(self, _foe_shop(p), Vector2(p["x"], p["y"]), str(f.get("item", "")),
				float(f.get("age", 0)))
	for a in state.get("acid", []):        # «Ледяной дождь»: наледь, градины, туча
		water.acid(self, a, now)
	for sw in state.get("surges", []):     # «Волна» — катящиеся валы, поверх тех, кого накрывают
		if wave != null:
			wave.surge(self, sw, now, float(fx.cfg("WAVE_WIDTH")))
		else:
			water.surge(self, sw, now)
	for w in state.get("winds", []):       # «Попутный ветер» — полоса потока
		wind.draw_wind(self, w, now)
	for sm in state.get("summons", []):    # орёл ястреба — летает над магами и мобами
		if sm.get("kind") == "hawk":
			wind.hawk_air(self, glow.rec, sm, now)
	_draw_unit_timers(now)
	for b in state.get("blasts", []):      # взрыв ракеты
		fx.blast(self, b, now)
	for rk in state.get("rockets", []):    # ракета в полёте — над всеми
		fx.rocket(self, rk)
	for f in state.get("flasks", []):      # «Склянка с ядом» в полёте — навесом, над всеми
		var fly := float(fx.cfg("FLASK_FLY"))
		Poison.flask(self, Vector2(f["x0"], f["y0"]) - Vector2(0, 18), Vector2(f["x"], f["y"]),
			clampf(float(f.get("t", 0)) / fly, 0.0, 1.0), 90.0, 14.0)
	for m in state.get("mobs", []):        # замахи и удары мобов — поверх магов
		_draw_mob_attack(m)
	for h in state.get("hits", []):        # попадания пуль — поверх всех
		if h.get("style") != null and shot_styles.hit(self, h):
			continue                        # у стиля — своё попадание
		fx.hit(self, glow.rec, h["x"], h["y"], by_id.get(str(h.get("owner"))), str(h.get("on", "")), float(h.get("age", 0)))
	for c in coins:                        # монета за добивание: взлетает с моба и тает ([x, y, сколько, осталось])
		_draw_coin_popup(c)
	for c in chest_pops:                   # награда из сундука: иконка взлетает и тает
		fx.chest_loot(self, font, Vector2(c[0], c[1]), str(c[2]), int(c[3]), float(c[4]))
	_draw_bombs()
	_draw_drains()
	_draw_floaters()
	for b in flask_bursts:                 # склянка разбилась: осколки и мгновенное облако
		Poison.burst(self, Vector2(b[0], b[1]), b[2], b[3] / FLASK_BURST, int(b[0] + b[1]))
	_draw_ranges()
	_draw_shop_hint()


# Монеты за добивание. Партия (play_screen.gd) и ролики (scene_player.gd) отдают сюда события снимков —
# по событию «bounty» [x, y, сколько] монета появляется и живёт COIN_POPUP_TIME (как duel/scene.py и партия).
var coins: Array = []
var chest_pops: Array = []              # награды из сундуков: [x, y, что, сколько, сколько секунд]
var chest_open: Dictionary = {}          # сундук -> секунд с открытия (крышка откидывается)
# Всплывающий урон: клиент сам видит, на сколько упали жизни мага или моба между кадрами (снимки
# интерполируются — урон размазан по кадрам, поэтому падения копятся, пока не стихнут на DMG_QUIET), и выпускает
# цифру над ним; уклонение («Промахи», evade_flash) — «Miss». Видимость — настройка view/damage_numbers.
const DMG_QUIET := 0.12
const DMG_LIFE := 0.9
var _hp_seen := {}                          # "p:id" / "m:id" -> [жизни, evade_flash] прошлого кадра
var _hp_pend := {}                          # ключ -> [накоплено, тихо с, x, y, r, моб ли, копится с]
var _heal_pend := {}                        # то же для лечения (маги): «+N» зелёным
var floaters: Array = []                    # [x, y, текст, цвет, сколько прошло]


var _seen_time := -1.0


func _track_damage(v) -> void:
	var t := float(v.get("time", 0.0)) if v is Dictionary else -1.0
	if not v is Dictionary or t < _seen_time - 0.001:   # сценка пошла заново или другая — жизни «вернулись», это не лечение
		_hp_seen.clear()
		_hp_pend.clear()
		_heal_pend.clear()
	_seen_time = t
	if not v is Dictionary:
		return
	var seen := {}
	for p in v.get("players", []):
		_track_one("p:" + str(p.get("id")), p, false, seen)
	for m in v.get("mobs", []):
		_track_one("m:" + str(m.get("id")), m, true, seen)
	_hp_seen = seen


func _track_one(key: String, u: Dictionary, mob: bool, seen: Dictionary) -> void:
	var hp := float(u.get("hp", 0))
	var ev := float(u.get("evade_flash", 0))
	seen[key] = [hp, ev, float(u.get("max_hp", 0))]
	var old = _hp_seen.get(key)
	if old == null:
		return
	var pos := Vector2(float(u.get("x", 0)), float(u.get("y", 0)))
	var r := float(u.get("r", 14))
	var was := float(old[0])
	if hp < was - 0.001 and u.get("dead") == null:
		_pend_add(_hp_pend, key, was - hp, pos, r, mob)
	elif hp > was + 0.001 and not mob and u.get("dead") == null and was > 0 \
			and float(u.get("max_hp", 0)) == float(old[2]):      # лечение, не воскрешение и не новый уровень
		_pend_add(_heal_pend, key, hp - was, pos, r, mob)
	if ev > float(old[1]) + 0.05:                   # только что увернулся
		floaters.append([pos.x, pos.y - r, "Miss", Color8(170, 220, 255), 0.0])


func _pend_add(pends: Dictionary, key: String, n: float, pos: Vector2, r: float, mob: bool) -> void:
	var pend: Array = pends.get(key, [0.0, 0.0, 0.0, 0.0, r, mob, 0.0])
	pend[0] += n
	pend[1] = 0.0
	pend[2] = pos.x
	pend[3] = pos.y
	pends[key] = pend


# Копилка выпускает цифру, когда падения (или лечение) стихли на DMG_QUIET; непрерывное лечение (банка) —
# не реже раза в DMG_FLUSH, чтобы «+N» шли по ходу, а не одной цифрой в конце.
const DMG_FLUSH := 0.7


func _flush(pends: Dictionary, dt: float, heal: bool) -> void:
	for key in pends.keys():
		var pend: Array = pends[key]
		pend[1] += dt
		pend[6] += dt
		if pend[1] < DMG_QUIET and pend[6] < DMG_FLUSH:
			continue
		var n := roundi(float(pend[0]))
		if n < 1 and pend[1] < DMG_QUIET:
			continue                                     # меньше единицы — копится дальше
		pends.erase(key)
		if n < 1:
			continue
		var col := Color8(120, 235, 110) if heal else (Color8(255, 235, 150) if pend[5] else Color8(255, 110, 90))
		floaters.append([float(pend[2]), float(pend[3]) - float(pend[4]), ("+%d" if heal else "-%d") % n, col, 0.0])


func _tick_damage(dt: float) -> void:
	_flush(_hp_pend, dt, false)
	_flush(_heal_pend, dt, true)
	for f in floaters:
		f[4] += dt
	floaters = floaters.filter(func(f): return f[4] < DMG_LIFE)


func _draw_floaters() -> void:
	if floaters.is_empty() or not bool(Settings.get_value("view", "damage_numbers", true)):
		return
	for f in floaters:
		var k: float = f[4] / DMG_LIFE
		var jit := float(int(f[0] * 7.0 + f[1] * 3.0) % 13 - 6)       # цифры подряд — не друг на друге
		var size := 15 if str(f[2]) == "Miss" else 16
		var pop := 1.0 + 0.35 * maxf(0.0, 1.0 - k * 6.0)                # в начале чуть крупнее
		var fs := int(size * pop)
		var txt: String = f[2]
		var w := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		var at := Vector2(f[0] + jit - w / 2, f[1] - 18 - 34 * (1.0 - pow(1.0 - k, 2)))
		var al := 1.0 if k < 0.6 else 1.0 - (k - 0.6) / 0.4
		draw_string_outline(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 4, Fx.with_a(Fx.INK, 255 * al))
		draw_string(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Fx.with_a(f[3], 255 * al))


var drains: Array = []                     # «Высасывание маны»: [с кого id, кому id, сколько, сколько прошло]
const DRAIN_FX := 1.5
var flask_bursts: Array = []               # разбитые склянки с ядом: [x, y, радиус облака, сколько прошло]
const FLASK_BURST := 0.4
var bombs: Array = []                      # взрывы красных колобков: [x, y, радиус яда, сколько прошло, радиус взрыва]
const BOMB_FX := 0.9
const BOMB_DROPS := 70                     # капель яда при взрыве (гуще — видно, что накрыло всех в радиусе)
const POISON := Color8(120, 220, 70)


# Взрыв красного колобка: вспышка до радиуса взрыва (урон магам) и капли яда, разлетающиеся до радиуса яда;
# пузырьки на отравленных — _poison.
func _draw_bombs() -> void:
	for b in bombs:
		var k: float = b[3] / BOMB_FX
		var o := Vector2(b[0], b[1])
		var a := 1.0 - k
		var kb := minf(1.0, k * 3.0)                    # вспышка — быстро
		var rb: float = float(b[4]) * (1.0 - pow(1.0 - kb, 2.0))
		draw_circle(o, rb, Fx.with_a(Color8(255, 150, 60), 150 * (1.0 - kb)))
		draw_arc(o, rb, 0, TAU, 48, Fx.with_a(Color8(220, 50, 40), 230 * (1.0 - kb)), 4)
		var kp := 1.0 - pow(1.0 - minf(1.0, k * 1.4), 2.0)
		draw_circle(o, float(b[2]) * kp, Fx.with_a(POISON, 45 * a))     # облачко яда — весь радиус отравы
		draw_arc(o, float(b[2]) * kp, 0, TAU, 64, Fx.with_a(POISON, 110 * a), 2)
		for i in BOMB_DROPS:                            # капли яда летят наружу и падают — по всей площади
			var h := fposmod(sin(i * 12.9 + float(b[1])) * 43758.5, 1.0)
			var h2 := fposmod(sin(i * 7.3 + float(b[0])) * 24634.6, 1.0)
			var ang: float = TAU * i / float(BOMB_DROPS) + h * 0.4
			var d: float = float(b[2]) * sqrt(0.04 + 0.96 * h2) * kp
			var up: float = sin(minf(1.0, k * 1.4) * PI) * (14.0 + 10.0 * h)
			var at := o + Vector2(cos(ang), sin(ang)) * d - Vector2(0, up)
			draw_rect(Rect2(at - Vector2(2, 2), Vector2(4, 4)), Fx.with_a(POISON, 240 * a))
			if k > 0.7:                                 # упала — пятнышко
				draw_circle(o + Vector2(cos(ang), sin(ang)) * d, 4, Fx.with_a(POISON, 120 * a))


# «Высасывание маны»: над целью вспыхивает синяя воронка, от неё к магу по спирали течёт струя огоньков
# (у цели крупные, к магу тают), маг вспыхивает синим кольцом, над ним всплывает «+N mana».
const DRAIN_BLUE := Color8(90, 150, 255)
const DRAIN_LIGHT := Color8(190, 220, 255)


func _draw_drains() -> void:
	if drains.is_empty():
		return
	var by_id := {}
	for p in state.get("players", []):
		by_id[str(p["id"])] = p
	for d in drains:
		var from = by_id.get(d[0])
		var to = by_id.get(d[1])
		if from == null or to == null:
			continue
		var k: float = d[3] / DRAIN_FX
		var a := Vector2(from["x"], from["y"])
		var b := Vector2(to["x"], to["y"])
		var ra := float(from.get("r", 14))
		var rb := float(to.get("r", 14))
		if k < 0.45:                                      # воронка над целью: кольца сжимаются и крутятся
			var kv := k / 0.45
			var al := sin(kv * PI)
			var c := a - Vector2(0, ra * 0.2)
			for i in 3:
				var rr := ra * (2.2 - 0.5 * i) * (1.0 - 0.35 * kv)
				var ang: float = float(d[3]) * (6.0 + i * 2.0)
				draw_arc(c, rr, ang, ang + PI * 1.3, 24, Fx.with_a(Fx.INK, 160 * al), 4)
				draw_arc(c, rr, ang, ang + PI * 1.3, 24, Fx.with_a(DRAIN_BLUE if i != 1 else DRAIN_LIGHT, 220 * al), 2)
			draw_circle(c, ra * 0.5 * (1.0 - kv), Fx.with_a(DRAIN_LIGHT, 120 * al))
		var beam = Sheets.of(assets).texture("mana_beam") if assets != null else null
		if beam != null and k > 0.1:                      # лента маны (лист RD, 16 кадров): тянется от цели к магу
			var kb := (k - 0.1) / 0.9
			var grow := minf(1.0, kb / 0.3)
			var al := 1.0 if kb < 0.7 else 1.0 - (kb - 0.7) / 0.3
			var full := (b - a).length()
			var len := full * grow
			var th := 30.0 * (1.0 if kb < 0.7 else 0.4 + 0.6 * al)        # к концу истончается
			var frame := int(d[3] * 16.0) % 16
			var seg := 96.0 * th / 64.0                                    # клетка листа 96×64 — в толщину ленты
			draw_set_transform(a, (b - a).angle(), Vector2.ONE)
			var x := 0.0
			while x < len:
				var w := minf(seg, len - x)
				draw_texture_rect_region(beam, Rect2(x, -th / 2, w, th), Rect2(frame * 96, 0, 96.0 * w / seg, 64),
					Color(1, 1, 1, 0.9 * al))
				x += seg
			draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)
		if k > 0.55:                                      # приход: кольцо на маге и «+N mana»
			var kr := (k - 0.55) / 0.45
			var al := 1.0 - kr
			draw_arc(b, rb + 4 + 14 * kr, 0, TAU, 32, Fx.with_a(DRAIN_BLUE, 230 * al), 3)
			draw_circle(b, rb + 2, Fx.with_a(DRAIN_BLUE, 60 * al))
			if int(d[2]) > 0:
				var txt := "+%d mana" % int(d[2])
				var at := b + Vector2(-font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 14).x / 2, -rb - 26 - 18 * kr)
				draw_string_outline(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, 3, Fx.with_a(Fx.INK, 255 * al))
				draw_string(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Fx.with_a(DRAIN_LIGHT, 255 * al))


# Яд «Склянки» Тьмы: на тике — полупрозрачное зелёное пламя (venom_fx), между тиками тлеет у ног.
func _venom(u: Dictionary, feet: Vector2, r: float, now: float) -> void:
	if float(u.get("venom", 0)) <= 0 and float(u.get("venom_fx", 0)) <= 0:
		return
	var tex = Sheets.of(assets).texture("poison_flame") if assets != null else null
	var fx_left := float(u.get("venom_fx", 0))
	if fx_left > 0:
		Poison.flame(self, tex, feet, r, 1.0 - fx_left / float(fx.cfg("FLASK_FX")), now)
	else:
		Poison.smoulder(self, tex, feet, r, now)


# Яд: пузырьки всплывают от ног (feet — units.feet) вдоль модели и лопаются (effects/poison.json).
func _poison(feet: Vector2, r: float, now: float, id: int) -> void:
	var P: Dictionary = fx.params("poison")
	var n := int(P["bubbles"])
	var speed := float(P["speed"])
	for i in n:
		var ph := fposmod(now * speed + float(i) / n + id * 0.37, 1.0)
		var x := feet.x + (fposmod(sin(id * 3.1 + i * 7.7 + floor(now * speed + float(i) / n)) * 917.0, 1.0) - 0.5) \
			* r * float(P["spread"])
		var y := feet.y - r * float(P["start"]) - ph * r * float(P["rise"])
		var s := lerpf(float(P["size_from"]), float(P["size_to"]), ph)
		draw_rect(Rect2(Vector2(x, y) - Vector2(s, s) / 2, Vector2(s, s)), Fx.with_a(POISON, float(P["alpha"]) * (1.0 - ph)))


func on_events(evs: Array) -> void:
	for ev in evs:
		if ev is Array and ev.size() >= 5 and ev[0] == "mob_bomb":     # взрыв красного колобка [x, y, яд, взрыв]
			bombs.append([float(ev[1]), float(ev[2]), float(ev[3]), 0.0, float(ev[4])])
		if ev is Array and ev.size() >= 4 and ev[0] == "manadrain":     # [с кого, кому, сколько маны]
			drains.append([str(ev[1]), str(ev[2]), int(ev[3]), 0.0])
		if ev is Array and ev.size() >= 4 and ev[0] == "flask_burst":   # склянка разбилась [x, y, радиус]
			flask_bursts.append([float(ev[1]), float(ev[2]), float(ev[3]), 0.0])
		if ev is Array and ev.size() >= 5 and ev[0] == "chest":         # сундук открыт [маг, награда, сколько, сундук]
			var at = _chest_at(ev[4])
			if at is Vector2:
				chest_pops.append([at.x, at.y, str(ev[2]), int(ev[3]), 0.0])
				chest_open[str(ev[4])] = 0.0
		if ev is Array and ev.size() >= 4 and ev[0] == "bounty":
			coins.append([float(ev[1]), float(ev[2]), int(ev[3]), float(fx.cfg("COIN_POPUP_TIME")) if fx != null else 0.9])


func tick(dt: float) -> void:
	_update_shade()
	for k in chest_open:
		chest_open[k] += dt
	for c in chest_pops:
		c[4] += dt
	chest_pops = chest_pops.filter(func(c): return c[4] < float(fx.cfg("CHEST_POPUP_TIME")) if fx != null else false)
	for b in bombs:
		b[3] += dt
	bombs = bombs.filter(func(b): return b[3] < BOMB_FX)
	_tick_damage(dt)
	for d in drains:
		d[3] += dt
	drains = drains.filter(func(d): return d[3] < DRAIN_FX)
	for b in flask_bursts:
		b[3] += dt
	flask_bursts = flask_bursts.filter(func(b): return b[3] < FLASK_BURST)
	for c in coins:
		c[3] -= dt
	coins = coins.filter(func(c): return c[3] > 0)


# Подпись под магазином, рядом с которым стоит свой маг: «E: shop» — как его открыть (открыт — не нужна).
func _draw_shop_hint() -> void:
	var p = _player(me)
	if shop_key == "" or shop_open or p == null or not p.get("in_shop") or assets == null:
		return
	for s in state.get("shops", []):
		if str(s.get("kind")) != str(p.get("shop")):
			continue
		var txt: String = assets.text_args("shop.open_hint", {"key": shop_key})
		var fs := 15
		var tw := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		var at := Vector2(float(s["x"]) - tw / 2, float(s["y"]) + float(s.get("r", 18)) + 18)
		draw_string_outline(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 3, Fx.INK)
		draw_string(font, at, txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color8(255, 222, 140))
		return


# Монета «+15» над добитым мобом (duel/ui/play.py): поднимается на 26 пикс, последние 0.5 с тает.
func _draw_coin_popup(c) -> void:
	if not c is Array or c.size() < 4:
		return
	var life: float = float(fx.cfg("COIN_POPUP_TIME"))
	var left: float = float(c[3])
	var a := clampf(left / 0.5, 0.0, 1.0)
	var rise := (1 - left / life) * 26
	var txt := "+%d" % int(c[2])
	var fs := 18
	var tw := font.get_string_size(txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	var w := tw + 22
	var center := Vector2(float(c[0]), float(c[1]) - 10 - rise)
	var x0 := center.x - w / 2
	var money := Fx.rgb(fx.cfg("MONEY_COLOR"))
	var cc := Vector2(x0 + 9, center.y)          # монета — как fx.coin, но с прозрачностью
	draw_circle(cc, 8, Color(Color8(120, 82, 20), a))
	draw_arc(cc, 8, 0, TAU, 24, Color(money, a), 2)
	draw_circle(cc - Vector2(8, 8) * 0.3, 2, Color(Color8(255, 245, 190), a))
	draw_string(font, Vector2(x0 + 20, center.y + fs * 0.36), txt, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(money, a))


# Радиусы из «Дополнительно»: каст — пунктиром, удар — сплошной, агр мобов — точками.
func _draw_ranges() -> void:
	var p = _player(me)
	if p == null:
		return
	var pos := Vector2(p["x"], p["y"])
	if bool(Settings.get_value("view", "cast_range", true)) and assets != null:
		var items: Dictionary = assets.content.get("items", {})
		for kind in p.get("items", []):
			var r = items.get(kind, {}).get("range") if items.get(kind) is Dictionary else null
			if r is float or r is int:
				_ring(pos, float(r), Color8(150, 200, 255), true)
	if bool(Settings.get_value("view", "attack_range", true)):
		var cfg: Dictionary = assets.content.get("config", {}) if assets != null else {}
		_ring(pos, float(p.get("r", 18)) + float(cfg["MELEE_RANGE"]), Color8(235, 235, 235), false)
	if armed_kind != null and assets != null:          # каст взведён: дальность вокруг мага и куда он упадёт
		var info = assets.content.get("items", {}).get(str(armed_kind), {})
		var rr = info.get("range") if info is Dictionary else null
		var area = info.get("area") if info is Dictionary else null
		var aim_color := Color8(255, 220, 120)
		var at := aim_pos
		if rr is float or rr is int:
			draw_arc(pos, float(rr), 0, TAU, 96, aim_color, 2.0)
			if pos.distance_to(at) > float(rr):           # дальше дальности каст не уходит — как на сервере
				at = pos + (at - pos).normalized() * float(rr)
		var tgt = _cast_target(info, at, p)
		if tgt != null:                            # целевой каст («Заморозка», «Испытание»): кольцо на том, в кого уйдёт
			draw_arc(Vector2(tgt["x"], tgt["y"]), float(tgt.get("r", 16)) + 6.0, 0, TAU, 48, aim_color, 3.0)
		if area is float or area is int:
			draw_circle(at, float(area), Fx.with_a(aim_color, 40))
			draw_arc(at, float(area), 0, TAU, 64, aim_color, 2.0)
		elif rr is float or rr is int:
			draw_circle(at, 5.0, aim_color)
	if bool(Settings.get_value("view", "aggro_range", false)):
		for m in state.get("mobs", []):
			if not m.get("by_land"):           # пачка с землёй злится по земле, не по радиусу — круга нет
				_ring(Vector2(m["x"], m["y"]), float(m.get("sight", 180)), Color8(255, 210, 90), true)


# Цель целевого каста у точки at — как на сервере (find_target): ближайший к точке враг или моб (по флагам
# targets) в круге TARGET_RADIUS; null — цели нет, каст уйдёт впустую.
func _cast_target(info, at: Vector2, me_p: Dictionary):
	var flags = info.get("targets", []) if info is Dictionary else []
	if not flags is Array or flags.is_empty():
		return null
	var cfg: Dictionary = assets.content.get("config", {})
	var radius := float(cfg["TARGET_RADIUS"])
	var units := []
	if "foe" in flags:
		for q in state.get("players", []):
			if str(q.get("team", q.get("id"))) != str(me_p.get("team", me_p.get("id"))) and q.get("dead") == null:
				units.append(q)
	if "mob" in flags:
		units += state.get("mobs", [])
	var best = null
	var best_d := INF
	for u in units:
		var d := at.distance_to(Vector2(u["x"], u["y"]))
		if d <= radius + float(u.get("r", 16)) and d < best_d:
			best = u
			best_d = d
	return best


func _ring(c: Vector2, r: float, color: Color, dotted: bool) -> void:
	if r <= 0:
		return
	if dotted:
		var step := 0.32
		var a := 0.0
		while a < TAU:
			draw_arc(c, r, a, a + step * 0.55, 8, color, 1.0)
			a += step
	else:
		draw_arc(c, r, 0, TAU, 96, color, 1.0)


# Земля, на которой растёт дерево или лежит камень (render.tree_ground): look — "blue", "red/2", …
func _tree_ground(look, heroes: Dictionary) -> String:
	var side := str(look if look != null else "").split("/")[0]
	if not side in ["blue", "red"]:
		return "neutral"
	var g := _ground(heroes.get(side))
	return g if g != "" else "neutral"


func _named(prefix: String, ground: String) -> String:
	var name := "%s_%s" % [prefix, ground]
	return name if units.has(name) else prefix + "_neutral"


# Колонна арены: тень, постамент, статуя и полупрозрачный камень поверх (render.draw_column).
func _draw_column(ci: CanvasItem, o: Dictionary) -> void:
	var pos := Vector2(o["x"], o["y"])
	var r: float = o["r"]
	_fx_ellipse(ci, pos + Vector2(0, r * 0.55), r + 4, r * 0.35, Color8(16, 12, 20))
	_fx_ellipse(ci, pos + Vector2(0, r * 0.6), r + 2, r * 0.275, Color8(110, 110, 120))
	var name := "mob_weak_ranged" if str(o.get("look")) == "ranged" else "mob_weak_melee"
	units.draw_unit(ci, name, pos, r, "idle", false, false, int(o.get("facing", 1)) < 0)
	ci.draw_circle(pos, r + 1, Color(150.0 / 255, 150.0 / 255, 160.0 / 255, 170.0 / 255))


func _fx_ellipse(ci: CanvasItem, c: Vector2, rx: float, ry: float, color: Color) -> void:
	var pts := PackedVector2Array()
	for i in 20:
		pts.append(c + Vector2(cos(TAU * i / 20.0) * rx, sin(TAU * i / 20.0) * ry))
	Fx._poly(ci, pts, color)


func _outline(pts, color: Color, width := 1.0) -> void:
	var arr: PackedVector2Array = pts if pts is PackedVector2Array else PackedVector2Array(pts)
	if arr.size() > 1:
		draw_polyline(arr + PackedVector2Array([arr[0]]), color, width)


# Каменная стенка: кладка поперёк прицела, трещины по урону, белая вспышка, полоса цвета хозяина.
func _draw_wall_block(o: Dictionary) -> void:
	var length: float = o.get("len", 0.0)
	if length <= 0:
		return
	var a: float = o["angle"]
	var half: float = o["r"]
	var dir := Vector2(cos(a), sin(a))
	var nrm := Vector2(-dir.y, dir.x)
	var origin := Vector2(o["x"], o["y"])
	var pt := func(t: float, s: float) -> Vector2:
		return origin + dir * t + nrm * s
	var stone := Color8(128, 126, 134)
	var stone_dark := Color8(86, 84, 94)
	var stone_light := Color8(170, 168, 178)
	var white: bool = float(o.get("flash", 0)) > 0
	Fx._poly(self, [pt.call(-2, -half - 2), pt.call(length + 2, -half - 2), pt.call(length + 2, half + 2),
		pt.call(-2, half + 2)], Color8(16, 12, 20))
	var outline := [pt.call(0, -half), pt.call(length, -half), pt.call(length, half), pt.call(0, half)]
	Fx._poly(self, outline, Color8(235, 235, 240) if white else stone)
	var brick := maxf(14.0, half * 1.6)
	var rows := [[-half, 0.0], [0.0, half]]
	for row in 2:
		var s0: float = rows[row][0]
		var s1: float = rows[row][1]
		var t := -brick / 2.0 if row == 0 else 0.0
		while t < length:
			var a0 := maxf(0.0, t)
			var a1 := minf(length, t + brick)
			if a1 - a0 > 2:
				var shade := stone_light if (int(t / brick) + row) % 2 else stone
				Fx._poly(self, [pt.call(a0 + 1, s0 + 1), pt.call(a1 - 1, s0 + 1), pt.call(a1 - 1, s1 - 1),
					pt.call(a0 + 1, s1 - 1)], Color8(235, 235, 240) if white else shade)
			t += brick
	_outline(outline, stone_dark, 2)
	if o.get("owner") != null:             # чья стенка — полоса цвета хозяина по верху
		draw_line(pt.call(2, -half + 1), pt.call(length - 2, -half + 1), _owner_color(o["owner"]), 2)
	var hp = o.get("hp")
	var top = o.get("max_hp")
	if hp != null and top:
		var cracks := int(round((1.0 - float(hp) / float(top)) * 4))
		for k in cracks:
			var t := length * (k + 1) / float(cracks + 1)
			draw_polyline(PackedVector2Array([pt.call(t - 4, -half + 2), pt.call(t + 3, -2), pt.call(t - 2, 3),
				pt.call(t + 4, half - 2)]), Color8(40, 36, 44), 2)


func _draw_rock(ci: CanvasItem, o: Dictionary, heroes: Dictionary) -> void:
	var name := _named("rock", _tree_ground(o.get("look"), heroes))
	var sz: Vector2 = units.image_size(name)
	var base: float = units.info[name].get("base", sz.y)
	units.draw_single(ci, name, Vector2(int(o["x"]) - int(sz.x / 2), int(o["y"] + o["r"] * 0.7) - base))


func _draw_tree(o: Dictionary, heroes: Dictionary, under: Array) -> void:
	var prefix := "tree2" if str(o.get("look", "")).ends_with("/2") else "tree"
	var name := _named(prefix, _tree_ground(o.get("look"), heroes))
	var sz: Vector2 = units.image_size(name)
	var base: float = units.info[name].get("base", sz.y)
	var x: int = int(o["x"]) - int(sz.x / 2)
	var y: int = int(o["y"]) + int(o["r"]) - int(base)
	if float(o.get("flash", 0)) > 0:       # от удара вздрагивает
		x += 1 if int(float(o["flash"]) * 60) % 2 else -1
	var hidden := false
	for b in under:
		if x < b[0] + b[2] and b[0] - b[2] < x + sz.x and y < b[1] + b[2] and b[1] - b[2] < o["y"]:
			hidden = true
			break
	units.draw_single(self, name, Vector2(x, y), Vector2.ZERO, TREE_SEE_THROUGH if hidden else 1.0)


func _draw_shop(ci: CanvasItem, shop: Dictionary) -> void:
	var hero = shop.get("hero")
	var name := "shop_%s" % hero if hero != null and units.has("shop_%s" % hero) else "shop_neutral"
	var top: float = maxf(int(shop["y"] + shop["r"]) - SHOP_SIZE, HUD_H)
	units.draw_single(ci, name, Vector2(int(shop["x"]) - SHOP_SIZE / 2, top), Vector2(SHOP_SIZE, SHOP_SIZE))


func _draw_mob(m: Dictionary, t: float, now: float) -> void:
	var name := "mob_%s_%s" % [m.get("tier", "weak"), "ranged" if m.get("ranged") else "melee"]
	if m.get("roll"):                       # лагерь колобков: маленькие — mob_roll, красный — mob_bomb
		name = "mob_bomb" if m.get("bomb") else "mob_roll"
	var boss = m.get("boss")
	var bdata: Dictionary = fx.cfg("BOSSES").get(str(boss), {}) if boss != null else {}
	if not bdata.is_empty():                # босс: лист-заглушка из BOSSES, свой тон
		name = str(bdata["sprite"])
	if not units.has(name):
		name = "mob_%s_melee" % m.get("tier", "weak")
	var zombie = m.get("zombie")
	var pos := Vector2(m["x"], m["y"])
	var tint := Color8(140, 235, 120) if zombie else Color.WHITE
	if not bdata.is_empty():
		tint = Fx.rgb(bdata["tint"], Color.WHITE)
		_boss_marks(m, pos, now)
	var rise := float(fx.cfg("ZOMBIE_RISE"))
	var since := float(m.get("zombie_age", float(fx.cfg("ZOMBIE_TIME")) - float(m.get("zombie_life", 0)))) if zombie else 99.0
	if zombie and since < rise:            # превращение: руны, туман, корчится и зеленеет
		var k := maxf(0.0, since / rise)
		dark.zombie_rise(self, pos, float(m["r"]), k, _owner_color(zombie))
		var tw := int(float(fx.params("zombie").get("twitch", 2)) * sin(since * 40) * (1 - k))
		var at := pos + Vector2(tw, 0)
		units.draw_unit(self, name, at, m["r"], units.mob_frame(name, m, t), float(m.get("flash", 0)) > 0)
		units.draw_unit(self, name, at, m["r"], units.mob_frame(name, m, t), false, false, false,
			Color(140.0 / 255, 235.0 / 255, 120.0 / 255, k))
		dark.zombie_mist(self, pos, float(m["r"]), k)
	else:
		if zombie:                          # зомби Тьмы: слабое облако и кольцо хозяина
			var zr := float(m["r"])
			draw_circle(pos, zr + 8, Fx.with_a(Color8(120, 220, 90), float(fx.params("zombie").get("aura_alpha", 60))))
			draw_arc(pos, zr + 8, 0, TAU, 32, _owner_color(zombie), 3)
		var wet := _wet(pos)
		var mr := float(m["r"])
		var fuse := float(m.get("fuse", 0))
		var blink := false
		if fuse > 0:                         # красный колобок: фитиль — раздувается, трясётся, мигает всё чаще
			mr *= 1.0 + 0.35 * fuse
			if m.get("leap") == null:        # в прыжке уже не трясётся
				pos += Vector2(sin(now * 70.0) * 2.5 * fuse, cos(now * 53.0) * 1.5 * fuse)
			blink = sin(now * (10.0 + 40.0 * fuse)) > 0.3
		if m.get("leap") != null:            # маленький колобок прыгает в мага: дуга вверх, тень на земле
			var hop := sin(clampf(float(m["leap"]), 0.0, 1.0) * PI)
			draw_set_transform(pos + Vector2(0, mr * 0.85), 0, Vector2(1.0, 0.35))
			draw_circle(Vector2.ZERO, mr * (0.9 - 0.3 * hop), Color(0, 0, 0, 0.35 - 0.15 * hop))
			draw_set_transform(Vector2.ZERO, 0, Vector2.ONE)
			pos.y -= hop * mr * 1.3
		units.draw_unit(self, name, pos, mr, units.mob_frame(name, m, t), float(m.get("flash", 0)) > 0 or blink,
			false, false, tint, wet)
		if wet:
			_wade(pos, float(m["r"]), now, int(m.get("id") if m.get("id") != null else 0))
	_venom(m, units.feet(name, pos, float(m["r"])), float(m["r"]), now)
	if m.get("burning") == true:           # горит на жгущей земле — пламенем стихии того, кто жжёт
		fx.burn(self, pos, float(m["r"]), _land_burner_hero(), now)
	if float(m.get("poison", 0)) > 0:      # яд красного колобка — зелёные пузырьки
		_poison(units.feet(name, pos, float(m["r"])), float(m["r"]), now, int(m.get("id") if m.get("id") != null else 0))
	if float(m.get("frozen", 0)) > 0:      # «Заморозка» и на мобов
		fx.freeze(self, pos, float(m["r"]), fx.since_start("freeze", float(m["frozen"])), float(m["frozen"]), now)
	if float(m.get("peace", 0)) > 0:       # «Мир с мобами»: белый флажок
		dark.peace_flag(self, pos.x, pos.y - float(m["r"]), 1 - float(m["peace"]) / float(fx.cfg("PEACE_FX")), now)
	if float(m.get("swap", 0)) > 0 and m.get("swap_by"):   # «Мобы на соперника»
		dark.mobswap(self, pos, float(m["r"]), 1 - float(m["swap"]) / float(fx.cfg("MOBSWAP_FX")),
			m.get("swap_dir"), _owner_color(m["swap_by"]), now)
	var color: Color
	if m.get("zombie"):
		color = TEAM.get(_team_of(m["zombie"]), Color.WHITE)
	elif m.get("target"):
		color = TEAM.get(_team_of(m["target"]), Color.WHITE)
	else:
		color = Fx.rgb(fx.cfg("MOB_TIER_COLORS").get(str(m.get("tier"))), Fx.rgb(fx.cfg("MOB_IDLE_COLOR")))
	fx.hp_bar(self, pos.x, fx.hp_bar_top(pos.y, m["r"]), float(m.get("hp", 0)), float(m.get("max_hp", 1)), 0,
		color, float(m.get("flash", 0)) > 0, font)


# Босс: кольцо-знак под ним и мигающая стрелка замаха рывка (куда побежит).
func _boss_marks(m: Dictionary, pos: Vector2, now: float) -> void:
	var P: Dictionary = fx.params("boss")
	var r := float(m["r"])
	draw_arc(pos, r + float(P["ring_pad"]), 0, TAU, 40, Fx.rgb(P["ring_color"], Color.ORANGE), float(P["ring_width"]))
	if m.get("dash") == "windup" and m.get("dash_dir") != null and sin(now * float(P["arrow_blink"])) > -0.2:
		var dir := Vector2.from_angle(float(m["dash_dir"]))
		var a := pos + dir * (r + 6)
		var b := a + dir * float(P["arrow_len"])
		var col := Fx.rgb(P["arrow_color"], Color.RED)
		draw_line(a, b, Fx.INK, float(P["arrow_width"]) + 3)
		draw_line(a, b, col, float(P["arrow_width"]))
		var side := dir.orthogonal() * float(P["arrow_head"]) * 0.6
		draw_colored_polygon(PackedVector2Array([b + dir * float(P["arrow_head"]), b + side, b - side]), col)


func _player(pid):
	for p in state.get("players", []):
		if pid != null and str(p["id"]) == str(pid):
			return p
	return null


func _nearest_foe(p: Dictionary, players: Array):
	var best = null
	var bd := INF
	for q in players:
		if str(q.get("team", q["id"])) != str(p.get("team", p["id"])):
			var d := Vector2(p["x"], p["y"]).distance_squared_to(Vector2(q["x"], q["y"]))
			if d < bd:
				bd = d
				best = q
	return best


# Кто сейчас у «Стены деревьев» (для тряски кустов): [где, радиус, враг ли хозяину стены, идёт ли].
# Невидимок нет — кусты их не выдают.
func _thicket_bodies(o: Dictionary) -> Array:
	var team := _team_of(o.get("owner"))
	var out := []
	for p in state.get("players", []):
		var eff: Dictionary = p.get("effects", {})
		if p.get("dead") != null or p.get("hidden") or eff.has("invisible"):
			continue
		out.append([Vector2(p["x"], p["y"]), float(p.get("r", 14)), str(p.get("team", p["id"])) != team,
			bool(p.get("moving"))])
	return out


# Чей это игрок («blue2» — союзник синих) -> сторона.
func _team_of(pid) -> String:
	for p in state.get("players", []):
		if str(p["id"]) == str(pid):
			return str(p.get("team", pid))
	return str(pid).rstrip("0123456789")


# Медведь Природы (render.draw_bear): свой крупный лист bear_<герой>, поэтому размер — bear.scale ×
# BEAR_SHEET_SCALE. Первые мгновения — превращение из мага.
func _bear_scale() -> float:
	return float(fx.params("bear").get("scale", 1.45)) * float(fx.cfg("BEAR_SHEET_SCALE"))


func _draw_bear(p: Dictionary, name: String, bname: String, pos: Vector2, r: float, t: float,
		scale: float) -> void:
	var P: Dictionary = fx.params("bear")
	var aim = p.get("aim")
	var facing := 1 if aim == null or cos(aim) >= 0 else -1
	var mx := float(p.get("mx", 0))
	if mx != 0:                           # бежал вбок — так и смотрит, когда встал
		_bear_side[str(p["id"])] = 1 if mx > 0 else -1
	if float(p.get("melee_flash", 0)) <= 0:
		facing = int(_bear_side.get(str(p["id"]), facing))
	var white := float(p.get("hit_flash", 0)) > 0
	var frame: String = units.bear_frame(bname, p, t)
	var since: float = fx.since_start("bear", float(p["effects"]["bear"]))
	var T := float(P.get("transform_time", 0.8))
	if since >= 0 and since < T:
		_bear_transform(p, name, bname, pos, r, since / T, scale, frame, white, facing, t)
		return
	units.draw_unit(self, bname, pos + Vector2(0, -r * (scale - 1.0) * 0.4), r * scale, frame, white, false, facing < 0)


func _bear_transform(p: Dictionary, name: String, bname: String, pos: Vector2, r: float, k: float, scale: float,
		frame: String, white: bool, facing: int, t: float) -> void:
	var P: Dictionary = fx.params("bear")
	var center := pos + Vector2(0, -r * (scale - 1.0) * 0.4)
	if k < 0.45:                          # маг белеет и раздувается
		var q := k / 0.45
		units.draw_unit(self, name, pos, r * (1.0 + float(P.get("swell", 0.35)) * q),
			units.mage_frame(name, p, t), white or q > 0.35, true)
	else:                                 # медведь вырастает из вспышки
		var q := (k - 0.45) / 0.55
		units.draw_unit(self, bname, center, r * scale * (0.6 + 0.4 * minf(1.0, q * 1.4)), frame,
			white or q < 0.3, false, facing < 0)
	if k > 0.3 and k < 0.9:               # кольцо силы Природы
		var q := (k - 0.3) / 0.6
		draw_arc(pos, r * (0.8 + 1.6 * q), 0, TAU, 32,
			Fx.with_a(Fx.rgb(P.get("ring_color"), Color8(110, 225, 100)), 220 * (1 - q)), 3)
		if q < 0.35:
			draw_circle(pos, r * (1.2 - q),
				Fx.with_a(Fx.rgb(P.get("flash_color"), Color8(255, 255, 255)), 200 * (1 - q / 0.35)))
	if k > 0.4:                           # клочья шерсти
		var q := (k - 0.4) / 0.6
		var colors: Array = P.get("fur_colors", ["#4a2e1c"])
		if colors.is_empty():
			colors = ["#4a2e1c"]
		var n := int(P.get("tufts", 14))
		var fly := float(P.get("tuft_fly", 2.2))
		for i in n:
			var a := i * 2.39996 + 0.3
			var d := r * (0.5 + fly * q * (0.7 + 0.3 * (i * 7 % 5) / 4.0))
			var c := pos + Vector2(cos(a) * d, sin(a) * d + 8 * q * q)
			var sz := maxi(1, int(4 * (1 - q)))
			draw_rect(Rect2(c - Vector2(sz, sz), Vector2(2 * sz, 2 * sz)),
				Fx.rgb(colors[i % colors.size()], Color8(74, 46, 28)))


# Невидимка (render.draw_invisible): первые мгновения видят все — маг растворяется в мареве, искры летят вверх,
# кольцо сжимается; потом себе — дрожащий силуэт, сопернику — ничего.
func _draw_invisible(p: Dictionary, name: String, pos: Vector2, r: float, t: float, now: float, sees: bool) -> void:
	if not units.has(name):
		return
	var P: Dictionary = fx.params("invisible")
	var since: float = fx.since_start("invisible", float(p["effects"]["invisible"]))
	var vanish := float(P.get("vanish_time", 0.6))
	var ghost := float(P.get("ghost_alpha", 105))
	var haze := float(P.get("haze", 2.5))
	var bname := "bear_%s" % p.get("hero")
	var as_bear: bool = p.get("effects", {}).has("bear") and units.has(bname)
	var dname := bname if as_bear else name
	var center := pos
	var radius := r
	var frame: String
	if as_bear:                           # невидимый медведь — тоже медведь
		var scale := _bear_scale()
		center = pos + Vector2(0, -r * (scale - 1.0) * 0.4)
		radius = r * scale
		frame = units.bear_frame(bname, p, t)
	else:
		frame = units.mage_frame(name, p, t)
	if since >= 0 and since < vanish:
		var k := since / vanish
		units.draw_unit_hazed(self, dname, center, radius, frame,
			255.0 - (255.0 - (ghost if sees else 0.0)) * k, t, haze * k, not as_bear)
		fx.invis_ring(self, pos, r, k)
		fx.invis_sparks(self, pos, r, k, true)
		return
	if not sees:
		return
	units.draw_unit_hazed(self, dname, center, radius, frame, ghost + 20 * sin(now * 5), t, haze, not as_bear)
	draw_arc(pos, r + 4, 0, TAU, 32, _hero_color(p), 1)


func _hero_color(p: Dictionary) -> Color:
	return assets.hero_color(str(p.get("hero")), TEAM.get(str(p.get("team", p["id"])), Color.WHITE))


func _owner_color(pid) -> Color:
	var p = _player(pid)
	return _hero_color(p) if p != null else Color.WHITE


# «Ледяной аватар» Мороза: полупрозрачная ледяная копия мага (лицом к ближайшему врагу), холодное сияние под ней,
# искры инея; над головой — ромбики оставшихся попаданий; попали — вспыхивает белым.
func _draw_avatar(sm: Dictionary, now: float) -> void:
	var pos := Vector2(sm["x"], sm["y"])
	var r := float(sm.get("r", 14)) * 0.85
	var pulse := 0.5 + 0.5 * sin(now * 3.0 + float(sm.get("id", 0)))
	for i in 3:
		draw_circle(pos + Vector2(0, r * 0.55), r * (1.5 - i * 0.35), Color(0.55, 0.85, 1.0, 0.06 + 0.04 * pulse))
	var foe = _nearest_foe({"x": sm["x"], "y": sm["y"], "id": sm.get("owner"), "team": _team_of(sm.get("owner"))},
		state.get("players", []))
	var flip: bool = foe != null and float(foe["x"]) < pos.x
	var hit := float(sm.get("flash", 0)) > 0
	units.draw_unit(self, "mage_frost", pos, r, "idle", hit, false, flip, Color(0.62, 0.86, 1.0, 0.62 + 0.12 * pulse))
	for k in 4:                               # иней: искры кружат вокруг
		var a := now * 1.4 + k * TAU / 4.0
		var sp := pos + Vector2(cos(a) * r * 1.2, sin(a) * r * 0.5 - r * 0.3)
		draw_circle(sp, 1.6, Color(0.9, 0.97, 1.0, 0.5 + 0.5 * sin(now * 5.0 + k)))
	var left := int(sm.get("hp", 0))
	var total := int(sm.get("max_hp", left))
	var y := pos.y - r * 2.2
	for k in total:
		var c := pos + Vector2((k - (total - 1) / 2.0) * 9.0, 0)
		c.y = y
		var pts := PackedVector2Array([c + Vector2(0, -4), c + Vector2(3.5, 0), c + Vector2(0, 4), c + Vector2(-3.5, 0)])
		draw_colored_polygon(pts, Color(0.7, 0.9, 1.0, 0.95) if k < left else Color(0.3, 0.35, 0.45, 0.6))


# Свой (своей команды) маг или призванный — по id владельца.
func _mine(owner) -> bool:
	return me != null and owner != null and _team_of(owner) == _team_of(me)


# Полоски времени призванных (аватар, орёл, тренты) и зомби — у всех total/age в снимке. Эффекты мага
# (медведь, «Мираж», невидимость…) и двойники — без полосок на поле: они в панелях эффектов (effects_panel.gd).
func _draw_unit_timers(now: float) -> void:
	for st in state.get("sentries", []):
		var r := float(fx.cfg("SENTRY_R"))
		fx.timer_bar(self, float(st["x"]), float(st["y"]) - r * 2.1 + 1, float(st.get("life", 0)) / maxf(0.01, float(st.get("total", 1))), "sentries", 28)
	for sm in state.get("summons", []):
		var pos := Vector2(sm["x"], sm["y"])
		var y := pos.y + float(sm.get("r", 12)) + 6
		if sm.get("kind") == "hawk":
			pos = wind.eagle_pos(sm, now)[0]
			y = pos.y + 18
		elif sm.get("kind") == "avatar":
			y = pos.y - float(sm.get("r", 14)) * 0.85 * 2.2 + 7
		fx.timer_bar(self, pos.x, y, float(sm.get("life", 0)) / maxf(0.01, float(sm.get("total", 1))), str(sm.get("kind")), 28)
	for w in state.get("walls", []):       # стенка Тьмы — маленькая полоска над верхним концом
		var wy := minf(float(w.get("y1", w["cy"])), float(w.get("y2", w["cy"])))
		fx.timer_bar(self, float(w.get("cx", w.get("x", 0))), wy - 9, float(w.get("life", 0)) / maxf(0.01, float(w.get("total", 1))), "wall", 20)
	for m in state.get("mobs", []):
		if m.get("zombie") == null or m.get("zombie_life") == null:
			continue
		var total := float(m["zombie_life"]) + float(m.get("zombie_age", 0))
		var my := float(m["y"]) + float(m.get("r", 12)) + 5
		fx.timer_bar(self, float(m["x"]), my, float(m["zombie_life"]) / maxf(0.01, total), "zombies", 28)


func _draw_summon_simple(sm: Dictionary) -> void:
	var c: Color = TEAM.get(_team_of(sm.get("owner")), Color(0.8, 0.8, 1.0))
	draw_circle(Vector2(sm["x"], sm["y"]), float(sm.get("r", 10)), c)


# Магазин соперника (куда тянется кража из магазина) или null.
func _foe_shop(p: Dictionary):
	var foe = _nearest_foe(p, state.get("players", []))
	if foe == null:
		return null
	var side := str(foe.get("team", foe["id"])).rstrip("0123456789")
	for s in state.get("shops", []):
		if str(s.get("kind")) == side:
			return Vector2(s["x"], s["y"])
	return null


# Двойник (render.draw_clone): тот же маг, полоска жизни хозяина; свои — полупрозрачны.
func _draw_clone(c: Dictionary, players: Array, t: float, now: float) -> void:
	var owner = _player(c.get("owner"))
	if owner == null:
		return
	c["team"] = str(owner.get("team", owner.get("id")))      # в какой руке посох — по стороне хозяина
	var name := "mage_%s" % owner.get("hero")
	if not units.has(name):
		return
	var sees := me == null or str(c.get("owner")) == str(me)
	var effects: Dictionary = c.get("effects", {}) if c.get("effects") is Dictionary else {}
	var hidden: bool = c.get("hidden") == true or (
		(effects.has("invisible") or effects.has("fog")) and float(c.get("exposed", 0)) <= 0)
	if hidden:
		if effects.has("invisible"):
			var ghost := c.duplicate()
			ghost["hero"] = owner.get("hero")
			_draw_invisible(ghost, name, Vector2(c["x"], c["y"]), float(c["r"]), t, now, sees)
			return
		if not sees:
			return
	var pos := Vector2(c["x"], c["y"])
	var r := float(c["r"])
	var aim = c.get("aim")
	var alpha := 110.0 if me != null and str(me) == str(c.get("owner")) else 255.0
	var frame: String = units.mage_frame(name, c, t)
	var reveal := float(c.get("reveal", 0))
	if reveal > 0:
		var k := 1.0 - reveal / float(fx.cfg("REVEAL_TIME"))
		var amp := float(fx.params("invisible").get("haze", 2.5)) * (reveal / float(fx.cfg("REVEAL_TIME")))
		units.draw_unit_hazed(self, name, pos, r, frame, alpha * (1 - k), t, amp, true)
		fx.invis_sparks(self, pos, r, k, false)
	else:
		var wet := _wet(pos)
		units.draw_unit(self, name, pos, r, frame, float(c.get("hit_flash", 0)) > 0, true, false,
			Color(1, 1, 1, alpha / 255.0), wet)
		if wet:
			_wade(pos, r, now, int(c.get("id") if c.get("id") != null else 0))
	var shot := float(c.get("shot", 0)) / float(fx.cfg("SHOT_FLASH"))
	if effects.has("rapid"):
		fx.rapid(self, pos, r, 1 if aim == null or cos(aim) >= 0 else -1,
			fx.since_start("rapid", float(effects["rapid"])), now, shot)
	if shot > 0 and aim != null:
		fx.muzzle(self, pos, r, shot, aim, units.mirrored(c))
	auras.draw(self, glow.rec, c, now)
	var gap := float(fx.cfg("SHIELD_GAP"))
	if effects.has("shield"):             # щит двойника — как у мага
		var left := float(effects["shield"])
		fx.shield(self, pos, r, gap, left, fx.since_start("shield", left),
			ceili(float(c.get("shield_hits", 0)) / float(fx.cfg("BULLET_DAMAGE"))),
			float(c.get("shield_flash", 0)) / float(fx.cfg("SHIELD_FLASH")), now)
	if float(c.get("shield_break", 0)) > 0:
		fx.shield_break(self, pos, r, gap, 1 - float(c["shield_break"]) / (float(fx.cfg("SHIELD_FLASH")) * 1.5))
	if effects.has("speed"):
		fx.speed(self, pos, r, now)
	var ccol := _hero_color(owner)
	var top: float = fx.hp_bar_top(pos.y, r)
	fx.hp_bar(self, pos.x, top, float(owner.get("hp", 0)), float(owner.get("max_hp", 1)),
		int(owner.get("shield_hits", 0)), ccol, float(c.get("hit_flash", 0)) > 0, font)
	# всё остальное над головой — как у хозяина (мана, уровень, полоска каста), иначе двойника видно сразу
	var below := top + int(fx.params("hpbar").get("height", 10)) + 4
	if owner.get("max_mana"):
		fx.mana_bar(self, pos.x, top, float(owner.get("mana", 0)), float(owner.get("max_mana")), font)
		below += fx.MANA_H
	fx.level_badge(self, pos.x, top, int(owner.get("level", 1)), _xp_share(owner), ccol, font)
	var cast = owner.get("cast")
	if cast is Dictionary:
		fx.cast_bar(self, pos.x, below, float(cast.get("p", 0)), ccol, cast.get("fired") == true)
	var life := float(c.get("life", fx.cfg("CLONE_TIME")))
	var since := float(c.get("age", float(fx.cfg("CLONE_TIME")) - life))
	var T := float(fx.cfg("DURATION").get("cloning", 0.6))
	if since >= 0 and since < T:          # магический шум — двойники появились
		fx.clone_noise(self, pos, r, since / T, now, int(c.get("id") or 0))


# Скрыт от соперника: дым (p.hidden), невидимость или туман; выстрел/удар выдаёт (exposed).
func _hidden_now(p: Dictionary) -> bool:
	if p.get("hidden") == true:
		return true
	var e: Dictionary = p.get("effects", {}) if p.get("effects") is Dictionary else {}
	return (e.has("invisible") or e.has("fog")) and float(p.get("exposed", 0)) <= 0


# «Мираж» (render.draw_player): себе — нить к копии и дрожащая копия; сопернику — тающий настоящий маг
# и короткое проявление, если в него попали.
func _draw_mirage(p: Dictionary, name: String, pos: Vector2, r: float, t: float, now: float) -> void:
	var sees := me == null or str(p["id"]) == str(me)
	var m = p.get("mirage")
	if m is Array and sees and p.get("mirage_fade") == null:
		var copy := Vector2(m[0], m[1])
		fx.mirage_link(self, pos, copy, now)
		var frame: String = units.mage_frame(name, p, t)
		units.draw_unit_hazed(self, name, copy, r, frame, 125 + 18 * sin(now * 6), t, 2.0, true)
	var twin = p.get("mirage_twin")             # ранг V: вторая копия — отражение первой по горизонтали через мага
	if twin is Array and twin.size() >= 2 and p.get("mirage_fade") == null:
		var tc := Vector2(twin[0], twin[1])
		var tframe: String = units.mage_frame(name, p, t)
		if sees:
			units.draw_unit_hazed(self, name, tc, r, tframe, 125 + 18 * sin(now * 6), t, 2.0, true)
		else:
			units.draw_unit_hazed(self, name, tc, r, tframe, 255, t, 0.0, true)
	var fade = p.get("mirage_fade")
	if fade is Array and fade.size() >= 3:
		var c := Vector2(fade[0], fade[1])
		var k := clampf(float(fade[2]), 0.0, 1.0)
		var frame: String = units.mage_frame(name, p, t)
		units.draw_unit_hazed(self, name, c, r, frame, 255 * (1 - k), t, 2.5 * k, true)
		fx.invis_sparks(self, c, r, k, true)
	var real = p.get("mirage_real")
	if real is Array and real.size() >= 3:
		var c := Vector2(real[0], real[1])
		var k := clampf(float(real[2]) / float(fx.cfg("MIRAGE_REVEAL")), 0.0, 1.0)
		var frame: String = units.mage_frame(name, p, t)
		units.draw_unit_hazed(self, name, c, r, frame, 200 * (1 - k), t, 1.0, true)
		fx.halo(glow.rec, c, r * 0.7, Color8(250, 250, 240), 0.3 * (1 - k), 2)


# Замах моба (красный «!» и ореол, ближе удар — ярче) и дуга удара (render.draw_mob_attack).
func _draw_mob_attack(m: Dictionary) -> void:
	var pos := Vector2(m["x"], m["y"])
	var r: float = m["r"]
	var windup := float(m.get("windup", 0))
	if windup > 0:
		var k := 1 - windup / float(fx.cfg("MOB_WINDUP"))
		draw_arc(pos, r + 4 + 6 * k - 2, 0, TAU, 32, Color8(255, 50, 40, int(60 + 150 * k)), 4)
		draw_string_outline(font, pos + Vector2(int(r) + 3, -int(r)), "!", HORIZONTAL_ALIGNMENT_LEFT, -1, 16, 2, Fx.INK)
		draw_string(font, pos + Vector2(int(r) + 3, -int(r)), "!", HORIZONTAL_ALIGNMENT_LEFT, -1, 16, Color8(255, 70, 60))
	if float(m.get("swing", 0)) > 0:
		var d := float(m.get("swing_dir", 0))
		var rad := r + 22
		var color := Color8(255, 80, 50) if m.get("swing_hit") else Color8(150, 150, 160)
		draw_arc(pos, rad + 1, d - 0.9, d + 0.9, 16, Fx.INK, 9)
		draw_arc(pos, rad - 2, d - 0.9, d + 0.9, 16, color, 6)
		draw_arc(pos, rad - 3, d - 0.65, d + 0.65, 12, Color.WHITE, 2)


func _draw_player(p: Dictionary, players: Array, t: float, now: float) -> void:
	var pos := Vector2(p["x"], p["y"])
	var team := str(p.get("team", p["id"]))
	var c: Color = _hero_color(p)          # pygame: полоски и кольца — цвета героя, не стороны
	var name := "mage_%s" % p.get("hero")
	var effects: Dictionary = p.get("effects", {}) if p.get("effects") is Dictionary else {}
	var sees := me == null or str(p["id"]) == str(me)
	var hidden := _hidden_now(p)          # дым, невидимость, туман; выстрел выдаёт (exposed)
	if hidden:
		if effects.has("invisible"):      # невидимка: сопернику — ничего, себе — дрожащий силуэт
			_draw_invisible(p, name, pos, p["r"], t, now, sees)
			return
		if not sees:                      # в тумане: соперник не видит
			return
	var best := INF                       # ближайший живой противник — куда смотреть стоя
	for q in players:
		if str(q.get("team", q["id"])) != team and q.get("dead") == null:
			var dd := pos.distance_squared_to(Vector2(q["x"], q["y"]))
			if dd < best:
				best = dd
				p["foe_at"] = [q["x"], q["y"]]
	var r: float = p["r"]
	var bname := "bear_%s" % p.get("hero")
	var bear: bool = effects.has("bear") and units.has(bname)     # медведь Природы (свой лист bear_<герой>)
	var bear_scale := _bear_scale() if bear else 1.0
	if p.get("dead") != null:             # погиб: тело лежит, вылетает дух («dead» — секунд после смерти)
		var a := 150.0 / 255.0 * float(fx.params("spirit").get("corpse_alpha", 150)) / 150.0
		draw_set_transform(pos + Vector2(0, r * 0.45), -PI / 2)
		units.draw_unit(self, name, Vector2.ZERO, r, units.side_frame(p, "dir0"), false, false, false, Color(70 / 255.0, 70 / 255.0, 80 / 255.0, a))
		draw_set_transform(Vector2.ZERO)
		var ghost: Array = fx.death(self, glow.rec, pos, r, float(p["dead"]))
		if not ghost.is_empty():
			var gc: Color = ghost[2]
			units.draw_unit(self, name, ghost[1], r, units.side_frame(p, "dir1"), true, false, false, Color(gc.r, gc.g, gc.b, 220.0 / 255.0 * pow(1 - ghost[0], 1.2)))
		return
	_draw_mirage(p, name, pos, r, t, now) # «Мираж»: копия, тающий настоящий, проявление от попадания
	if effects.has("quake"):              # «Толчки»: мага трясёт, трещины, камни, звёздочки
		pos.x += earth.shake(float(effects["quake"]), now)
		earth.quake(self, pos, r, float(effects["quake"]), now)
	if effects.has("firmground"):         # «Твёрдая почва»: каменная плита и камешки
		earth.firmground(self, pos, r, fx.since_start("firmground", float(effects["firmground"])), now)
	if effects.has("sapped"):             # «Кража скорости» у соперника: ноги вязнут в грязи
		earth.sapped(self, pos, r, now)
	if effects.has("quickstep"):          # «Кража скорости» у Земли: полосы ветра позади
		var qaim = p.get("aim")
		earth.quickstep(self, pos, r, now, 1 if qaim == null or cos(qaim) >= 0 else -1)
	if effects.has("overclock"):          # «Разгон» Ветра: струи воздуха позади мага
		wind.overclock_trail(self, pos, r, now, float(p.get("mx", 0)), float(p.get("my", 0)), c)
	if effects.has("icewalk"):            # каст «Ледяной тропы»: шипы из-под ног
		var ice_since: float = fx.since_start("icewalk", float(effects["icewalk"]))
		var ice_t := float(fx.params("ice").get("walk_cast_time", 0.5))
		if ice_since >= 0 and ice_since < ice_t:
			water.icewalk_cast(self, pos, r, ice_since / ice_t)
	var melee := float(p.get("melee_flash", 0))
	var own_melee: bool = not bear and melee_fx != null and melee_fx.owns(p)   # свой удар героя (melee_fx.gd)
	if own_melee:
		melee_fx.back(self, p, pos, r, now)
	elif melee > 0:                       # докуда достаёт удар — бледное кольцо (у медведя — дальше и ярче)
		fx.reach_ring(self, pos, r, p, c, float(fx.cfg("BEAR_REACH")) if bear else 0.0,
			220.0 if bear else -1.0)
	var heal := float(p.get("heal_fx", 0))
	var heal_k := 1 - heal / float(fx.cfg("HEAL_FX")) if heal > 0 else -1.0
	if heal_k >= 0:
		fx.heal_back(self, glow.rec, pos, r, heal_k)
	var clean := float(p.get("cleanse_fx", 0))
	var clean_k := 1 - clean / float(fx.cfg("CLEANSE_FX")) if clean > 0 else -1.0
	if clean_k >= 0:
		fx.cleanse_back(glow.rec, pos, r, clean_k)
	if bear:                              # медведь: превращение, кадр удара/бега, без посоха и лучей
		_draw_bear(p, name, bname, pos, r, t, bear_scale)
	else:
		var frame: String = units.mage_frame(name, p, t)
		var reveal := float(p.get("reveal", 0))
		var reveal_t := float(fx.cfg("REVEAL_TIME"))
		if reveal > 0:                    # проявляется после невидимости: из марева и искр
			var k := 1.0 - reveal / reveal_t
			var amp := float(fx.params("invisible").get("haze", 2.5)) * (reveal / reveal_t)
			units.draw_unit_hazed(self, name, pos, r, frame, 255.0 * k, t, amp, true)
			fx.invis_sparks(self, pos, r, k, false)
		else:
			var wet := _wet(pos)
			units.draw_unit(self, name, pos, r, frame, float(p.get("hit_flash", 0)) > 0, true, false,
				Color.WHITE, wet)
			if wet:
				_wade(pos, r, now, str(p["id"]).hash() % 97)
	if own_melee:
		melee_fx.front(self, p, pos, r, now)
	if melee > 0 and not bear:             # удар оружием — дуга и вспышка (у медведя свой кадр удара)
		if not own_melee:
			fx.bash(self, pos, r, p.get("aim"), 1 - melee / float(fx.cfg("MELEE_FLASH")))
	elif not bear:
		var shot := float(p.get("shot", 0)) / float(fx.cfg("SHOT_FLASH"))
		if effects.has("rapid"):          # скорострельность: раскалённый ствол, огненные дуги
			var aim = p.get("aim")
			fx.rapid(self, pos, r, 1 if aim == null or cos(aim) >= 0 else -1,
				fx.since_start("rapid", float(effects["rapid"])), now, shot)
		if shot > 0 and p.get("aim") != null:      # вспышка у навершия посоха
			fx.muzzle(self, pos, r, shot, p["aim"], units.mirrored(p))
	if p.get("burn"):                     # горит на чужой земле — стихией хозяина земли
		fx.burn(self, pos, r, p["burn"], now)
	if float(p.get("poison", 0)) > 0:      # яд красного колобка
		_poison(units.feet(name, pos, r), r, now, str(p["id"]).hash() % 997)
	_venom(p, units.feet(name, pos, r), r, now)
	if effects.has("icewalk"):            # «Ледяная тропа»: снежинки у ног
		water.snow_at_feet(self, pos, r, now)
	if effects.has("freeze"):             # заморозка: глыба льда, в конце — осколки
		fx.freeze(self, pos, r, fx.since_start("freeze", float(effects["freeze"])), float(effects["freeze"]), now)
	if effects.has("mobpeace"):           # мир с мобами: волну и листочки видит и сам маг
		fx.mob_peace(self, glow.rec, pos, r, fx.since_start("mobpeace", float(effects["mobpeace"])),
			float(effects["mobpeace"]), now)
	if effects.has("immune"):             # дубовая кора
		fx.oak(self, pos, r, fx.since_start("immune", float(effects["immune"])), float(effects["immune"]), now)
	if effects.has("nofire"):             # не стреляет: облачко с перечёркнутым автоматом
		fx.nofire(self, pos, r, fx.since_start("nofire", float(effects["nofire"])), float(effects["nofire"]), now)
	if effects.has("slowfoe"):            # «Остановка пуль»: кольца и часы у мага
		fx.slowfoe(self, pos, r, fx.since_start("slowfoe", float(effects["slowfoe"])), float(effects["slowfoe"]), now)
	if effects.has("shrink"):             # «Уменьшение»: кольца сжимаются к магу
		fx.shrink(self, pos, r, fx.since_start("shrink", float(effects["shrink"])), float(effects["shrink"]), now)
	if effects.has("invert"):             # «Перевод стрелок»: две стрелки в разные стороны
		fx.invert(self, pos, r, fx.since_start("invert", float(effects["invert"])), float(effects["invert"]), now)
	if effects.has("noitems"):            # «Без артефактов»: перечёркнутая сумка
		fx.noitems(self, pos, r, fx.since_start("noitems", float(effects["noitems"])), float(effects["noitems"]), now)
	if effects.has("grow2"):              # «Соперник ×2»: разлетающееся кольцо
		fx.grow(self, pos, r, fx.since_start("grow2", float(effects["grow2"])), float(effects["grow2"]), now)
	var gap := float(fx.cfg("SHIELD_GAP"))
	if effects.has("shield"):             # пузырь щита; заряды — сколько пуль ещё выдержит
		var left := float(effects["shield"])
		fx.shield(self, pos, r, gap, left, fx.since_start("shield", left),
			ceili(float(p.get("shield_hits", 0)) / float(fx.cfg("BULLET_DAMAGE"))),
			float(p.get("shield_flash", 0)) / float(fx.cfg("SHIELD_FLASH")), now)
	if float(p.get("shield_break", 0)) > 0:
		fx.shield_break(self, pos, r, gap, 1 - float(p["shield_break"]) / (float(fx.cfg("SHIELD_FLASH")) * 1.5))
	if effects.has("speed"):
		fx.speed(self, pos, r, now)
	auras.draw(self, glow.rec, p, now)    # значки-ауры артефактов (fx/arts.draw_auras)
	fx.zap(self, glow.rec, p, now)        # «Статика»: выстрелил — молния в стрелка
	if float(p.get("evade_flash", 0)) > 0:  # «Промахи»: водяные кольца после уклонения
		water.evasion(self, p, 0.45 - float(p["evade_flash"]))
	var clear := float(p.get("clear_fx", 0))
	if clear > 0:                         # «Убрать пули соперника»: волна от мага
		fx.clearfoe(self, pos, r, 1 - clear / float(fx.cfg("CLEAR_FX")), now)
	var gear_left := float(p.get("gear_fx", 0))
	if gear_left > 0:                     # надето снаряжение — вспышка цвета предмета
		var item: Dictionary = assets.content.get("items", {}).get(str(p.get("gear_fx_kind")), {})
		fx.gear(self, pos, r, 1 - gear_left / float(fx.cfg("GEAR_FX")), Fx.rgb(item.get("color"), Color8(224, 192, 112)), now)
	if heal_k >= 0:
		fx.heal_front(self, pos, r, heal_k, now)
	if clean_k >= 0:
		fx.cleanse_front(self, pos, r, clean_k, now)
	var charge := float(p.get("charge_fx", 0))
	if charge > 0:                        # старт: посох зарядился
		var aim = p.get("aim")
		fx.charge(self, glow.rec, pos, r, 1 - charge / float(fx.cfg("CHARGE_FX")), now, 1 if aim == null or cos(aim) >= 0 else -1)
	var ash := float(p.get("ash", 0))
	if ash > 0:                           # «Из пепла»: над магом ореол и дуга — сколько окна осталось
		fx.ash_ward(self, pos, r, ash, float(fx.cfg("ASH_TIME")), now)
	if p.get("ash_rise") != null:         # вышел из огня — золотая вспышка поверх мага
		fx.ash_flash(self, pos, r, float(p["ash_rise"]))
	var bar_scale := float(fx.params("bear").get("scale", 1.45)) if bear else 1.0   # полоски — как у pygame
	var top: float = fx.hp_bar_top(pos.y, r * bar_scale)
	fx.hp_bar(self, pos.x, top, float(p.get("hp", 0)), float(p.get("max_hp", 1)), int(p.get("shield_hits", 0)),
		c, float(p.get("hit_flash", 0)) > 0, font)
	var below := top + int(fx.params("hpbar").get("height", 10)) + 4
	if p.get("max_mana"):
		fx.mana_bar(self, pos.x, top, float(p.get("mana", 0)), float(p["max_mana"]), font)
		below += fx.MANA_H
	fx.level_badge(self, pos.x, top, int(p.get("level", 1)), _xp_share(p), c, font)
	var cast = p.get("cast")
	if cast is Dictionary:
		fx.cast_bar(self, pos.x, below, float(cast.get("p", 0)), c, cast.get("fired") == true)
		below += 7


# Срабатывание кражи между магами (duel/fx/arts.py draw_release, «custom»):
#   spellsteal — значок украденного заклинания дугой летит от соперника к магу (нет значка — искры);
#   manadrain — десять синих капель маны летят от соперника к магу;
#   evil_eye — фиолетовые искры летят от мага к сопернику.
func _release_stream(kind: String, k: float, me: Dictionary, foe, item: String) -> void:
	if foe == null:
		return
	var a := Vector2(foe["x"], foe["y"])
	var b := Vector2(me["x"], me["y"])
	if kind == "spellsteal" and item != "" and k < 0.9:
		var t := 1.0 - pow(1.0 - k / 0.9, 3)
		fx.icon(self, item, a.lerp(b, t) - Vector2(0, sin(t * PI) * 40), 12)
		return
	match kind:
		"manadrain":
			_stream(a, b, k, Color8(90, 150, 255), 10)
		"evil_eye":
			_stream(b, a, k, Color8(190, 90, 210), 3)
		_:
			_stream(a, b, k, _hero_color(me), 3)


# Капли/искры летят из a в b дугой (duel/fx/arts.py _stream).
func _stream(a: Vector2, b: Vector2, k: float, col: Color, n := 6) -> void:
	for i in n:
		var t := clampf(k * 1.6 - i * 0.08, 0.0, 1.0)
		if t > 0 and t < 1:
			var pos := a.lerp(b, t) - Vector2(0, sin(t * PI) * 30)
			draw_circle(pos, 5, Color8(14, 14, 20))
			draw_circle(pos, 4, col)
