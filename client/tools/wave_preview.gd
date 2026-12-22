# Сценка «Волны» для проверки глазами: ледяная земля, две полосы (вдоль и наискось), кадры по времени.
#   flatpak run --command=godot org.godotengine.Godot --path client tools/wave_preview.tscn             — вживую
#   flatpak run --command=godot org.godotengine.Godot --path client tools/wave_preview.tscn -- --out DIR — кадры
# Кадры — DIR/wave_NN.png (--film ОТ ДО ШАГ — подряд). Спрайты — прямо из assets/art_src/wave (пакет содержимого не нужен).
extends Node2D

const WaveFx = preload("res://scripts/render/wave_fx.gd")
const LANE_SPEED := 1000.0
const WAVE_SPEED := 240.0
const START := 0.5
const GAP := 1.1
const COUNT := 3
const LENGTH := 800.0
const WIDTH := 200.0

var fx := WaveFx.new()
var ground: Texture2D
var t := 0.0
var lanes := [[Vector2(60, 140), 0.0], [Vector2(120, 660), -0.45]]
var sheets := {}                                   # имя -> [текстура, json]
# кто стоит на поле для сравнения ракурсов: [лист, радиус, где, направление dir0..3, идёт ли]
const UNITS := [
	["mage3d", 14.0, Vector2(40, 140), 0, false],          # фрост в начале верхней полосы
	["mob_medium_melee", 12.0, Vector2(430, 110), 2, true],
	["mob_strong_ranged", 12.0, Vector2(640, 190), 2, true],
	["mob_weak_melee", 12.0, Vector2(520, 290), 1, true],
	["mage3d", 14.0, Vector2(480, 470), 2, true],            # соперник в нижней полосе
	["mob_weak_ranged", 12.0, Vector2(300, 600), 3, true],
	["mob_strong_melee", 12.0, Vector2(820, 560), 1, false],
]


func _tex(path: String) -> Texture2D:
	return ImageTexture.create_from_image(Image.load_from_file(ProjectSettings.globalize_path("res://").path_join(path)))


func _ready() -> void:
	texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	fx.floes = _tex("../assets/art_src/wave/ice_floes.png")
	fx.crest = _tex("../assets/art_src/wave/wave_crest.png")
	fx.face = _tex("../assets/art_src/wave/wave_face.png")
	ground = _tex("../assets/sprites/tile_ice.png")
	for u in UNITS:
		var name: String = u[0]
		if not sheets.has(name):
			var js = JSON.parse_string(FileAccess.get_file_as_string(
				ProjectSettings.globalize_path("res://").path_join("../assets/sprites/%s.json" % name)))
			var img := Image.load_from_file(ProjectSettings.globalize_path("res://").path_join("../assets/sprites/%s.png" % name))
			sheets[name] = [ImageTexture.create_from_image(img), js, img]
	var args := OS.get_cmdline_user_args()
	if args.find("--out") < 0:                    # без --out — смотреть вживую: каст повторяется по кругу
		set_process(true)
		return
	var out: String = args[args.find("--out") + 1]
	var times := [0.3, 0.9, 1.4, 1.9, 2.5, 3.2, 4.0, 5.2]
	var fi := args.find("--film")                 # --film ОТ ДО ШАГ — подряд кадры для анимации
	if fi >= 0:
		times = []
		var tt := float(args[fi + 1])
		while tt <= float(args[fi + 2]):
			times.append(tt)
			tt += float(args[fi + 3])
	var n := 0
	for tt in times:
		t = tt
		queue_redraw()
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png(out.path_join("wave_%02d.png" % n))
		n += 1
	get_tree().quit()


func _lane(li: int) -> Dictionary:
	var o: Vector2 = lanes[li][0]
	var life := START + (COUNT - 1) * GAP + LENGTH / WAVE_SPEED
	return {"id": li + 1, "x": o.x, "y": o.y, "ang": lanes[li][1], "len": minf(LENGTH, t * LANE_SPEED), "w": WIDTH,
		"left": life - t, "total": life, "full": LENGTH}


func _process(dt: float) -> void:
	t = fmod(t + dt, START + (COUNT - 1) * GAP + LENGTH / WAVE_SPEED + 0.8)
	queue_redraw()


func _draw() -> void:
	var size := get_viewport_rect().size
	for x in range(0, int(size.x), 96):
		for y in range(0, int(size.y), 96):
			draw_texture_rect(ground, Rect2(x, y, 96, 96), false)
	for li in lanes.size():
		var o: Vector2 = lanes[li][0]
		var ang: float = lanes[li][1]
		fx.lane(self, _lane(li), t)
	for u in UNITS:                                    # маги и мобы — как рисует клиент (units.gd: размер)
		var sh: Array = sheets[u[0]]
		var js: Dictionary = sh[1]
		var cell := float(js["size"])
		var us := roundf(roundf(float(u[1]) * 2.0 * 1.15) * cell / 32.0 * float(js.get("scale", 1.0)))   # как sheets.gd
		var frame := "dir%d" % u[3]
		if u[4]:
			var steps := 8 if js["frames"].has("dir0_walk8") else 2
			frame += "_walk%d" % (int(t * float(js.get("walk_fps", 10))) % steps + 1)
		var at: Array = js["frames"].get(frame, js["frames"]["dir0"])
		var dst := Rect2(u[2] - Vector2(us, us) / 2.0, Vector2(us, us))   # вся клетка листа — в size
		var src := Rect2(at[0] * cell, at[1] * cell, cell, cell)
		var used: Rect2i = (sh[2] as Image).get_region(Rect2i(src)).get_used_rect()
		var px := us / cell
		var wet := false
		for li in lanes.size():
			wet = wet or fx.in_lane(_lane(li), u[2])
		if wet:                                         # стоит в воде: ноги скрыты, по линии воды — рябь
			var cut := float(used.end.y) - used.size.y * 0.22
			draw_texture_rect_region(sh[0], Rect2(dst.position, Vector2(us, cut * px)), Rect2(src.position, Vector2(cell, cut)))
			fx.wade(self, dst.position + Vector2(us / 2.0, cut * px), used.size.x * px * 0.9, t, int(u[2].x))
		else:
			draw_texture_rect_region(sh[0], dst, src)
	for li in lanes.size():                            # волны — поверх мобов и магов: накрывают их
		var o: Vector2 = lanes[li][0]
		var ang: float = lanes[li][1]
		var d := Vector2(cos(ang), sin(ang))
		for i in COUNT:
			var dist := (t - START - i * GAP) * WAVE_SPEED
			if dist < 0 or dist > LENGTH:
				continue
			var p := o + d * dist
			fx.surge(self, {"id": i + 1 + li * 7, "x": p.x, "y": p.y, "ang": ang}, t, WIDTH)
