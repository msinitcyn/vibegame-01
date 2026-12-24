# Превью «Склянки с ядом» (render/poison.gd) на настоящем поле: Тьма кидает склянку в соперника рядом с мобом,
# облако, потом тики яда — зелёное пламя на отравленных. Кадры 1/15 с для гифки:
#   flatpak run --command=godot org.godotengine.Godot --path client tools/poison_preview.tscn -- \
#       --pack ../build/preview_pack --out ../build/poison_preview
extends Node2D

const Assets = preload("res://scripts/content/assets.gd")
const FieldView = preload("res://scripts/render/field_view.gd")
const Poison = preload("res://scripts/render/poison.gd")
const FROM := Vector2(330, 340)
const TO := Vector2(560, 330)
const FLY := 0.5
const BURST := 0.4
const R := 70.0
const TICKS := [1.0, 2.0, 3.0]

var t := 0.0
var flame: Texture2D
var over: Node2D


func _arg(name: String, def: String) -> String:
	var args := OS.get_cmdline_user_args()
	var i := args.find(name)
	return args[i + 1] if i >= 0 and i + 1 < args.size() else def


func _ready() -> void:
	var root := ProjectSettings.globalize_path("res://")
	var pack := root.path_join(_arg("--pack", "../build/preview_pack"))
	var out := root.path_join(_arg("--out", "../build/poison_preview"))
	DirAccess.make_dir_recursive_absolute(out)
	var content = JSON.parse_string(FileAccess.get_file_as_string(pack.path_join("content.json")))
	flame = ImageTexture.create_from_image(Image.load_from_file(root.path_join("../assets/sprites/poison_flame.png")))
	var view := FieldView.new()
	view.assets = Assets.new(pack.path_join("files") + "/", content)
	view.me = null
	add_child(view)
	if "--drain" in OS.get_cmdline_user_args():     # «Высасывание маны»: событие и 1.4 с анимации
		var k := 0
		view.state = _state()
		view.state["mobs"] = []
		view.on_events([["manadrain", "red", "blue", 40]])
		while k < 24:
			view.queue_redraw()
			for i in (16 if k == 0 else 2):
				await get_tree().process_frame
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png(out.path_join("drain_%03d.png" % k))
			view.tick(1.0 / 15.0)
			k += 1
		get_tree().quit()
		return
	over = Node2D.new()
	over.draw.connect(_draw_over)
	add_child(over)
	var n := 0
	while t < 3.9:
		view.state = _state()
		view.queue_redraw()
		over.queue_redraw()
		for i in (16 if n == 0 else 2):
			await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png(out.path_join("poison_%03d.png" % n))
		n += 1
		t += 1.0 / 15.0
		view.tick(1.0 / 15.0)
	get_tree().quit()


func _draw_over() -> void:
	if t < FLY:
		Poison.flask(over, FROM + Vector2(0, -18), TO, t / FLY, 90.0, 14.0)
	Poison.burst(over, TO, R, (t - FLY) / BURST)
	if t >= FLY:
		for u in [[TO, 14.0], [TO + Vector2(40, 28), 12.0]]:       # соперник и моб рядом
			var feet: Vector2 = u[0] + Vector2(0, u[1])
			var tick := -1.0
			for tt in TICKS:
				if t >= tt and t < tt + 0.6:
					tick = (t - tt) / 0.6
			if tick >= 0:
				Poison.flame(over, flame, feet, u[1], tick, t)
			else:
				Poison.smoulder(over, flame, feet, u[1], t)


func _mage(id: String, hero: String, x: float, y: float) -> Dictionary:
	return {"id": id, "team": id, "hero": hero, "x": x, "y": y, "r": 14.0, "hp": 80.0, "max_hp": 100.0,
		"mana": 40, "max_mana": 100, "aim": 0.0 if id == "blue" else PI, "reach": 22, "effects": {}, "shield_hits": 0,
		"hit_flash": 0.0, "melee_flash": 0.0, "shot": 0.0, "burn": null, "dead": null, "moving": false, "mx": 0.0, "my": 0.0}


func _state() -> Dictionary:
	var red := _mage("red", "fire", TO.x, TO.y)
	var hp := 80.0
	for tt in TICKS:
		if t >= tt:
			hp -= 4.0
	if t >= FLY:
		hp -= 2.0
	red["hp"] = hp
	return {"time": 3.0 + t, "mode": "1v1", "field": [1200, 640], "heroes": {"blue": "dark", "red": "fire"},
		"players": [_mage("blue", "dark", FROM.x, FROM.y), red], "lanes": [], "surges": [], "wave": 1, "next_wave": 50.0,
		"mobs": [{"id": 9, "x": TO.x + 40, "y": TO.y + 28, "r": 12.0, "hp": 20.0, "max_hp": 27.0, "tier": "weak",
			"ranged": false, "target": "blue"}]}
