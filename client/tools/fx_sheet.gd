# Сценка эффектов мага для проверки глазами: рисует поле с магами под разными эффектами и сохраняет снимок.
#   flatpak run --command=godot org.godotengine.Godot --path client tools/fx_sheet.tscn [-- --me blue]
# Снимок — user://fx_sheet.png (у flatpak: app_userdata/Spellgunners/). Данные — из уже скачанного пакета.
# --me ИМЯ — чьими глазами смотреть (по умолчанию зритель: видно всех, включая невидимок).
extends Node2D

const Pack = preload("res://scripts/content/pack.gd")
const Assets = preload("res://scripts/content/assets.gd")
const FieldView = preload("res://scripts/render/field_view.gd")

var duration := {}                    # DURATION эффектов из content.json (сценке нужна середина эффекта)
var aura_r := 20.0                    # радиус мага в поштучной сценке ауры (--r)
const HERO := "fire"
# Все ауры эффектов (fx/arts.py + fx/light.aura_nullified) — для поштучной сверки с pygame.
const AURA_NAMES := ["evasion", "bloodrage", "firewings", "explosive", "scorch", "heal_mobs", "redemption",
	"oath", "wrath", "blessed", "guard", "homing", "static", "vortex", "updraft", "fog", "haze", "backstab",
	"damage_steal", "harvest", "thorns", "shards", "regen", "pelts", "alpha", "dive", "slow", "sealed",
	"judgement", "airpit", "anchor", "bone_cage", "hexed", "vampire", "drained", "mark", "pressure", "nullified"]


func _ready() -> void:
	var pack := Pack.new()
	var file := pack.files_dir() + "content.json"
	if not FileAccess.file_exists(file):
		print("нет пакета содержимого: ", file)
		get_tree().quit(1)
		return
	var content = JSON.parse_string(FileAccess.get_file_as_string(file))
	if not content is Dictionary:
		print("content.json не разобрать")
		get_tree().quit(1)
		return
	var assets := Assets.new(pack.files_dir(), content)
	duration = content.get("config", {}).get("DURATION", {})
	var view := FieldView.new()
	view.assets = assets
	view.pack = pack
	view.me = null
	var args := OS.get_cmdline_user_args()
	var i := args.find("--me")
	if i >= 0 and i + 1 < args.size():
		view.me = args[i + 1]
	var ir := args.find("--r")
	if ir >= 0 and ir + 1 < args.size():
		aura_r = float(args[ir + 1])
	view.state = _state()
	add_child(view)
	await get_tree().process_frame
	if "--light" in args:                 # эффекты Света одной сценкой (сверка с pygame)
		view.plain = true
		view.state = _light_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://light_sheet.png")
		get_tree().quit()
		return
	if "--props" in args:                 # стены, лучи, зоны, воронки, пни
		view.plain = true
		view.state = _props_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://props_sheet.png")
		get_tree().quit()
		return
	if "--clones" in args:                # двойники: обычный, с эффектами и появлением, невидимый
		view.plain = true
		view.state = _clone_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://clone_sheet.png")
		get_tree().quit()
		return
	if "--earth" in args:                 # Земля: плита, толчки, кража скорости, терновник, часовой
		view.plain = true
		view.state = _earth_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://earth_sheet.png")
		get_tree().quit()
		return
	if "--dark" in args:                  # Тьма: дыра, руки, призрак, зомби, обмен мобов
		view.plain = true
		view.state = _dark_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://dark_sheet.png")
		get_tree().quit()
		return
	if "--cold" in args:                  # Холод: льдинки, лужи, дождь, «Волна», уклонение
		view.plain = true
		view.state = _cold_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://cold_sheet.png")
		get_tree().quit()
		return
	if "--wind" in args:                  # Ветер одной сценкой (сверка с pygame)
		view.plain = true
		view.state = _wind_state()
		view.queue_redraw()
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("user://wind_sheet.png")
		get_tree().quit()
		return
	if "--auras" in args:                 # по одному PNG на ауру: user://aura_00.png, aura_01.png…
		view.plain = true
		for n in AURA_NAMES.size():
			view.state = _aura_state(AURA_NAMES[n])
			view.queue_redraw()
			await get_tree().process_frame
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("user://aura_%02d.png" % n)
		get_tree().quit()
		return
	await get_tree().process_frame
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("user://fx_sheet.png")
	get_tree().quit()


# Один маг с одной аурой по центру — для сверки каждой ауры с pygame.
func _aura_state(name: String) -> Dictionary:
	var p := {"id": "blue", "team": "blue", "hero": HERO, "x": 500.0, "y": 360.0, "r": aura_r,
		"hp": 80.0, "max_hp": 100.0, "mana": 40, "max_mana": 100, "aim": 0.3, "reach": 22,
		"effects": {name: float(duration.get(name, 2.0)) / 2.0}, "shield_hits": 0, "hit_flash": 0.0,
		"melee_flash": 0.0, "shot": 0.0, "burn": null, "dead": null, "moving": false, "mx": 0.0, "my": 0.0}
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": [p], "wave": 1, "next_wave": 5.0}


# Раскладка 4×4: каждый маг — один эффект. «red_invis» — невидимка-соперник (его не видно), «blue_invis» — свой.
func _state() -> Dictionary:
	var players := []
	var cells := [
		["freeze", {"freeze": 2.5}],
		["peace", {"mobpeace": 7.8}],
		["oak", {"immune": 5.4}],
		["nofire", {"nofire": 1.9}],
		["slowfoe", {"slowfoe": 4.5}],
		["shrink", {"shrink": 6.8}],
		["invert", {"invert": 4.6}],
		["noitems", {"noitems": 4.5}],
		["grow2", {"grow2": 6.8}],
		["blue_invis", {"invisible": 1.0}],
		["red_invis", {"invisible": 1.0}],
		["vanish", {"invisible": 5.7}],
		["reveal", {}],
		["ash", {}],
		["ashrise", {}],
		["bear", {"bear": 5.0}, "earth"],
		["bear_run", {"bear": 5.0}, "earth", true],
		["bear_transform", {"bear": 9.65}, "earth"],
		["eye", {}],
	]
	var i := 0
	for cell in cells:
		var x := 110 + (i % 5) * 195
		var y := 180 + (i / 5) * 140
		var hero: String = cell[2] if cell.size() > 2 else HERO
		var moving: bool = cell.size() > 3
		var id := "blue" if cell[0] == "blue_invis" else ("red_invis" if cell[0] == "red_invis" else "p%d" % i)
		var p := {"id": id, "team": "blue" if id.begins_with("blue") else "red",
			"hero": hero, "x": x, "y": y, "r": 16.0, "hp": 80.0, "max_hp": 100.0, "mana": 40, "max_mana": 100,
			"aim": 0.3, "reach": 22, "effects": cell[1], "shield_hits": 0, "hit_flash": 0.0,
			"melee_flash": 0.0, "shot": 0.0, "burn": null, "dead": null, "moving": moving,
			"mx": 1.0 if moving else 0.0, "my": 0.0}
		if cell[0] == "reveal":
			p["reveal"] = 0.25
		if cell[0] == "ash":
			p["ash"] = 5.0
		if cell[0] == "ashrise":
			p["ash_rise"] = 1.15
		if cell[0] == "eye":
			p["evil_eye"] = true
		players.append(p)
		i += 1
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "wave": 1, "next_wave": 5.0}


# Эффекты Света: «Испытание», «Мираж» (копия, таяние, проявление), «Обнуление», «Статика».
# 3×2: у каждого мага своё поле снимка — fire_fx, mirage, mirage_fade/real, zap.
func _light_state() -> Dictionary:
	var players := [
		_mage("p0", 200.0, 250.0, {}, {"kind": "trial", "age": 0.2, "x": 120.0, "y": 330.0, "item": "trial"}),
		_mage("p1", 500.0, 250.0, {}, null, [620.0, 200.0]),
		_mage("p2", 800.0, 250.0, {}, {"kind": "nullified", "age": 0.35, "x": 800.0, "y": 250.0, "item": "trial"}),
		_mage("p3", 200.0, 550.0, {}, null, null, [0.08, 100.0, 480.0]),
		_mage("p4", 560.0, 520.0, {}, null, null, null, [500.0, 550.0, 0.45]),
		_mage("p5", 760.0, 520.0, {}, null, null, null, null, [800.0, 550.0, 0.12]),
	]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "wave": 1, "next_wave": 5.0}


func _mage(id: String, x: float, y: float, effects: Dictionary, fire_fx = null, mirage = null,
		zap = null, fade = null, real = null, cast = null) -> Dictionary:
	var p := {"id": id, "team": "blue", "hero": "light", "x": x, "y": y, "r": 20.0,
		"hp": 80.0, "max_hp": 100.0, "mana": 40, "max_mana": 100, "aim": 0.3, "reach": 22,
		"effects": effects, "shield_hits": 0, "hit_flash": 0.0, "melee_flash": 0.0, "shot": 0.0,
		"burn": null, "dead": null, "moving": false, "mx": 0.0, "my": 0.0, "fire_fx": fire_fx}
	if mirage != null:
		p["mirage"] = mirage
	if zap != null:
		p["zap"] = zap
	if fade != null:
		p["mirage_fade"] = fade
	if real != null:
		p["mirage_real"] = real
	if cast != null:
		p["cast"] = cast
	return p


# Ветер: касты (телепорт, порыв, кража), их срабатывания, «Воздушная петля», орёл и полоса потока.
func _wind_state() -> Dictionary:
	var players := [
		_mage("p0", 200.0, 160.0, {}, null, null, null, null, null, {"kind": "teleport", "p": 0.6, "fired": false}),
		_mage("p1", 500.0, 160.0, {}, null, null, null, null, null, {"kind": "gust", "p": 0.7, "fired": false}),
		_mage("p2", 800.0, 160.0, {}, null, null, null, null, null, {"kind": "shopsteal", "p": 0.6, "fired": false}),
		_mage("p3", 200.0, 380.0, {}, {"kind": "teleport", "age": 0.2, "x": 100.0, "y": 440.0, "item": "teleport"}),
		_mage("p4", 500.0, 380.0, {}, {"kind": "gust", "age": 0.15, "x": 500.0, "y": 380.0, "item": "gust"}),
		_mage("p5", 800.0, 380.0, {}, {"kind": "shopsteal", "age": 0.25, "x": 930.0, "y": 300.0, "item": "trial"}),
		_mage("p6", 200.0, 600.0, {}),
		_mage("p8", 930.0, 500.0, {}),
	]
	for p in players:
		p["hero"] = "wind"
	players[6]["tether"] = [250.0, 555.0, 80.0]
	players[7]["team"] = "red"
	var shops := [{"kind": "red", "x": 930.0, "y": 300.0, "r": 22.0}]
	var summons := [{"id": 1, "owner": "p8", "kind": "hawk", "x": 500.0, "y": 600.0, "r": 12.0,
		"dest": null, "zap": [0.1, 620.0, 630.0]}]
	var winds := [{"x": 600.0, "y": 690.0, "ang": 0.0, "len": 320.0, "w": 80.0, "life": 1.2, "total": 3.0}]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "shops": shops,
		"summons": summons, "winds": winds, "wave": 1, "next_wave": 5.0}


# Холод: льдинки «Ледяной тропы», её каст, лужи, ледяной дождь, «Волна», кольца уклонения.
func _cold_state() -> Dictionary:
	var players := [
		_mage("p0", 200.0, 200.0, {"icewalk": 7.75}),
		_mage("p1", 500.0, 200.0, {}),
		_mage("p2", 800.0, 200.0, {}),
	]
	for p in players:
		p["hero"] = "frost"
	players[1]["evade_flash"] = 0.2
	var ice := [
		{"id": 1, "owner": "p0", "x": 140.0, "y": 420.0, "life": 5.8},
		{"id": 2, "owner": "p0", "x": 180.0, "y": 450.0, "life": 4.0},
		{"id": 3, "owner": "p0", "x": 220.0, "y": 480.0, "life": 2.0},
	]
	var water := [
		{"x": 500.0, "y": 430.0, "r": 55.0, "life": 0.8, "earth": false},
		{"x": 500.0, "y": 560.0, "r": 55.0, "life": 0.5, "earth": true},
	]
	var acid := [{"x": 800.0, "y": 450.0, "r": 90.0, "life": 3.5}]
	var surges := [{"x": 300.0, "y": 620.0, "ang": 0.0}]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "ice": ice,
		"water": water, "acid": acid, "surges": surges, "wave": 1, "next_wave": 5.0}


# Тьма: чёрная дыра, костяные руки (и захват), призрак «Отката», зомби, обмен мобов, мир с мобами.
func _dark_state() -> Dictionary:
	var players := [_mage("p0", 200.0, 300.0, {}), _mage("p1", 500.0, 300.0, {})]
	for p in players:
		p["hero"] = "dark"
	players[0]["ghost"] = [200.0, 380.0]
	var holes := [{"x": 200.0, "y": 170.0, "life": 3.0, "total": 6.0}]
	var hands := [{"x": 500.0, "y": 300.0, "life": 4.0, "total": 5.0, "hands": [[500.0, 320.0, 500.0, 300.0, 0.15]]}]
	var mobs := [
		_mob(1, 200.0, 480.0, {"zombie": "p0", "zombie_life": 39.7}),
		_mob(2, 400.0, 480.0, {"zombie": "p0", "zombie_life": 20.0}),
		_mob(3, 600.0, 480.0, {"swap": 0.4, "swap_by": "p0", "swap_dir": 0.5, "target": "p1"}),
		_mob(4, 800.0, 480.0, {"peace": 0.6}),
		_mob(5, 500.0, 600.0, {"frozen": 2.0}),
	]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "holes": holes,
		"hands": hands, "mobs": mobs, "wave": 1, "next_wave": 5.0}


func _mob(id: int, x: float, y: float, extra: Dictionary) -> Dictionary:
	var m := {"id": id, "x": x, "y": y, "r": 16.0, "hp": 20, "max_hp": 20, "tier": "weak", "ranged": false,
		"facing": 1, "flash": 0.0, "aim": null, "windup": 0.0, "swing": 0.0, "swing_dir": null,
		"swing_hit": false, "target": null}
	m.merge(extra)
	return m


# Земля: «Твёрдая почва», «Кража скорости» (полосы, грязь, искорки), «Толчки», терновник и часовой.
func _earth_state() -> Dictionary:
	var players := [
		_mage("p0", 250.0, 180.0, {"firmground": 5.0, "quickstep": 5.7}),
		_mage("p1", 700.0, 180.0, {"sapped": 3.0, "quake": 3.5}),
	]
	for p in players:
		p["hero"] = "earth"
	players[1]["team"] = "red"
	var obstacles := [{"id": 2, "kind": "trees", "x": 480.0, "y": 470.0, "angle": 0.0, "len": 260.0,
		"start": 0.0, "life": 6.0, "r": 5.0, "hidden": false}]
	var sentries := [{"id": 1, "owner": "p0", "x": 250.0, "y": 610.0, "hp": 3, "life": 5.0, "flash": 0.0, "spit": 0.0}]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players,
		"obstacles": obstacles, "sentries": sentries, "wave": 1, "next_wave": 5.0}


# Двойники: обычный, с «Скорострельностью» и щитом, только что появившийся (шум), невидимый.
func _clone_state() -> Dictionary:
	var players := [_mage("p0", 250.0, 180.0, {}), _mage("p1", 500.0, 180.0, {})]
	for p in players:
		p["hero"] = "dark"
	var clones := [
		{"id": 1, "owner": "p0", "x": 400.0, "y": 360.0, "aim": 0.3, "r": 18.0, "life": 15.0,
			"hit_flash": 0.0, "heal_fx": 0.0, "effects": {}, "shield_hits": 0, "moving": false, "shot": 0.0,
			"melee_flash": 0.0, "reveal": 0.0, "exposed": 0.0},
		{"id": 2, "owner": "p0", "x": 600.0, "y": 360.0, "aim": 0.3, "r": 18.0, "life": 14.8,
			"hit_flash": 0.0, "heal_fx": 0.0, "effects": {"rapid": 4.0, "shield": 3.0}, "shield_hits": 4,
			"moving": false, "shot": 0.0, "melee_flash": 0.0, "reveal": 0.0, "exposed": 0.0},
		{"id": 3, "owner": "p1", "x": 800.0, "y": 360.0, "aim": 0.3, "r": 18.0, "life": 13.0,
			"hit_flash": 0.0, "heal_fx": 0.0, "effects": {"invisible": 4.0}, "shield_hits": 0,
			"moving": false, "shot": 0.0, "melee_flash": 0.0, "reveal": 0.0, "exposed": 0.0},
	]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "clones": clones,
		"wave": 1, "next_wave": 5.0}


# Стены-зеркала, луч, три области, воронка притяжения и пни.
func _props_state() -> Dictionary:
	var players := [_mage("p0", 500.0, 180.0, {})]
	for p in players:
		p["hero"] = "dark"
	var walls := [
		{"id": 1, "owner": "p0", "cx": 250.0, "cy": 300.0, "x": 250.0, "y1": 230.0, "y2": 370.0, "angle": 0.0,
			"life": 5.0},
		{"id": 2, "owner": "p0", "cx": 750.0, "cy": 300.0, "x": 750.0, "y1": 230.0, "y2": 370.0, "angle": 0.8,
			"life": 2.0},
	]
	var beams := [{"id": 1, "owner": "p0", "age": 0.1, "pts": [[100.0, 430.0], [500.0, 410.0], [900.0, 450.0]]}]
	var zones := [
		{"x": 220.0, "y": 560.0, "r": 60.0, "left": 2.0, "total": 3.0, "owner": "p0", "kind": "holy"},
		{"x": 500.0, "y": 560.0, "r": 60.0, "left": 2.0, "total": 3.0, "owner": "p0", "kind": "slow"},
		{"x": 780.0, "y": 560.0, "r": 60.0, "left": 2.0, "total": 3.0, "owner": "p0", "kind": "burn"},
	]
	var pulls := [{"x": 500.0, "y": 680.0, "r": 90.0, "left": 1.0, "total": 2.0, "owner": "p0", "push": false}]
	var stumps := [{"x": 120.0, "y": 660.0, "look": "ice"}, {"x": 900.0, "y": 660.0, "look": "lava"}]
	var obstacles := [
		{"id": 1, "kind": "column", "x": 150.0, "y": 250.0, "r": 20.0, "look": "ranged", "facing": 1, "hidden": false},
		{"id": 2, "kind": "wall_block", "x": 700.0, "y": 430.0, "angle": 0.3, "len": 200.0, "r": 12.0,
			"hp": 30, "max_hp": 60, "flash": 0.0, "owner": "p0", "hidden": false},
	]
	return {"time": 3.0, "mode": "1v1", "field": [1000, 640], "players": players, "walls": walls,
		"beams": beams, "zones": zones, "pulls": pulls, "stumps": stumps, "obstacles": obstacles,
		"wave": 1, "next_wave": 5.0}
